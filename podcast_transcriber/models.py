from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


SCHEMA_VERSION = 1


@dataclass(frozen=True)
class Episode:
    title: str
    guid: str
    pub_date: str | None
    duration_sec: int | None
    description: str | None
    audio_url: str
    episode_type: str | None
    show_title: str
    show_slug: str
    rss_url: str | None
    slug: str


@dataclass(frozen=True)
class FeedInfo:
    show_title: str
    show_slug: str
    rss_url: str
    episodes: list[Episode]


@dataclass(frozen=True)
class DownloadResult:
    path: Path
    final_url: str
    content_type: str | None
    size_bytes: int
    sha256: str


@dataclass(frozen=True)
class Segment:
    segment_index: int
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class TranscriptResult:
    language: str | None
    language_probability: float | None
    segments: list[Segment]
