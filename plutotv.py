from datetime import datetime, timedelta, timezone

import httpx

BASE = "https://api.pluto.tv/v2/channels"
CHANNEL = "5ee92e72fb286e0007285fec"


def iso(dt):
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


now = datetime.now(timezone.utc)

with httpx.Client(timeout=60) as client:
    for offset in [0, 7, 30, 365, 730]:
        start = (now - timedelta(days=offset)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        stop = start + timedelta(days=1)

        params = {
            "start": iso(start),
            "stop": iso(stop),
        }

        for mode, url in [
            ("single", f"{BASE}/{CHANNEL}"),
            ("bulk", BASE),
        ]:
            try:
                r = client.get(url, params=params)
                r.raise_for_status()
                data = r.json()

                if isinstance(data, dict):
                    channels = [data]
                elif isinstance(data, list):
                    channels = data
                else:
                    raise ValueError("Unexpected response")

                events = [e for ch in channels for e in ch.get("timelines", [])]

                print(
                    start.date(),
                    mode,
                    f"channels={len(channels)}",
                    f"events={len(events)}",
                    f"bytes={len(r.content):,}",
                    f"first={min((e['start'] for e in events), default=None)}",
                    f"last={max((e['stop'] for e in events), default=None)}",
                )

            except Exception as e:
                print(start.date(), mode, e)
