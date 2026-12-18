import sys
import tarfile
from pathlib import Path
from random import sample

import genson
import msgspec
from tqdm import tqdm

# FILE = "abcnetiview_epg_out.tar.zst"
# TOTAL_FILES = 16016
decode = msgspec.json.Decoder().decode
builder = genson.SchemaBuilder()

BASE_DIR = Path("out/raw")
FILES = list(BASE_DIR.rglob("*.json"))
FILES = sample(FILES, 1000)  # Sample 1000 files for schema generation

for file in tqdm(FILES):
    with open(file, "rb") as f:
        data = decode(f.read())
        builder.add_object(data)

schema = builder.to_schema()
s = msgspec.json.encode(schema)
sys.stdout.buffer.write(s)
