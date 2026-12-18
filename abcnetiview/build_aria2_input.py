from datetime import date, timedelta
from pathlib import Path

from brute_force import REGIONS

START = date(2024, 6, 26)
END = date.today()

with open("downloads.txt", "w") as f:
    for region in REGIONS.values():
        dt = START

        while dt <= END:
            url = (
                "https://cdn.iview.abc.net.au/epg/processed/"
                f"{region}_{dt.isoformat()}.json"
            )

            directory = Path("out/raw") / f"region={region}" / f"month={dt:%Y-%m}"

            f.write(f"{url}\n  dir={directory}\n  out={dt.isoformat()}.json\n")

            dt += timedelta(days=1)
