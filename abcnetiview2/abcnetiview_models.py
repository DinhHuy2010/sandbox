from __future__ import annotations

import msgspec


class RepeatEvent(msgspec.Struct, kw_only=True):
    ch: str
    dt: str


class AccessService(msgspec.Struct, kw_only=True):
    access_service_ref: str
    access_service_language: str


class Programme(msgspec.Struct, kw_only=True):
    # Required
    start_time: str
    end_time: str
    show_type: str
    title: str
    description: str
    length: float
    rating: str

    # Optional
    show_id: int | msgspec.UnsetType = msgspec.UNSET
    episode_title: str | msgspec.UnsetType = msgspec.UNSET
    episode_num: int | msgspec.UnsetType = msgspec.UNSET
    series_num: int | msgspec.UnsetType = msgspec.UNSET
    consumer_advice: str | msgspec.UnsetType = msgspec.UNSET
    repeat: bool | msgspec.UnsetType = msgspec.UNSET
    captioning: bool | msgspec.UnsetType = msgspec.UNSET
    live: bool | msgspec.UnsetType = msgspec.UNSET
    genres: list[str] | msgspec.UnsetType = msgspec.UNSET
    crid: str | msgspec.UnsetType = msgspec.UNSET

    series_crid: str | msgspec.UnsetType = msgspec.field(
        name="series-crid",
        default=msgspec.UNSET,
    )

    image_file: str | msgspec.UnsetType = msgspec.UNSET
    access_service: AccessService | msgspec.UnsetType = msgspec.UNSET
    repeat_events: list[RepeatEvent] | msgspec.UnsetType = msgspec.UNSET
    prog_slug: str | msgspec.UnsetType = msgspec.UNSET
    onair_title: str | msgspec.UnsetType = msgspec.UNSET


class Channel(msgspec.Struct, kw_only=True):
    channel: str
    listing: list[Programme]


class EPG(msgspec.Struct, kw_only=True):
    region: str
    date: str
    schedule: list[Channel]


