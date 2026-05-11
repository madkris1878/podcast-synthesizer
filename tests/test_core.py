from pathlib import Path

from podcast_transcriber.files import (
    atomic_write_json,
    complete_transcription_exists,
    format_timestamp,
    slugify,
)
from podcast_transcriber.models import SCHEMA_VERSION
from podcast_transcriber.rss import eligible_episode, parse_duration, select_episode
from podcast_transcriber.models import Episode, FeedInfo


def episode(index: int, guid: str | None = None) -> Episode:
    return Episode(
        title=f" Episode {index} ",
        guid=guid or f"guid-{index}",
        pub_date=f"2026-05-{10 - index:02d}T00:00:00+00:00",
        duration_sec=60,
        description=None,
        audio_url=f"https://example.com/{index}.mp3",
        episode_type=None,
        show_title="Show",
        show_slug="show",
        rss_url="https://example.com/feed.xml",
        slug=f"episode-{index}",
    )


def test_slugify_handles_whitespace_punctuation_and_non_ascii() -> None:
    assert slugify("  Iran War & Trump's Europe Troop Drawdown: What Comes Next?  ") == (
        "iran-war-trump-s-europe-troop-drawdown-what-comes-next"
    )
    assert slugify("Caf\u00e9 \u2014 State Capacity") == "cafe-state-capacity"


def test_timestamp_formatting() -> None:
    assert format_timestamp(0) == "00:00:00"
    assert format_timestamp(4.9) == "00:00:04"
    assert format_timestamp(3723) == "01:02:03"


def test_episode_type_filtering() -> None:
    assert eligible_episode(None)
    assert eligible_episode("")
    assert eligible_episode("full")
    assert not eligible_episode("trailer")
    assert not eligible_episode("BONUS")


def test_parse_duration() -> None:
    assert parse_duration("123") == 123
    assert parse_duration("04:05") == 245
    assert parse_duration("01:02:03") == 3723
    assert parse_duration("not a duration") is None


def test_select_episode_modes() -> None:
    feed = FeedInfo("Show", "show", "https://example.com/feed.xml", [episode(0), episode(1, "target")])
    assert select_episode(feed, latest=True, guid=None, index=None).guid == "guid-0"
    assert select_episode(feed, latest=False, guid="target", index=None).title == " Episode 1 "
    assert select_episode(feed, latest=False, guid=None, index=1).guid == "target"


def test_complete_transcription_exists_detects_valid_output(tmp_path: Path) -> None:
    atomic_write_json(
        tmp_path / "transcript.json",
        {
            "schema_version": SCHEMA_VERSION,
            "segments": [{"segment_index": 0, "start": 0, "end": 1, "text": "hello"}],
        },
    )
    atomic_write_json(
        tmp_path / "episode.json",
        {
            "schema_version": SCHEMA_VERSION,
            "transcription_model": "turbo",
            "transcription_device": "cpu",
            "transcription_compute_type": "int8",
        },
    )
    assert complete_transcription_exists(
        tmp_path,
        model="turbo",
        device="cpu",
        compute_type="int8",
    )
    assert not complete_transcription_exists(
        tmp_path,
        model="small",
        device="cpu",
        compute_type="int8",
    )
