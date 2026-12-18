from datetime import datetime, timedelta, timezone
import time

import httpx

URL = "https://www.tccvivo.com.uy/api/v1/navigation_filter/1575/filter/"

today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


with httpx.Client(
    timeout=60,
    follow_redirects=True,
) as client:
    for offset in [0, 1, 7, 30, 90, 180, 365, 730, 1095, 1825, 3650]:
        start = today - timedelta(days=offset)
        stop = start + timedelta(days=1)

        try:
            r = client.get(
                URL,
                params={
                    "cable_operator": 1,
                    "emission_start": iso(start),
                    "emission_end": iso(stop),
                    "format": "json",
                },
            )

            if r.status_code != 200:
                print(start.date(), "HTTP", r.status_code)
                if r.status_code in (403, 429):
                    break
                continue

            data = r.json()
            channels = data.get("results", [])

            events = [e for ch in channels for e in ch.get("events", [])]

            matching = sum(
                datetime.fromisoformat(e["emission_start"]) < stop
                and datetime.fromisoformat(e["emission_end"]) > start
                for e in events
            )

            print(
                start.date(),
                f"channels={len(channels)}",
                f"active={sum(bool(c.get('events')) for c in channels)}",
                f"events={len(events)}",
                f"matching={matching}",
                f"bytes={len(r.content):,}",
                f"first={min((e['emission_start'] for e in events), default=None)}",
                f"last={max((e['emission_end'] for e in events), default=None)}",
                f"next={bool(data.get('next'))}",
                flush=True,
            )

        except Exception as exc:
            print(start.date(), exc)

        finally:
            time.sleep(2)
