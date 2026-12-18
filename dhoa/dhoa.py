import os
import time
from collections.abc import Iterable
from dataclasses import dataclass

import httpx2 as httpx
import msgspec

from dhoa_models_generated import Error, ListMeta, ListResponse, Work


class BaseOpenAlexAuth(httpx.Auth):
    def auth_flow(self, request: httpx.Request):
        raise NotImplementedError("Subclasses must implement auth_flow method")


class OpenAlexAuth(BaseOpenAlexAuth):
    def __init__(self, api_key: str):
        self.api_key = api_key

    def auth_flow(self, request: httpx.Request):
        request.headers["Authorization"] = f"Bearer {self.api_key}"
        yield request

    @classmethod
    def from_environment_variable(cls, env_var_name: str = "OPENALEX_API_KEY"):
        api_key = os.getenv(env_var_name)
        if not api_key:
            raise ValueError(f"Environment variable '{env_var_name}' is not set.")
        return cls(api_key=api_key)


class OpenAlexError(Exception):
    """Custom exception for OpenAlex API errors."""


@dataclass
class GenericOpenAlexError(OpenAlexError):
    err_data: Error
    response: httpx.Response

    def __str__(self):
        code = self.err_data.error
        message = self.err_data.message
        msg = f"There is an error from OpenAlex API: {code} ({message})"
        return msg


@dataclass
class RateLimitExceededError(OpenAlexError):
    err_data: Error
    reason: str
    retry_after: float
    daily_remaining_usd: int
    response: httpx.Response

    def __str__(self):
        code = self.err_data.code
        message = self.err_data.message
        msg = f"""
Rate limit has been exceeded for the OpenAlex API.
Code: {code}
Message is {message!r}
Retry after: {self.retry_after} seconds
Daily remaining USD credits: {self.daily_remaining_usd}
        """
        return msg


class IterativePagerResponse[ItemT]:
    def __init__(
        self,
        client: "OpenAlexRawClient",
        type: str,
        params: dict | None = None,
        form: type[ItemT] | None = None,
    ):
        self.client = client
        self.type = type
        self.params = params or {}
        self.form = form
        self.cursor = "*"
        self.finished = False
        self._first_page: ListResponse[ItemT] | None = None

    def _page(self) -> ListResponse[ItemT]:
        if self.finished:
            raise StopIteration("No more pages to fetch.")

        self.params["cursor"] = self.cursor
        response = self.client.get_list(self.type, params=self.params, form=self.form)
        self.cursor = response.meta.next_cursor
        if not self.cursor:
            self.finished = True
        if self._first_page is None:
            self._first_page = response
        return response

    @property
    def meta(self) -> ListMeta:
        if self._first_page is None:
            fp = self._page()
        else:
            fp = self._first_page
        return fp.meta

    @property
    def results(self) -> list[ItemT]:
        if self._first_page is None:
            fp = self._page()
        else:
            fp = self._first_page
        return fp.results

    def move_next(self) -> list[ItemT]:
        if self.finished:
            raise StopIteration("No more pages to fetch.")
        response = self._page()
        return response.results

    def iterate(self, *, pages: int | None = None) -> Iterable[ItemT]:
        while not self.finished:
            yield from self.move_next()
            if pages is not None:
                pages -= 1
                if pages <= 0:
                    break

    def __iter__(self):
        yield from self.iterate()


class OpenAlexRawClient:
    def __init__(
        self,
        base_url: str = "https://api.openalex.org",
        timeout: float = 10.0,
        auth: BaseOpenAlexAuth | None = None,
        max_retries: int = 3,
    ):
        self.client = httpx.Client(auth=auth, base_url=base_url, timeout=timeout)
        self.max_retries = max_retries

    def _handle_error(self, response: httpx.Response, attempt: int) -> float | None:

        match response.status_code:
            case 429:  # Too Many Requests
                error_data = response.json()
                error = msgspec.convert(error_data, type=Error)
                raise RateLimitExceededError(
                    err_data=error,
                    reason=error_data["reason"],
                    retry_after=error_data["retryAfter"],
                    daily_remaining_usd=error_data["dailyRemainingUsd"],
                    response=response,
                )

            case 500 | 502 | 503 | 504:  # Server errors
                return float(
                    response.headers.get("Retry-After", 2**attempt)
                )  # Exponential backoff
            case _:
                try:
                    error_data = msgspec.json.decode(response.content, type=Error)
                except msgspec.DecodeError:
                    error_data = None
                if error_data is None:
                    error_data = Error(message="<unknown error>")
                raise GenericOpenAlexError(err_data=error_data, response=response)

    def get_request(self, endpoint: str, params: dict | None = None) -> httpx.Response:
        for attempt in range(self.max_retries):  # Retry logic
            try:
                response = self.client.get(endpoint, params=params)
                response.raise_for_status()
                return response
            except httpx.HTTPStatusError as e:
                retry_after = self._handle_error(e.response, attempt)
                if not retry_after:
                    raise
                time.sleep(retry_after)

    def get_entity[T](
        self, entity: str, params: dict | None = None, form: type[T] | None = None
    ) -> T:
        response = self.get_request(f"/{entity}", params=params)
        response.raise_for_status()
        return msgspec.json.decode(response.content, type=form)

    def get_list[ItemT](
        self, type: str, params: dict | None = None, form: type[ItemT] | None = None
    ) -> ListResponse[ItemT]:
        response = self.get_request(f"/{type}", params=params)
        response.raise_for_status()
        return msgspec.json.decode(response.content, type=ListResponse[form])

    def paging[ItemT](
        self, type: str, params: dict | None = None, form: type[ItemT] | None = None
    ) -> IterativePagerResponse[ItemT]:
        return IterativePagerResponse(client=self, type=type, params=params, form=form)


client = OpenAlexRawClient(auth=OpenAlexAuth.from_environment_variable())
# work = client.get_entity("W2741809807", form=Work)
works = client.paging(
    "works",
    {
        "filter": "publication_year:2023",
        "per-page": 100,
    },
    form=Work
)
for work in works.iterate(pages=5):
    print(work.display_name)
