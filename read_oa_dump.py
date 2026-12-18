import json
import zlib

import niquests
import orjson
from tqdm import tqdm

URI = "/data/jsonl/works/updated_date=2026-10-14/part_0025.gz"


def iter_gzip_lines(resp, chunk_size: int = 8192, delimiter: bytes = b"\n"):
    decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
    buffer = bytearray()

    for chunk in resp.iter_content(chunk_size=chunk_size):
        if not chunk:
            continue

        decompressed = decompressor.decompress(chunk)
        if not decompressed:
            continue

        buffer.extend(decompressed)

        while True:
            idx = buffer.find(delimiter)
            if idx == -1:
                break
            line = bytes(buffer[:idx])
            if line.endswith(b"\r"):
                line = line[:-1]
            yield line
            del buffer[: idx + len(delimiter)]

    # Flush remaining decompressed bytes at stream end
    tail = decompressor.flush()
    if tail:
        buffer.extend(tail)

    while True:
        idx = buffer.find(delimiter)
        if idx == -1:
            break
        line = bytes(buffer[:idx])
        if line.endswith(b"\r"):
            line = line[:-1]
        yield line
        del buffer[: idx + len(delimiter)]

    # Yield any final line that did not end with '\n'
    if buffer:
        final = bytes(buffer)
        if final.endswith(b"\r"):
            final = final[:-1]
        yield final


session = niquests.Session(base_url="https://openalex.s3.amazonaws.com")


# decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)  # gzip header
resp = session.get(URI, stream=True)
with resp:
    for line in tqdm(iter_gzip_lines(resp, chunk_size=8192)):
        # Process each line
        data = orjson.loads(line)
        # print(f"Work ID: {data['id']}, Title: {data['title']}")
