import base64
import sys
from typing import cast

import msgspec
import niquests
from urllib3 import ConnectionInfo


def cast_raw(raw: bytes):
    try:
        d = msgspec.json.decode(raw)
    except Exception:
        return {
            "type": "bytes",
            "raw": base64.b64encode(raw).decode("utf-8"),
            "length": len(raw),
        }
    else:
        return {"type": "json", "raw": d}


def response_to_json(response: niquests.Response) -> dict:
    raw = response.content
    headers = dict(response.headers)
    status_code = response.status_code
    conn_info = cast(ConnectionInfo, response.conn_info)
    url = response.url
    ser = {
        "raw": cast_raw(raw),
        "meta": {
            "headers": headers,
            "status_code": status_code,
            "url": url,
            "conn_info": vars(conn_info),
        },
    }
    return ser


r = niquests.get("https://api.openalex.org/works/https://doi.org/10.1038/s41586-020-2649-2")
f = msgspec.json.encode(response_to_json(r))
sys.stdout.buffer.write(f)
