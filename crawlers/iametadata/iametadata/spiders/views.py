from __future__ import annotations

import hashlib
import json
import os
from itertools import batched
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

import scrapy


class ViewsSpider(scrapy.Spider):
    name = "views"
    allowed_domains = ["be-api.us.archive.org"]

    BASE_URL = "https://be-api.us.archive.org/views/v1/long"

    custom_settings = {  # noqa: RUF012
        "CONCURRENT_REQUESTS": 16,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 16,
        "DOWNLOAD_DELAY": 0,
        "DOWNLOAD_TIMEOUT": 120,
        "URLLENGTH_LIMIT": 0,
        "DOWNLOAD_FAIL_ON_DATALOSS": True,
        "RETRY_ENABLED": True,
        "RETRY_TIMES": 2,
        "COOKIES_ENABLED": False,
        "TELNETCONSOLE_ENABLED": False,
    }

    def __init__(
        self,
        identifiers="identifiers.txt",
        output="out/views/long",
        batch_size=64,
        *args,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)

        self.identifiers = sorted(set(Path(identifiers).read_text().split()))

        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=True)

        self.batch_size = int(batch_size)

        if self.batch_size <= 0:
            raise ValueError("batch_size must be positive")

    def get_path(self, batch):
        digest = hashlib.sha256("\n".join(batch).encode()).hexdigest()

        return self.output / f"{digest}.json"

    def make_request(self, batch):
        batch = tuple(batch)

        if self.get_path(batch).exists():
            self.crawler.stats.inc_value("views/cache_hits")
            return

        url = f"{self.BASE_URL}/{quote(','.join(batch), safe=',')}"

        yield scrapy.Request(
            url,
            callback=self.parse_views,
            errback=self.handle_error,
            cb_kwargs={"batch": batch},
        )

    async def start(self):
        self.logger.info(
            "Starting views crawl: %d identifiers, batch size %d",
            len(self.identifiers),
            self.batch_size,
        )

        for batch in batched(self.identifiers, self.batch_size):
            for request in self.make_request(batch):
                yield request

    def parse_views(self, response, batch):
        try:
            data = response.json()
            returned = set(data["ids"])
            requested = set(batch)
            days = data["days"]

            if returned != requested:
                raise ValueError(
                    f"Missing={requested - returned}, unexpected={returned - requested}"
                )

        except (ValueError, KeyError, TypeError) as exc:
            self.logger.warning(
                "Invalid response for batch of %d: %s",
                len(batch),
                exc,
            )
            yield from self.split_batch(batch)
            return

        self.atomic_write(
            self.get_path(batch),
            response.body,
        )

        have_data = sum(bool(item.get("have_data")) for item in data["ids"].values())

        stats = self.crawler.stats
        stats.inc_value("views/batches_ok")
        stats.inc_value("views/identifiers_ok", len(batch))
        stats.inc_value("views/identifiers_have_data", have_data)
        stats.inc_value(
            "views/identifiers_no_data",
            len(batch) - have_data,
        )
        stats.inc_value("views/response_bytes", len(response.body))

        self.logger.info(
            "Saved batch: identifiers=%d have_data=%d days=%d size=%d bytes",
            len(batch),
            have_data,
            len(days),
            len(response.body),
        )

    def handle_error(self, failure):
        batch = failure.request.cb_kwargs["batch"]

        self.logger.warning(
            "Request failed: batch=%d error=%s",
            len(batch),
            failure.getErrorMessage(),
        )

        yield from self.split_batch(batch)

    def split_batch(self, batch):
        stats = self.crawler.stats

        if len(batch) == 1:
            stats.inc_value("views/identifiers_failed")

            self.logger.error(
                "Failed identifier: %s",
                batch[0],
            )

            with (self.output / "failed.jsonl").open("a") as f:
                f.write(
                    json.dumps(
                        {
                            "identifier": batch[0],
                        }
                    )
                    + "\n"
                )

            return

        stats.inc_value("views/batches_split")

        midpoint = len(batch) // 2

        yield from self.make_request(batch[:midpoint])
        yield from self.make_request(batch[midpoint:])

    @staticmethod
    def atomic_write(path, data):
        with NamedTemporaryFile(
            dir=path.parent,
            suffix=".atomic_pending",
            delete=False,
        ) as f:
            temp_path = Path(f.name)

            try:
                f.write(data)
            except BaseException:
                temp_path.unlink(missing_ok=True)
                raise

        try:
            os.replace(temp_path, path)
        finally:
            temp_path.unlink(missing_ok=True)
