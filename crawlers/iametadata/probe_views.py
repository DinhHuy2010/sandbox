import random
import sys
import time
from pathlib import Path
from urllib.parse import quote

import niquests

BASE_URL = "https://be-api.us.archive.org/views/v1/long"
# BATCH_SIZES = [1, 2, 4, 8, 16, 32, 64, 128, 256]
BATCH_SIZES = [64, 72, 80, 96, 112, 128]


identifiers = list(dict.fromkeys(Path(sys.argv[1]).read_text().split()))
random.Random(42).shuffle(identifiers)

with niquests.Session() as session:
    for size in BATCH_SIZES:
        if size > len(identifiers):
            break

        batch = identifiers[:size]
        url = f"{BASE_URL}/{quote(','.join(batch), safe=',')}"

        started = time.perf_counter()

        try:
            resp = session.get(url, timeout=60)
            elapsed = time.perf_counter() - started

            print(
                f"batch={size:<4} "
                f"status={resp.status_code} "
                f"time={elapsed:.2f}s "
                f"size={len(resp.content) / 1024:.2f} KiB",
                end=" ",
            )

            if resp.ok:
                data = resp.json()
                days = data["days"]
                items = data["ids"]

                print(
                    f"returned={len(items)} "
                    f"have_data={sum(v['have_data'] for v in items.values())} "
                    f"days={len(days)} "
                    f"range={days[0] if days else None}"
                    f"..{days[-1] if days else None}"
                )
            else:
                print(f"error={resp.text[:200]}")
                break

        except Exception as exc:
            print(f"batch={size} error={exc}")
            break

        time.sleep(2)
