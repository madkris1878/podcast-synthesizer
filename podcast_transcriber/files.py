from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from .models import DownloadResult, Episode, SCHEMA_VERSION, TranscriptResult


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def slugify(value: str, *, max_length: int = 80, fallback: str = "untitled") -> str:
    normalized = unicodedata.normalize("NFKD", value.strip())
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_value.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    if not slug:
        slug = fallback
    return slug[:max_length].strip("-") or fallback


def format_timestamp(seconds: float) -> str:
    total_seconds = max(0, int(seconds))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def date_prefix(pub_date: str | None) -> str:
    if pub_date:
        try:
            return datetime.fromisoformat(pub_date.replace("Z", "+00:00")).date().isoformat()
        except ValueError:
            pass
    return datetime.now(UTC).date().isoformat()


def episode_directory(root: Path, episode: Episode) -> Path:
    return root.expanduser() / episode.show_slug / f"{date_prefix(episode.pub_date)}_{episode.slug}"


def pseudo_guid_for_url(url: str) -> str:
    return "direct-mp3:" + hashlib.sha256(url.encode("utf-8")).hexdigest()


def title_from_url(url: str) -> str:
    path = urlparse(url).path
    name = Path(path).stem.strip()
    return name or "direct-audio"


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as tmp:
        tmp.write(text)
        tmp_path = Path(tmp.name)
    os.replace(tmp_path, path)


def atomic_write_json(path: Path, data: object) -> None:
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def read_json(path: Path) -> object | None:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None


def existing_audio_file(folder: Path) -> Path | None:
    for path in sorted(folder.glob("audio.*")):
        if path.name != "audio.part" and path.is_file():
            return path
    return None


def complete_transcription_exists(
    folder: Path,
    *,
    model: str,
    device: str,
    compute_type: str,
) -> bool:
    transcript = read_json(folder / "transcript.json")
    episode = read_json(folder / "episode.json")
    if not isinstance(transcript, dict) or not isinstance(episode, dict):
        return False
    if transcript.get("schema_version") != SCHEMA_VERSION:
        return False
    if episode.get("schema_version") != SCHEMA_VERSION:
        return False
    if episode.get("transcription_model") != model:
        return False
    if episode.get("transcription_device") != device:
        return False
    if episode.get("transcription_compute_type") != compute_type:
        return False
    segments = transcript.get("segments")
    return isinstance(segments, list) and len(segments) > 0


def transcript_json(
    episode: Episode,
    transcript: TranscriptResult,
    *,
    model: str,
) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "episode_guid": episode.guid,
        "model": f"faster-whisper:{model}",
        "language": transcript.language,
        "language_probability": transcript.language_probability,
        "segments": [
            {
                "segment_index": segment.segment_index,
                "start": segment.start,
                "end": segment.end,
                "text": segment.text,
            }
            for segment in transcript.segments
        ],
    }


def episode_json(
    episode: Episode,
    download: DownloadResult,
    *,
    source_type: str,
    audio_file: str,
    model: str,
    device: str,
    compute_type: str,
    transcribed_at: str,
    transcription_wall_clock_sec: float,
) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "source_type": source_type,
        "guid": episode.guid,
        "title": episode.title,
        "slug": episode.slug,
        "pub_date": episode.pub_date,
        "duration_sec": episode.duration_sec,
        "description": episode.description,
        "show_title": episode.show_title,
        "show_slug": episode.show_slug,
        "rss_url": episode.rss_url,
        "audio_url": episode.audio_url,
        "audio_final_url": download.final_url,
        "audio_file": audio_file,
        "audio_content_type": download.content_type,
        "audio_size_bytes": download.size_bytes,
        "audio_sha256": download.sha256,
        "transcribed_at": transcribed_at,
        "transcription_backend": "faster-whisper",
        "transcription_model": model,
        "transcription_device": device,
        "transcription_compute_type": compute_type,
        "transcription_wall_clock_sec": round(transcription_wall_clock_sec, 3),
    }


def feed_json(show_title: str, show_slug: str, rss_url: str) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "show_title": show_title,
        "show_slug": show_slug,
        "rss_url": rss_url,
        "last_fetched_at": utc_now_iso(),
    }


def write_outputs(
    folder: Path,
    episode: Episode,
    download: DownloadResult,
    transcript: TranscriptResult,
    *,
    source_type: str,
    model: str,
    device: str,
    compute_type: str,
    transcription_wall_clock_sec: float,
) -> None:
    transcribed_at = utc_now_iso()
    plain = "\n".join(segment.text for segment in transcript.segments) + "\n"
    timestamped = "\n".join(
        f"[{format_timestamp(segment.start)}] {segment.text}"
        for segment in transcript.segments
    ) + "\n"
    atomic_write_text(folder / "transcript.txt", plain)
    atomic_write_text(folder / "transcript_timestamps.txt", timestamped)
    atomic_write_json(folder / "transcript.json", transcript_json(episode, transcript, model=model))
    atomic_write_json(
        folder / "episode.json",
        episode_json(
            episode,
            download,
            source_type=source_type,
            audio_file=download.path.name,
            model=model,
            device=device,
            compute_type=compute_type,
            transcribed_at=transcribed_at,
            transcription_wall_clock_sec=transcription_wall_clock_sec,
        ),
    )
