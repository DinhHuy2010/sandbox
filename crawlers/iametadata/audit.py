from __future__ import annotations

import argparse
import json as stdlibjson
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from time import perf_counter

import orjson as json

CATEGORIES = (
    "non_robot",
    "robot",
    "unrecognized",
    "pre2017",
)


def valid_count(value):
    return type(value) is int and value >= 0


def validate(root: Path, registry: Path):
    started = perf_counter()

    expected = set(registry.read_text().split())

    seen = Counter()
    stats = Counter()
    errors = Counter()
    totals = Counter()
    previous_totals = Counter()
    zero_days = Counter()
    max_daily = Counter()
    date_ranges = Counter()
    batch_sizes = Counter()
    calendars = set()
    examples = {}

    def error(kind, context):
        errors[kind] += 1

        if len(examples.setdefault(kind, [])) < 5:
            examples[kind].append(context)

    files = sorted(root.glob("*.json"))

    for index, path in enumerate(files, 1):
        stats["files"] += 1
        stats["raw_bytes"] += path.stat().st_size

        try:
            data = json.loads(path.read_bytes())
            days = tuple(data["days"])
            items = data["ids"]

            if not days or not isinstance(items, dict):
                raise ValueError("Invalid response structure")

            parsed_days = [date.fromisoformat(d) for d in days]

        except (ValueError, KeyError, TypeError, OSError) as exc:
            error("invalid_file", f"{path.name}: {exc}")
            continue

        calendars.add(days)
        date_ranges[(days[0], days[-1], len(days))] += 1
        batch_sizes[len(items)] += 1

        if len(set(days)) != len(days):
            error("duplicate_dates", path.name)

        if any(
            b - a != timedelta(days=1) for a, b in zip(parsed_days, parsed_days[1:])
        ):
            error("non_contiguous_dates", path.name)

        for identifier, item in items.items():
            seen[identifier] += 1

            stats["item_records"] += 1
            stats["item_day_records"] += len(days)

            if not isinstance(item, dict):
                error("invalid_item", identifier)
                continue

            if item.get("have_data") is True:
                stats["items_have_data"] += 1
            elif item.get("have_data") is False:
                stats["items_no_data"] += 1
            else:
                error("invalid_have_data", identifier)

            for field in ("all_time", "last_7day", "last_30day"):
                value = item.get(field)

                if valid_count(value):
                    totals[field] += value
                else:
                    error(f"invalid_{field}", identifier)

            detail = item.get("detail")

            if not isinstance(detail, dict):
                error("missing_detail", identifier)
                continue

            legacy_total = detail.get("pre_20170101_total")

            if valid_count(legacy_total):
                totals["pre_20170101_total"] += legacy_total
            else:
                error("invalid_pre_20170101_total", identifier)

            for category in CATEGORIES:
                series = detail.get(category)
                context = f"{identifier}/{category}"

                if not isinstance(series, dict):
                    error("missing_category", context)
                    continue

                values = series.get("per_day")

                if not isinstance(values, list):
                    error("invalid_daily_array", context)
                    continue

                stats["daily_counter_values"] += len(values)

                if len(values) != len(days):
                    error("array_length_mismatch", context)

                if not all(map(valid_count, values)):
                    error("invalid_daily_values", context)
                    continue

                actual_sum = sum(values)
                reported_sum = series.get("sum_per_day_data")

                if not valid_count(reported_sum) or actual_sum != reported_sum:
                    error("sum_mismatch", context)

                previous = series.get("previous_days_total")

                if valid_count(previous):
                    previous_totals[category] += previous

                    if previous:
                        stats["nonzero_previous_totals"] += 1
                else:
                    error("invalid_previous_total", context)

                totals[category] += actual_sum
                zero_days[category] += values.count(0)

                max_daily[category] = max(
                    max_daily[category],
                    max(values, default=0),
                )

        if index % 50 == 0 or index == len(files):
            print(
                f"Validated {index}/{len(files)} files | "
                f"{len(seen):,} unique identifiers",
                flush=True,
            )

    actual = set(seen)
    missing = sorted(expected - actual)
    unexpected = sorted(actual - expected)

    duplicates = {identifier: count for identifier, count in seen.items() if count > 1}

    coverage_ok = not missing and not unexpected and not duplicates

    report = {
        "valid": bool(files) and coverage_ok and not errors,
        "elapsed_seconds": round(perf_counter() - started, 3),
        "coverage": {
            "expected": len(expected),
            "unique_identifiers": len(actual),
            "matched": len(expected & actual),
            "missing": len(missing),
            "unexpected": len(unexpected),
            "duplicate_identifiers": len(duplicates),
        },
        "statistics": dict(stats),
        "distinct_calendars": len(calendars),
        "date_ranges": [
            {
                "start": start,
                "end": end,
                "days": count,
                "files": n,
            }
            for (start, end, count), n in date_ranges.items()
        ],
        "batch_sizes": dict(sorted(batch_sizes.items())),
        "view_totals": dict(totals),
        "previous_days_totals": dict(previous_totals),
        "zero_days": dict(zero_days),
        "maximum_daily_views": dict(max_daily),
        "errors": dict(errors),
        "error_examples": examples,
        "missing_identifiers": missing,
        "unexpected_identifiers": unexpected,
        "duplicate_identifiers": duplicates,
    }

    return report


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "--identifiers",
        type=Path,
        default=Path("identifiers.txt"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("views_validation.json"),
    )

    args = parser.parse_args()

    report = validate(args.directory, args.identifiers)

    output = stdlibjson.dumps(report, indent=2)

    args.report.write_text(output)
    print(output)

    raise SystemExit(0 if report["valid"] else 1)


if __name__ == "__main__":
    main()
