from __future__ import annotations

import argparse
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from .download import download_audio
from .files import (
    atomic_write_json,
    complete_transcription_exists,
    episode_directory,
    feed_json,
    pseudo_guid_for_url,
    slugify,
    title_from_url,
    write_outputs,
)
from .models import Episode
from .rss import fetch_feed, select_episode
from .transcriber import transcribe


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Download and transcribe podcast episodes.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--rss", help="Podcast RSS feed URL.")
    source.add_argument("--mp3", help="Direct audio URL to download and transcribe.")

    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--latest", action="store_true", help="Transcribe newest eligible episode.")
    selection.add_argument("--guid", help="Transcribe the episode with this GUID.")
    selection.add_argument("--index", type=int, help="Transcribe nth newest eligible episode, zero-indexed.")
    selection.add_argument("--list", action="store_true", help="List eligible episodes without transcribing.")

    parser.add_argument("--output-dir", default="~/podcasts", help="Output root directory.")
    parser.add_argument("--model", default="turbo", help="faster-whisper model name.")
    parser.add_argument("--device", default="cpu", help="faster-whisper device.")
    parser.add_argument("--compute-type", default="int8", help="faster-whisper compute type.")
    parser.add_argument("--force", action="store_true", help="Re-run transcription.")
    parser.add_argument("--force-download", action="store_true", help="Re-download audio.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        validate_args(parser, args)
        if args.rss:
            return run_rss(args)
        return run_direct_audio(args)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def validate_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if args.rss and not (args.latest or args.guid is not None or args.index is not None or args.list):
        parser.error("RSS mode requires one of --latest, --guid, --index, or --list.")
    if args.mp3 and (args.latest or args.guid is not None or args.index is not None or args.list):
        parser.error("--mp3 cannot be combined with RSS episode selection options.")


def run_rss(args: argparse.Namespace) -> int:
    feed = fetch_feed(args.rss)
    if args.list:
        print_episode_list(feed.episodes)
        return 0

    episode = select_episode(feed, latest=args.latest, guid=args.guid, index=args.index)
    root = Path(args.output_dir).expanduser()
    show_dir = root / episode.show_slug
    show_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_json(show_dir / "feed.json", feed_json(feed.show_title, feed.show_slug, feed.rss_url))
    return process_episode(args, episode, source_type="rss")


def run_direct_audio(args: argparse.Namespace) -> int:
    title = title_from_url(args.mp3)
    today = datetime.now(UTC).date().isoformat()
    show_title = "Direct Audio"
    show_slug = "direct-audio"
    episode = Episode(
        title=title,
        guid=pseudo_guid_for_url(args.mp3),
        pub_date=f"{today}T00:00:00+00:00",
        duration_sec=None,
        description=None,
        audio_url=args.mp3,
        episode_type=None,
        show_title=show_title,
        show_slug=show_slug,
        rss_url=None,
        slug=slugify(title, max_length=80, fallback="direct-audio"),
    )
    return process_episode(args, episode, source_type="direct_mp3")


def process_episode(args: argparse.Namespace, episode: Episode, *, source_type: str) -> int:
    root = Path(args.output_dir).expanduser()
    folder = episode_directory(root, episode)
    folder.mkdir(parents=True, exist_ok=True)

    if not args.force and complete_transcription_exists(
        folder,
        model=args.model,
        device=args.device,
        compute_type=args.compute_type,
    ):
        print(f"Already transcribed: {episode.title}")
        print(f"Output: {folder}")
        return 0

    print(f"Episode: {episode.title}")
    print(f"Output: {folder}")
    download = download_audio(episode.audio_url, folder, force=args.force_download)

    started = time.perf_counter()
    transcript = transcribe(
        download.path,
        model=args.model,
        device=args.device,
        compute_type=args.compute_type,
    )
    elapsed = time.perf_counter() - started
    write_outputs(
        folder,
        episode,
        download,
        transcript,
        source_type=source_type,
        model=args.model,
        device=args.device,
        compute_type=args.compute_type,
        transcription_wall_clock_sec=elapsed,
    )

    print("Done.")
    print(f"Segments: {len(transcript.segments)}")
    print(f"Transcription wall clock: {elapsed:.1f}s")
    print(f"Output: {folder}")
    return 0


def print_episode_list(episodes: list[Episode]) -> None:
    if not episodes:
        print("No eligible episodes found.")
        return
    for index, episode in enumerate(episodes):
        date = episode.pub_date[:10] if episode.pub_date else "unknown-date"
        duration = str(episode.duration_sec) if episode.duration_sec is not None else "unknown"
        episode_type = episode.episode_type or "full/missing"
        print(
            f"{index:3d}  {date}  {duration:>7}  {episode_type:12s}  "
            f"{episode.title}  [{episode.guid}]"
        )
