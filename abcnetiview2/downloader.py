# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "httpx2[http2]",
#   "anyio>=4",
#   "uvloop; sys_platform != 'win32'",
#   "tzdata",
# ]
# ///
"""Incremental ABC iview EPG crawler using HTTPX2, AnyIO and uvloop.

Run one instance per output directory. Files retain their original CDN names.
Dates are inclusive. Existing historical files are skipped unless --force.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import random
import tempfile
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from time import monotonic
from urllib.parse import quote
from zoneinfo import ZoneInfo

import anyio
import httpx2

DATA_EARLIEST_DATE = "2024-06-26"
BASE_URL = "https://cdn.iview.abc.net.au/epg/processed/"
REGIONS = {
    "syd": "Sydney",
    "mel": "Melbourne",
    "bri": "Brisbane",
    "gc": "GoldCoast",
    "per": "Perth",
    "adl": "Adelaide",
    "hbr": "Hobart",
    "drw": "Darwin",
    "cbr": "Canberra",
    "nsw": "New South Wales",
    "vic": "Victoria",
    "tsv": "Townsville",
    "qld": "Queensland",
    "wa": "Western Australia",
    "sa": "South Australia",
    "tas": "Tasmania",
    "nt": "Northern Territory",
}
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}
LOG = logging.getLogger("abc_iview")


@dataclass(frozen=True)
class Job:
    region: str
    day: date
    path: Path

    @property
    def url(self) -> str:
        return BASE_URL + quote(self.path.name, safe="")


def plan(args, today: date) -> tuple[list[Job], int]:
    """Build a newest-first work list; scan existing archives once."""
    args.output.mkdir(parents=True, exist_ok=True)
    with os.scandir(args.output) as entries:
        existing = {
            entry.name
            for entry in entries
            if entry.name.endswith(".json")
            and entry.is_file()
            and entry.stat().st_size > 0
        }
    jobs = []
    skipped = 0
    refresh_from = today - timedelta(days=max(0, args.refresh_days - 1))
    for offset in range((args.end - args.start).days + 1):
        day = args.end - timedelta(days=offset)
        refresh = args.refresh_days > 0 and day >= refresh_from
        for region in args.regions:
            name = f"{REGIONS[region]}_{day.isoformat()}.json"
            if name in existing and not args.force and not refresh:
                skipped += 1
            else:
                jobs.append(Job(region, day, args.output / name))
    return jobs, skipped


def save_json(path: Path, body: bytes) -> str:
    """Validate before replacing; run in a worker thread."""
    payload = json.loads(body)
    if not isinstance(payload, (dict, list)):
        raise ValueError("Expected a JSON object or array")
    existed = path.is_file()
    if existed and path.read_bytes() == body:
        return "unchanged"
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent, prefix=".epg-", suffix=".tmp", delete=False
        ) as file:
            tmp = Path(file.name)
            file.write(body)
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return "updated" if existed else "downloaded"


def retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        delay = float(value)
    except ValueError:
        try:
            dt = parsedate_to_datetime(value)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            delay = (dt - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return None
    return max(0.0, delay) if math.isfinite(delay) else None


class RateLimiter:
    """Space request starts globally; honor a server-wide cooldown."""

    def __init__(self, requests_per_second: float):
        self.interval = 1 / requests_per_second
        self.next_at = 0.0
        self.blocked_until = 0.0
        self.lock = anyio.Lock()

    async def acquire(self):
        while True:
            async with self.lock:
                now = monotonic()
                wait = max(self.next_at, self.blocked_until) - now
                if wait <= 0:
                    self.next_at = now + self.interval
                    return
            await anyio.sleep(wait)

    async def pause(self, seconds: float):
        async with self.lock:
            self.blocked_until = max(self.blocked_until, monotonic() + seconds)


def backoff(attempt: int) -> float:
    return min(60.0, 2.0 ** min(attempt, 6)) + random.random()


async def fetch(job, client, limiter, args, stats, today):
    for attempt in range(args.retries + 1):
        await limiter.acquire()
        stats["requests"] += 1
        delay = backoff(attempt)
        try:
            with anyio.fail_after(args.timeout):
                response = await client.get(job.url)
        except (httpx2.RequestError, TimeoutError) as exc:
            reason = f"{type(exc).__name__}: {exc}"
        else:
            status = response.status_code
            stats[f"http_{status}"] += 1
            stats[response.http_version] += 1
            if status == 404:
                return "future_404" if job.day > today else "not_found"
            if status == 200:
                stats["bytes"] += len(response.content)
                try:
                    return await anyio.to_thread.run_sync(
                        save_json, job.path, response.content
                    )
                except (ValueError, OSError) as exc:
                    LOG.error("Invalid response or write failure: %s: %s", job.url, exc)
                    return "failed"
            reason = f"HTTP {status}"
            if status not in RETRYABLE_STATUS:
                LOG.error("%s: %s", reason, job.url)
                return "failed"
            server_delay = retry_after(response.headers.get("Retry-After"))
            if server_delay is not None:
                delay = max(delay, server_delay)
            if status in {429, 503}:
                # Suspend all workers, not just the one receiving the error.
                await limiter.pause(max(2.0, delay))
                LOG.warning("%s; global cooldown %.1fs", reason, max(2.0, delay))

        if attempt == args.retries:
            LOG.error("Exhausted retries: %s: %s", job.url, reason)
            return "failed"
        stats["retries"] += 1
        LOG.debug("Retry %d: %s: %s", attempt + 1, job.url, reason)
        await anyio.sleep(delay)
    raise AssertionError("unreachable")


async def worker(jobs, client, limiter, args, stats, today):
    # An iterator is safe to share between tasks on one event loop:
    # there is no await between retrieving jobs.
    for job in jobs:
        result = await fetch(job, client, limiter, args, stats, today)
        stats[result] += 1
        stats["completed"] += 1


def report(stats, total: int, started: float):
    elapsed = max(monotonic() - started, 0.001)
    completed = stats["completed"]
    LOG.info(
        "%d/%d | %.2f jobs/s | %.2f req/s | downloaded=%d updated=%d "
        "unchanged=%d missing=%d future_404=%d failed=%d retries=%d | %.1f MiB",
        completed,
        total,
        completed / elapsed,
        stats["requests"] / elapsed,
        stats["downloaded"],
        stats["updated"],
        stats["unchanged"],
        stats["not_found"],
        stats["future_404"],
        stats["failed"],
        stats["retries"],
        stats["bytes"] / 1024**2,
    )


async def progress(stats, total, started, done):
    while not done.is_set():
        with anyio.move_on_after(5):
            await done.wait()
        if not done.is_set():
            report(stats, total, started)


async def crawl(args, today: date) -> int:
    started = monotonic()
    jobs, skipped = await anyio.to_thread.run_sync(plan, args, today)
    stats = Counter(skipped=skipped)
    LOG.info(
        "%s to %s | regions=%d scheduled=%d skipped=%d | workers=%d max_rps=%g",
        args.start,
        args.end,
        len(args.regions),
        len(jobs),
        skipped,
        args.concurrency,
        args.max_rps,
    )
    if not jobs:
        return 0

    limiter = RateLimiter(args.max_rps)
    done = anyio.Event()
    limits = httpx2.Limits(
        max_connections=args.concurrency,
        max_keepalive_connections=args.concurrency,
        keepalive_expiry=30,
    )
    async with httpx2.AsyncClient(
        http2=not args.http1,
        limits=limits,
        timeout=httpx2.Timeout(args.timeout, connect=min(10.0, args.timeout)),
        follow_redirects=False,
        headers={
            "User-Agent": "abc-iview-epg-archive/1.0",
            "Accept": "application/json",
        },
    ) as client:
        iterator = iter(jobs)
        async with anyio.create_task_group() as tg:
            tg.start_soon(progress, stats, len(jobs), started, done)
            try:
                async with anyio.create_task_group() as pool:
                    for _ in range(min(args.concurrency, len(jobs))):
                        pool.start_soon(
                            worker, iterator, client, limiter, args, stats, today
                        )
            finally:
                done.set()

    report(stats, len(jobs), started)
    LOG.info("Final stats: %s", dict(sorted(stats.items())))
    return int(stats["failed"] > 0 or stats["completed"] != len(jobs))


def parse_args(today: date):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--start",
        type=date.fromisoformat,
        default=date.fromisoformat(DATA_EARLIEST_DATE),
    )
    p.add_argument(
        "--end",
        type=date.fromisoformat,
        help="Inclusive; defaults to today + future-days",
    )
    p.add_argument("--future-days", type=int, default=7)
    p.add_argument(
        "--refresh-days",
        type=int,
        default=2,
        help="Recent days including today plus future; 0 disables",
    )
    p.add_argument(
        "--regions", default=",".join(REGIONS), help="Comma-separated region codes"
    )
    p.add_argument("--output", type=Path, default=Path("out/raw"))
    p.add_argument("--force", action="store_true")
    p.add_argument(
        "--concurrency", type=int, default=16, help="Maximum concurrent workers"
    )
    p.add_argument(
        "--max-rps",
        type=float,
        default=10.0,
        help="Maximum request starts per second, including retries",
    )
    p.add_argument("--retries", type=int, default=3)
    p.add_argument(
        "--timeout", type=float, default=45.0, help="Per-attempt deadline in seconds"
    )
    p.add_argument("--http1", action="store_true", help="Disable HTTP/2")
    p.add_argument(
        "--no-uvloop", action="store_true", help="Use default asyncio event loop"
    )
    p.add_argument(
        "--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"]
    )
    args = p.parse_args()
    if min(args.future_days, args.refresh_days, args.retries) < 0:
        p.error("future-days, refresh-days and retries must be non-negative")
    if args.concurrency < 1 or any(
        not math.isfinite(n) or n <= 0 for n in (args.max_rps, args.timeout)
    ):
        p.error("concurrency, max-rps and timeout must be positive and finite")
    args.end = args.end or today + timedelta(days=args.future_days)
    if args.start < date.fromisoformat(DATA_EARLIEST_DATE) or args.end < args.start:
        p.error(f"Require {DATA_EARLIEST_DATE} <= start <= end")
    args.regions = tuple(
        dict.fromkeys(
            region.strip().lower()
            for region in args.regions.split(",")
            if region.strip()
        )
    )
    if not args.regions or set(args.regions) - REGIONS.keys():
        p.error(f"Valid regions: {','.join(REGIONS)}")
    return args


def main() -> int:
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    args = parse_args(today)
    logging.basicConfig(
        level=args.log_level,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )
    # Avoid one HTTP request log per file during backfill.
    for name in ("httpx2", "httpcore2", "httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    try:
        return anyio.run(
            crawl,
            args,
            today,
            backend="asyncio",
            backend_options={"use_uvloop": not args.no_uvloop and os.name != "nt"},
        )
    except KeyboardInterrupt:
        LOG.warning("Interrupted; completed files remain available for resume")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
