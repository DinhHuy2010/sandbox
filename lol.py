from datetime import date
from urllib.parse import urlparse

import niquests

session = niquests.Session(base_url="https://openalex.s3.amazonaws.com")

r = session.get("/data/jsonl/works/manifest.json")
data = r.json()
for file in data["files"]:
    s3_url = file["url"]
    content_length = file["meta"]["content_length"]
    record_count = file["meta"]["record_count"]
    p = urlparse(s3_url)
    updated_date, filename = p.path.split("/")[-2:]
    updated_date = date.fromisoformat(updated_date.replace("updated_date=", ""))
    part_number = int(filename.split(".")[0].split("_")[-1])
    print(
        f"shard part {part_number} updated on {updated_date} with {record_count} records and size {content_length} bytes at ({s3_url})"
    )
