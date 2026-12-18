from datetime import UTC, datetime
from json import JSONDecodeError
from pathlib import Path
from urllib.parse import quote

import scrapy
from scrapy.downloadermiddlewares.retry import get_retry_request
from scrapy.http import Response


class MetadataSpider(scrapy.Spider):
    name = "ia_metadata"

    custom_settings = {  # noqa: RUF012
        "CONCURRENT_REQUESTS": 64,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 64,
        "DOWNLOAD_DELAY": 0,
        "AUTOTHROTTLE_ENABLED": False,
        # "AUTOTHROTTLE_TARGET_CONCURRENCY": 1.0,
        "LOGSTATS_INTERVAL": 5,
    }

    def __init__(
        self,
        input_file: str = "out/identifiers.txt",
        *args,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.input_file = Path(input_file)

    async def start(self):
        base_url = self.settings.get(
            "IA_METADATA_URL",
            "https://archive.org/metadata",
        )

        with self.input_file.open(encoding="utf-8") as f:
            for line in f:
                identifier = line.strip()

                if not identifier:
                    continue

                yield scrapy.Request(
                    url=(f"{base_url}/{quote(identifier, safe='')}?extended_err=1"),
                    headers={"Accept": "application/json"},
                    callback=self.parse,
                    errback=self.handle_error,
                    cb_kwargs={"identifier": identifier},
                )

    def parse(self, response: Response, identifier: str):
        stats = self.crawler.stats

        try:
            data = response.json()

        except JSONDecodeError as exc:
            stats.inc_value("ia/metadata/json_decode_error")

            self.logger.warning(
                "Invalid JSON: identifier=%s status=%d content_type=%s size=%d error=%s",
                identifier,
                response.status,
                response.headers.get(b"Content-Type"),
                len(response.body),
                exc,
            )

            retry = get_retry_request(
                response.request,
                spider=self,
                reason="invalid_json",
            )

            if retry is not None:
                yield retry
            else:
                stats.inc_value("ia/metadata/permanent_failure")

            return

        stats.inc_value("ia/metadata/success")
        stats.inc_value(
            "ia/metadata/files",
            len(data.get("files", [])),
        )
        stats.inc_value(
            "ia/metadata/reviews",
            len(data.get("reviews", [])),
        )

        yield {
            "identifier": identifier,
            "retrieved_at": datetime.now(UTC).isoformat(),
            "data": data,
        }

    def handle_error(self, failure):
        identifier = failure.request.cb_kwargs["identifier"]

        self.crawler.stats.inc_value("ia/metadata/failed")

        self.logger.error(
            "Failed to retrieve metadata for %s: %s",
            identifier,
            failure.getErrorMessage(),
        )
