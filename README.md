# Podcast Synthesizer

A local CLI for downloading a podcast episode from an RSS feed or direct audio URL,
transcribing it with `faster-whisper`, and writing durable transcript artifacts for
future search, embeddings, and Q&A workflows.

## Setup

Python 3.11 or newer is recommended.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

If `python3.11` is not installed, install it first, for example with Homebrew:

```bash
brew install python@3.11
```

## Usage

List episodes in a feed:

```bash
python -m podcast_transcriber --rss "https://feeds.megaphone.fm/VMP3740058044" --list
```

Transcribe the latest eligible episode:

```bash
python -m podcast_transcriber --rss "https://feeds.megaphone.fm/VMP3740058044" --latest
```

Transcribe by index:

```bash
python -m podcast_transcriber --rss "<RSS_FEED_URL>" --index 0
```

Transcribe a direct audio URL:

```bash
python -m podcast_transcriber --mp3 "https://example.com/episode.mp3"
```

Outputs are written outside the repo by default:

```text
~/podcasts/{show-slug}/{YYYY-MM-DD}_{episode-slug}/
```

Each episode folder contains:

- `audio.{ext}`
- `transcript.txt`
- `transcript_timestamps.txt`
- `transcript.json`
- `episode.json`

## Development

Run the focused test suite:

```bash
pytest
```
