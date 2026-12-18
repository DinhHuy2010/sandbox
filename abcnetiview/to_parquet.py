#!/usr/bin/env python3
"""Convert ABC EPG JSON documents into three related Polars Parquet datasets.
Requires Python 3.10+ and polars. Original files are never modified.
"""

import argparse
import json
import shutil
from pathlib import Path
from uuid import uuid4

import polars as pl

S = pl.String
I = pl.Int64
U = pl.UInt32
B = pl.Boolean
# Explicit schema derived from abcnetiview_models.py. Tuples describe structs;
# single-element lists describe arrays. All other values are Polars types.
ACCESS = {"access_service_ref": S, "access_service_language": S}
REPEAT = {"ch": S, "dt": S}
PROGRAMME = {
    "start_time": S,
    "end_time": S,
    "show_type": S,
    "title": S,
    "description": S,
    "length": pl.Float64,
    "rating": S,
    "show_id": I,
    "episode_title": S,
    "episode_num": I,
    "series_num": I,
    "consumer_advice": S,
    "repeat": B,
    "captioning": B,
    "live": B,
    "genres": [S],
    "crid": S,
    "series-crid": S,
    "image_file": S,
    "access_service": ACCESS,
    "repeat_events": [REPEAT],
    "prog_slug": S,
    "onair_title": S,
}
ROOT = {"region": S, "date": S}
CHANNEL = {"channel": S}
REQUIRED = set(list(PROGRAMME)[:7])
EXTRA = "_extra_json"
NULLS = "_explicit_nulls"


def dtype(spec):
    if isinstance(spec, dict):
        return pl.Struct(fields(spec))
    if isinstance(spec, list):
        return pl.List(dtype(spec[0]))
    return spec


def fields(spec):
    return {**{k: dtype(v) for k, v in spec.items()}, EXTRA: S, NULLS: pl.List(S)}


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def pack_value(value, spec):
    if value is None:
        return None
    if isinstance(spec, dict):
        return pack(value, spec, required=set(spec))
    if isinstance(spec, list):
        if not isinstance(value, list):
            raise TypeError("Expected array")
        return [pack_value(v, spec[0]) for v in value]
    expected = {S: (str,), I: (int,), B: (bool,), pl.Float64: (int, float)}[spec]
    if type(value) not in expected:
        raise TypeError(f"Expected {spec}, received {type(value).__name__}")
    if spec == I and not -(2**63) <= value < 2**63:
        raise ValueError("Integer outside Int64 range")
    if spec == pl.Float64 and isinstance(value, int) and int(float(value)) != value:
        raise ValueError("Integer cannot be represented exactly as Float64")
    return value


def pack(obj, spec, *, required=(), exclude=()):
    if not isinstance(obj, dict):
        raise TypeError("Expected object")
    missing = set(required) - obj.keys()
    if missing:
        raise ValueError(f"Missing required fields: {sorted(missing)}")
    row = {k: pack_value(obj[k], v) if k in obj else None for k, v in spec.items()}
    extra = {k: v for k, v in obj.items() if k not in spec and k not in exclude}
    row[EXTRA] = dump(extra) if extra else None
    row[NULLS] = [k for k in spec if k in obj and obj[k] is None]
    return row


def unpack_value(value, spec):
    if value is None:
        return None
    if isinstance(spec, dict):
        return unpack(value, spec)
    if isinstance(spec, list):
        return [unpack_value(v, spec[0]) for v in value]
    return value


def unpack(row, spec):
    result = json.loads(row[EXTRA]) if row[EXTRA] else {}
    explicit = set(row[NULLS])
    for k, v in spec.items():
        if row[k] is not None or k in explicit:
            result[k] = unpack_value(row[k], v)
    return result


SCHEMAS = {
    "epg": {"file_id": U, "source_path": S, **fields(ROOT)},
    "channels": {"file_id": U, "channel_index": U, **fields(CHANNEL)},
    "programmes": {
        "file_id": U,
        "channel_index": U,
        "programme_index": U,
        "region": S,
        "date": S,
        "channel": S,
        **fields(PROGRAMME),
    },
}


def unique_object(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError(f"Duplicate JSON key: {k!r}")
        result[k] = v
    return result


def reject_constant(value):
    raise ValueError(f"Nonstandard JSON number: {value}")


def read_document(path):
    with path.open("rb") as f:
        return json.load(
            f, object_pairs_hook=unique_object, parse_constant=reject_constant
        )


def append_document(rows, doc, file_id, source_path):
    root = pack(doc, ROOT, required=ROOT, exclude={"schedule"})
    channels = doc["schedule"]
    if not isinstance(channels, list):
        raise TypeError("schedule must be an array")
    rows["epg"].append({"file_id": file_id, "source_path": source_path, **root})
    for ci, ch in enumerate(channels):
        channel = pack(ch, CHANNEL, required=CHANNEL, exclude={"listing"})
        listing = ch["listing"]
        if not isinstance(listing, list):
            raise TypeError("listing must be an array")
        rows["channels"].append({"file_id": file_id, "channel_index": ci, **channel})
        for pi, prog in enumerate(listing):
            rows["programmes"].append(
                {
                    "file_id": file_id,
                    "channel_index": ci,
                    "programme_index": pi,
                    "region": root["region"],
                    "date": root["date"],
                    "channel": channel["channel"],
                    **pack(prog, PROGRAMME, required=REQUIRED),
                }
            )


def reconstruct(frames):
    docs = {}
    channels = {}
    for row in frames["epg"].iter_rows(named=True):
        doc = unpack(row, ROOT)
        doc["schedule"] = []
        docs[row["file_id"]] = doc
    for row in (
        frames["channels"].sort("file_id", "channel_index").iter_rows(named=True)
    ):
        ch = unpack(row, CHANNEL)
        ch["listing"] = []
        schedule = docs[row["file_id"]]["schedule"]
        if row["channel_index"] != len(schedule):
            raise ValueError("Invalid channel ordering")
        schedule.append(ch)
        channels[row["file_id"], row["channel_index"]] = ch
    for row in (
        frames["programmes"]
        .sort("file_id", "channel_index", "programme_index")
        .iter_rows(named=True)
    ):
        listing = channels[row["file_id"], row["channel_index"]]["listing"]
        if row["programme_index"] != len(listing):
            raise ValueError("Invalid programme ordering")
        listing.append(unpack(row, PROGRAMME))
    return docs


def convert(source, output, batch_files, level, validate):
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite {output}")
    files = sorted(p for p in source.rglob("*.json") if p.is_file())
    if not files:
        raise ValueError(f"No JSON files found in {source}")
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = output.with_name(f".{output.name}.tmp-{uuid4().hex}")
    staging.mkdir()
    counts = dict.fromkeys(SCHEMAS, 0)
    try:
        for name in SCHEMAS:
            (staging / name).mkdir()
        for offset in range(0, len(files), batch_files):
            rows = {name: [] for name in SCHEMAS}
            originals = {}
            for i, path in enumerate(files[offset : offset + batch_files], offset):
                try:
                    doc = read_document(path)
                    append_document(rows, doc, i, path.relative_to(source).as_posix())
                    if validate:
                        originals[i] = doc
                except Exception as exc:
                    raise ValueError(f"{path}: {exc}") from exc
            paths = {}
            part = offset // batch_files
            for name, schema in SCHEMAS.items():
                frame = pl.DataFrame(rows.pop(name), schema=schema, strict=True)
                paths[name] = staging / name / f"part-{part:06d}.parquet"
                frame.write_parquet(
                    paths[name],
                    compression="zstd",
                    compression_level=level,
                    statistics=True,
                    row_group_size=65536,
                )
                counts[name] += frame.height
                del frame
            if validate:
                restored = reconstruct(
                    {k: pl.read_parquet(p) for k, p in paths.items()}
                )
                if restored != originals:
                    bad = next(
                        (i for i in originals if originals[i] != restored.get(i)), None
                    )
                    raise ValueError(
                        f"Round-trip mismatch: {files[bad] if bad is not None else part}"
                    )
                del restored, originals
            print(
                f"{min(offset + batch_files, len(files))}/{len(files)} files | "
                f"{counts['programmes']:,} programmes",
                flush=True,
            )
        manifest = {
            "format_version": 1,
            "source_documents": len(files),
            "rows": counts,
            "parts_per_table": (len(files) + batch_files - 1) // batch_files,
            "roundtrip_validated": validate,
            "compression": "zstd",
            "compression_level": level,
            "polars_version": pl.__version__,
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        if output.exists():
            raise FileExistsError(output)
        staging.rename(output)
        print(json.dumps(manifest, indent=2))
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--batch-files", type=int, default=32)
    p.add_argument("--level", type=int, default=3)
    p.add_argument("--no-validate", action="store_true")
    args = p.parse_args()
    if args.batch_files < 1 or not 1 <= args.level <= 22:
        p.error("batch-files must be positive and level must be 1–22")
    convert(
        args.source.resolve(),
        args.output.resolve(),
        args.batch_files,
        args.level,
        not args.no_validate,
    )


if __name__ == "__main__":
    main()
