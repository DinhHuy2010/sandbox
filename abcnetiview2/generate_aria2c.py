import argparse
from datetime import date
from urllib.parse import quote

DATA_EARLIEST_DATE = date.fromisoformat("2024-06-26")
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

parser = argparse.ArgumentParser(
    description="Generate aria2c download commands for ABC iView EPG JSON files."
)
parser.add_argument(
    "--start-date",
    type=date.fromisoformat,
    default=DATA_EARLIEST_DATE,
    help="Start date for downloads (YYYY-MM-DD). Default is 2024-06-26.",
)
parser.add_argument(
    "--end-date",
    type=date.fromisoformat,
    default=date.today(),
    help="End date for downloads (YYYY-MM-DD). Default is today.",
)
parser.add_argument(
    "--regions",
    nargs="+",
    choices=REGIONS.keys(),
    default=list(REGIONS.keys()),
    help="List of region codes to download. Default is all regions.",
)
args = parser.parse_args()

selected_regions = {code: REGIONS[code] for code in args.regions}
dates = [
    date.fromordinal(x)
    for x in range(args.start_date.toordinal(), args.end_date.toordinal() + 1)
]

for region_code, region_name in selected_regions.items():
    for d in dates:
        url = f"{BASE_URL}{quote(f'{region_name}_{d.isoformat()}.json')}"
        filename = f"abcnetiview.{region_code}.{d.isoformat()}.json"
        print(url)
        print(f"  out={filename}")
