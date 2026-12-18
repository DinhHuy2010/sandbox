from itertools import batched
from pathlib import Path

import polars as pl
import pybgpkit_parser
from tqdm import tqdm

BATCH_SIZE = 100_000
OUTPUT_DIR = Path("ribbgp_routeviews_20261218_0800")

OUTPUT_DIR.mkdir(exist_ok=True)

parser = pybgpkit_parser.Parser("rib.20261218.0800")

entries = (entry.to_dict() for entry in tqdm(parser, desc="Processing BGP RIB entries"))

for i, batch in enumerate(batched(entries, BATCH_SIZE)):
    df = pl.from_dicts(batch, infer_schema_length=None)

    df.write_parquet(
        OUTPUT_DIR / f"part-{i:06d}.parquet",
        compression="zstd",
        compression_level=6,
        statistics=True,
    )
