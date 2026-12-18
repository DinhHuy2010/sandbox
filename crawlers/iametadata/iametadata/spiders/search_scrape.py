from time import monotonic
from typing import TYPE_CHECKING
from urllib.parse import urlencode

import scrapy
import scrapy.http


class SearchSpider(scrapy.Spider):
    name = "ia_search"

    if TYPE_CHECKING:
        _IA_SCRAPE_URL: str
        _IA_QUERY: str
        _IA_FIELDS: str
        _IA_COUNT_PER_REQUEST: int

    @classmethod
    def from_crawler(cls, crawler, *args, **kwargs):
        self = super().from_crawler(crawler, *args, **kwargs)
        self._IA_SCRAPE_URL = crawler.settings.get("IA_SCRAPE_URL")
        self._IA_QUERY = crawler.settings.get("IA_QUERY")
        self._IA_FIELDS = crawler.settings.get("IA_FIELDS")
        self._IA_COUNT_PER_REQUEST = crawler.settings.get("IA_COUNT_PER_REQUEST")
        return self

    def build_request(self, cursor: str | None = None) -> scrapy.http.Request:
        params = {
            "q": self._IA_QUERY,
            "fields": self._IA_FIELDS,
            "count": self._IA_COUNT_PER_REQUEST,
        }
        if cursor:
            params["cursor"] = cursor
        return scrapy.Request(
            url=f"{self._IA_SCRAPE_URL}?{urlencode(params)}",
            method="GET",
            headers={"Accept": "application/json"},
            callback=self.parse,
        )

    def build_stats_request(self) -> scrapy.http.Request:
        params = {
            "q": self._IA_QUERY,
            "total_only": "true",
        }
        return scrapy.Request(
            url=f"{self._IA_SCRAPE_URL}?{urlencode(params)}",
            method="GET",
            headers={"Accept": "application/json"},
            callback=self._set_stats,
        )

    def _set_stats(self, response: scrapy.http.JsonResponse):
        data = response.json()
        self.crawler.stats.set_value("ia/search/total_results", data["total"])

    async def start(self):
        self._started_at = monotonic()
        yield self.build_stats_request()
        yield self.build_request()

    def parse(self, response: scrapy.http.JsonResponse):
        data = response.json()
        items = data["items"]
        stats = self.crawler.stats

        stats.inc_value("ia/search/pages")
        stats.inc_value("ia/search/items", len(items))

        pages = stats.get_value("ia/search/pages")
        collected = stats.get_value("ia/search/items")
        total = stats.get_value("ia/search/total_results")

        elapsed = monotonic() - self._started_at
        rate = collected / elapsed if elapsed else 0

        self.logger.info(
            "Page=%d | Items=%d/%d | Progress=%.2f%% | "
            "Rate=%.2f items/s | Latency=%.2fs | Size=%.2f MiB",
            pages,
            collected,
            total,
            collected / total * 100 if total else 0,
            rate,
            response.meta.get("download_latency", 0),
            len(response.body) / 1024**2,
        )

        yield from items

        if cursor := data.get("cursor"):
            yield self.build_request(cursor=cursor)
