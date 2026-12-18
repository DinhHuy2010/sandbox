import json
from collections.abc import Iterable
from typing import Annotated

import fastapi
import orjson

app = fastapi.FastAPI(
    description="A simple FastAPI application for Collatz conjecture calculations.",
)


def collatz(n: int) -> Iterable[int]:
    """Generate the Collatz sequence starting from a given integer."""
    if n <= 0:
        raise ValueError("Input must be a positive integer.")
    while n != 1:
        yield n
        if n % 2 == 0:
            n //= 2
        else:
            n = 3 * n + 1
    yield 1


def to_jsonl(stream):
    for item in stream:
        yield orjson.dumps(item) + b"\n"


@app.post("/generate")
def generate_collatz_sequence(
    start: Annotated[int, fastapi.Form(...)],
) -> fastapi.responses.StreamingResponse:
    """Generate the Collatz sequence starting from a given integer."""
    if start <= 0:
        raise fastapi.HTTPException(
            status_code=400, detail="Start must be a positive integer."
        )

    def out():
        for number in collatz(start):
            yield {"number": number}

    return fastapi.responses.StreamingResponse(
        to_jsonl(out()), media_type="application/jsonl"
    )
