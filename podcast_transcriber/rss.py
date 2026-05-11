from __future__ import annotations

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import feedparser
import requests

from .files import slugify
from .models import Episode, FeedInfo


USER_AGENT = "podcast-transcriber/0.1 (+https://local-cli)"


def fetch_feed(rss_url: str, *, timeout: float = 30.0) -> FeedInfo:
    response = requests.get(rss_url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
    response.raise_for_status()
    parsed = feedparser.parse(response.content)
    show_title = str(parsed.feed.get("title") or "Podcast").strip()
    show_slug = slugify(show_title, max_length=100, fallback="podcast")
    episodes = [
        episode
        for entry in parsed.entries
        if (episode := episode_from_entry(entry, show_title, show_slug, rss_url)) is not None
    ]
    episodes.sort(key=lambda episode: episode.pub_date or "", reverse=True)
    return FeedInfo(show_title=show_title, show_slug=show_slug, rss_url=rss_url, episodes=episodes)


def eligible_episode(episode_type: str | None) -> bool:
    if episode_type is None or episode_type == "":
        return True
    return episode_type.strip().lower() not in {"trailer", "bonus"}


def episode_from_entry(
    entry: Any,
    show_title: str,
    show_slug: str,
    rss_url: str,
) -> Episode | None:
    episode_type = get_episode_type(entry)
    if not eligible_episode(episode_type):
        return None
    audio_url = get_audio_url(entry)
    if not audio_url:
        return None
    title = str(entry.get("title") or "Untitled episode").strip()
    guid = str(
        entry.get("id")
        or entry.get("guid")
        or entry.get("link")
        or audio_url
    ).strip()
    pub_date = get_pub_date(entry)
    return Episode(
        title=title,
        guid=guid,
        pub_date=pub_date,
        duration_sec=parse_duration(get_first_present(entry, ["itunes_duration", "duration"])),
        description=str(entry.get("summary") or entry.get("description") or "").strip() or None,
        audio_url=audio_url,
        episode_type=episode_type,
        show_title=show_title,
        show_slug=show_slug,
        rss_url=rss_url,
        slug=slugify(title, max_length=80, fallback="episode"),
    )


def get_first_present(entry: Any, keys: list[str]) -> Any:
    for key in keys:
        value = entry.get(key)
        if value not in (None, ""):
            return value
    return None


def get_episode_type(entry: Any) -> str | None:
    for key, value in entry.items():
        normalized = key.lower().replace("_", "").replace(":", "")
        if normalized in {"itunesepisodetype", "episodetype"} and value:
            return str(value).strip()
    return None


def get_audio_url(entry: Any) -> str | None:
    for enclosure in entry.get("enclosures", []) or []:
        href = enclosure.get("href")
        if href:
            return str(href).strip()
    for link in entry.get("links", []) or []:
        if link.get("rel") == "enclosure" and link.get("href"):
            return str(link.get("href")).strip()
    return None


def get_pub_date(entry: Any) -> str | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        return datetime(*parsed[:6], tzinfo=UTC).isoformat()
    raw = entry.get("published") or entry.get("updated")
    if raw:
        try:
            return parsedate_to_datetime(str(raw)).astimezone(UTC).isoformat()
        except (TypeError, ValueError):
            return None
    return None


def parse_duration(raw: Any) -> int | None:
    if raw in (None, ""):
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text.isdigit():
        return int(text)
    parts = text.split(":")
    if all(part.isdigit() for part in parts):
        numbers = [int(part) for part in parts]
        if len(numbers) == 2:
            minutes, seconds = numbers
            return minutes * 60 + seconds
        if len(numbers) == 3:
            hours, minutes, seconds = numbers
            return hours * 3600 + minutes * 60 + seconds
    return None


def select_episode(feed: FeedInfo, *, latest: bool, guid: str | None, index: int | None) -> Episode:
    if latest:
        if not feed.episodes:
            raise ValueError("No eligible episodes found in feed.")
        return feed.episodes[0]
    if guid is not None:
        cleaned = guid.strip()
        for episode in feed.episodes:
            if episode.guid == cleaned:
                return episode
        raise ValueError(f"No eligible episode found with GUID: {cleaned}")
    if index is not None:
        if index < 0 or index >= len(feed.episodes):
            raise ValueError(f"Episode index {index} is out of range.")
        return feed.episodes[index]
    raise ValueError("No episode selection was provided.")
