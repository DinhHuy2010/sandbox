#!/usr/bin/env python3
"""Download exact MediaWiki revisions from a Quarry JSONL export."""

import argparse
import json
from itertools import batched
from pathlib import Path
from urllib.parse import urlencode

import scrapy
from scrapy.crawler import CrawlerProcess
from scrapy.downloadermiddlewares.retry import get_retry_request


class RevisionSpider(scrapy.Spider):
    name = "wiki_revisions"
    allowed_domains = ["en.wikipedia.org"]
    api = "https://en.wikipedia.org/w/api.php"

    def __init__(self, ids, **kwargs):
        super().__init__(**kwargs)
        self.ids = ids
        self.emitted = set()

    async def start(self):
        for batch in batched(self.ids, 50):
            yield self.request(batch)

    def request(self, ids, continuation=None):
        params = {
            "action": "query",
            "prop": "revisions",
            "revids": "|".join(map(str, ids)),
            "rvprop": "ids|timestamp|size|sha1|contentmodel|content",
            "rvslots": "main",
            "format": "json",
            "formatversion": "2",
            "maxlag": "5",
        }
        params.update(continuation or {})
        return scrapy.Request(
            f"{self.api}?{urlencode(params)}",
            callback=self.parse,
            errback=self.failed,
            cb_kwargs={"ids": ids},
            priority=10 if continuation else 0,
        )

    def parse(self, response, ids):
        try:
            data = response.json()
        except ValueError:
            retry = get_retry_request(
                response.request, spider=self, reason="invalid JSON"
            )
            if retry:
                yield retry
            return
        if "error" in data:
            error = data["error"]
            if error.get("code") in {"maxlag", "ratelimited", "readonly"}:
                retry = get_retry_request(
                    response.request, spider=self, reason=error["code"]
                )
                if retry:
                    yield retry
                    return
            self.logger.error("API error for %s: %s", ids, error)
            return

        query = data.get("query", {})
        for page in query.get("pages", []):
            for rev in page.get("revisions", []):
                slot = rev.get("slots", {}).get("main", {})
                if (
                    rev.get("revid") not in ids
                    or rev.get("revid") in self.emitted
                    or "content" not in slot
                ):
                    continue
                self.emitted.add(rev["revid"])
                yield {
                    "page_id": page["pageid"],
                    "namespace": page["ns"],
                    "title": page["title"],
                    "revision_id": rev["revid"],
                    "parent_id": rev.get("parentid"),
                    "timestamp": rev.get("timestamp"),
                    "size": rev.get("size"),
                    "sha1": rev.get("sha1"),
                    "content_model": slot.get("contentmodel"),
                    "content_format": slot.get("contentformat"),
                    "content": slot["content"],
                }
        if "continue" in data:
            yield self.request(ids, data["continue"])
        if query.get("badrevids"):
            self.logger.warning("Unavailable revisions: %s", query["badrevids"])

    def failed(self, failure):
        self.logger.error("Request failed: %s", failure)


def read_ids(path, key):
    if not path.exists():
        return set()
    ids = set()
    with path.open(encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                ids.add(int(json.loads(line)[key]))
            except (ValueError, TypeError, KeyError) as exc:
                raise ValueError(f"{path}:{n}: invalid {key}") from exc
    return ids


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=Path("revisions.jsonl"))
    parser.add_argument("--contact", required=True, help="Email or Wikimedia username")
    args = parser.parse_args()
    if not args.source.is_file():
        parser.error("source file does not exist")
    if args.source.resolve() == args.output.resolve():
        parser.error("source and output must differ")
    expected = read_ids(args.source, "page_latest")
    done = read_ids(args.output, "revision_id")
    pending = sorted(expected - done)
    print(
        f"Expected: {len(expected):,}; existing: {len(expected & done):,}; pending: {len(pending):,}",
        flush=True,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if pending:
        process = CrawlerProcess(
            settings={
                "USER_AGENT": f"WikimediaSourceCorpus/1.0 ({args.contact})",
                "CONCURRENT_REQUESTS": 64,
                "CONCURRENT_REQUESTS_PER_DOMAIN": 64,
                "DOWNLOAD_DELAY": 1,
                "RANDOMIZE_DOWNLOAD_DELAY": False,
                "DOWNLOAD_TIMEOUT": 120,
                "RETRY_TIMES": 5,
                "RETRY_HTTP_CODES": [408, 429, 500, 502, 503, 504, 522, 524],
                "ROBOTSTXT_OBEY": False,
                "FEEDS": {
                    str(args.output.resolve()): {
                        "format": "jsonlines",
                        "encoding": "utf-8",
                        "overwrite": False,
                    }
                },
                "LOG_LEVEL": "INFO",
                "LOGSTATS_INTERVAL": 5,
            }
        )
        process.crawl(RevisionSpider, ids=pending)
        process.start()
    done = read_ids(args.output, "revision_id")
    missing = sorted(expected - done)
    missing_path = args.output.with_suffix(args.output.suffix + ".missing.jsonl")
    with missing_path.open("w", encoding="utf-8") as f:
        for revid in missing:
            f.write(json.dumps({"page_latest": revid}) + "\n")
    print(
        f"Coverage: {len(expected & done):,}/{len(expected):,}; missing: {len(missing):,}"
    )
    print(f"Missing manifest: {missing_path}")
    return int(bool(missing))


if __name__ == "__main__":
    raise SystemExit(main())
