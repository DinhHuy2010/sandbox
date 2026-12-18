from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import httpx2 as httpx

session = httpx.Client(http2=True)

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

STARTING_DATE = date.today()


def test_date(region: str, dt: date) -> bool:
    url = f"https://cdn.iview.abc.net.au/epg/processed/{region}_{dt.isoformat()}.json"

    r = session.head(url, timeout=15)
    if r.status_code == 404:
        return False
    r.raise_for_status()
    return True


def find_latest_date(
    region: str,
    start: date,
    *,
    max_days: int = 365,
) -> date:
    if max_days < 1:
        raise ValueError("max_days must be positive")

    region = REGIONS[region]

    if not test_date(region, start):
        raise ValueError(f"No EPG for {region} on {start}")

    lo, hi = 0, 1

    # Exponential search
    while test_date(region, start + timedelta(days=hi)):
        lo = hi

        if hi == max_days:
            raise RuntimeError("Boundary exceeds search horizon")

        hi = min(hi * 2, max_days)

    # Binary search
    while hi - lo > 1:
        mid = (lo + hi) // 2

        if test_date(region, start + timedelta(days=mid)):
            lo = mid
        else:
            hi = mid

    return start + timedelta(days=lo)


def find_earliest_date(region_code: str, start_date: date) -> tuple[str, str, date]:
    region = REGIONS[region_code]
    if not test_date(region, start_date):
        raise ValueError(f"No EPG for {region} on {start_date}")

    step = 1
    upper_bound = start_date

    # Exponential search backward
    while True:
        lower_bound = start_date - timedelta(days=step)
        print(f"Testing {region} for {lower_bound} (step={step})")

        if not test_date(region, lower_bound):
            break

        upper_bound = lower_bound
        step *= 2

    # Binary search
    while (upper_bound - lower_bound).days > 1:
        mid = lower_bound + (upper_bound - lower_bound) // 2
        print(f"Testing {region} for {mid} (lower={lower_bound}, upper={upper_bound})")

        if test_date(region, mid):
            upper_bound = mid
        else:
            lower_bound = mid

    return region_code, region, upper_bound


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [
            executor.submit(find_earliest_date, region_code, STARTING_DATE)
            for region_code in REGIONS
        ]
        results = []

        for future in futures:
            try:
                region_code, region, earliest_date = future.result()
                results.append((region_code, region, earliest_date))
            except Exception as e:
                print(f"Error finding earliest date: {e}")

    for region_code, region, earliest_date in results:
        print(f"Earliest date for {region} ({region_code}): {earliest_date}")
