from datetime import datetime
from pathlib import Path

import msgspec
from abcnetiview_models import EPG
from tqdm import tqdm

decoder = msgspec.json.Decoder(EPG).decode

DIR = Path("out/raw")
FILES = sorted(DIR.rglob("*.json"))

# total_time in seconds
manifest = {
    "meta": {
        "schema_version": 1,
        "total_files": 0,
        "total_size": 0,
        "total_programs": 0,
        "total_time": 0,
        "channels": [],
    },
    "data": {},  # {date: region: {filepath: ..., channels: [{total_programs, total_time, unique_show_ids, no_show_ids}, ...]}}}
}


def generate_manifest(file: Path):
    with open(file, "rb") as f:
        epg = decoder(f.read())
    region = epg.region
    date = epg.date
    filepath = str(file.relative_to(DIR))
    manifest = {"filepath": filepath, "channels": []}
    warnings = []
    for channel in epg.schedule:
        total_programs = 0
        total_time = 0
        unique_show_ids = set()
        no_show_ids = 0
        for program in channel.listing:
            total_programs += 1
            length = (
                datetime.fromisoformat(program.end_time)
                - datetime.fromisoformat(program.start_time)
            ).total_seconds()
            if length < 0:
                warnings.append(
                    {
                        "program": program.title,
                        "show_id": program.show_id,
                        "channel": channel.channel,
                        "file": filepath,
                        "message": f"Program has negative duration: {program.start_time} - {program.end_time}, this broadcast will be ignored in the total time calculation.",
                    }
                )
            else:
                total_time += length
            if program.show_id is not msgspec.UNSET:
                unique_show_ids.add(program.show_id)
            else:
                no_show_ids += 1
        manifest["channels"].append(
            {
                "channel": channel.channel,
                "total_programs": total_programs,
                "total_time": total_time,
                "unique_show_ids": sorted(unique_show_ids),
                "no_show_ids": no_show_ids,
            }
        )
    absolute_total_time = sum(channel["total_time"] for channel in manifest["channels"])
    absolute_total_programs = sum(
        channel["total_programs"] for channel in manifest["channels"]
    )
    manifest["warnings"] = warnings
    channels = sorted({channel["channel"] for channel in manifest["channels"]})

    return (
        date,
        region,
        manifest,
        absolute_total_time,
        absolute_total_programs,
        channels,
    )


for file in tqdm(FILES, desc="Generating manifest"):
    (
        date,
        region,
        file_manifest,
        absolute_total_time,
        absolute_total_programs,
        channels,
    ) = generate_manifest(file)
    manifest["meta"]["total_files"] += 1
    manifest["meta"]["total_size"] += file.stat().st_size
    manifest["meta"]["total_programs"] += absolute_total_programs
    manifest["meta"]["total_time"] += absolute_total_time
    da = manifest["data"].setdefault(date, {})
    if region in da:
        raise ValueError(f"Duplicate region {region} for date {date}!")
    da[region] = file_manifest
    for channel in channels:
        if channel not in manifest["meta"]["channels"]:
            manifest["meta"]["channels"].append(channel)


print("--> Saving manifest to data_manifest.json")
with open("data_manifest.json", "wb") as f:
    o = msgspec.json.encode(manifest)
    f.write(o)
