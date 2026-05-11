from __future__ import annotations

import hashlib
import mimetypes
import os
from pathlib import Path
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from tqdm import tqdm
from urllib3.util.retry import Retry

from .files import existing_audio_file
from .models import DownloadResult
from .rss import USER_AGENT


AUDIO_EXTENSIONS = {".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus", ".mp4"}


def download_audio(url: str, folder: Path, *, force: bool = False) -> DownloadResult:
    folder.mkdir(parents=True, exist_ok=True)
    if not force:
        existing = existing_audio_file(folder)
        if existing is not None:
            return existing_download_result(existing, url)

    session = requests.Session()
    retry = Retry(
        total=3,
        connect=3,
        read=3,
        backoff_factor=0.75,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
    )
    session.mount("http://", HTTPAdapter(max_retries=retry))
    session.mount("https://", HTTPAdapter(max_retries=retry))

    with session.get(
        url,
        headers={"User-Agent": USER_AGENT},
        timeout=(10, 60),
        stream=True,
        allow_redirects=True,
    ) as response:
        response.raise_for_status()
        content_type = clean_content_type(response.headers.get("Content-Type"))
        extension = infer_extension(url, content_type)
        final_path = folder / f"audio{extension}"
        part_path = folder / "audio.part"
        total = int(response.headers.get("Content-Length") or 0)
        sha256 = hashlib.sha256()
        size_bytes = 0
        with part_path.open("wb") as handle:
            with tqdm(
                total=total or None,
                unit="B",
                unit_scale=True,
                desc="Downloading audio",
            ) as progress:
                for chunk in response.iter_content(chunk_size=1024 * 512):
                    if not chunk:
                        continue
                    handle.write(chunk)
                    sha256.update(chunk)
                    size_bytes += len(chunk)
                    progress.update(len(chunk))
        if size_bytes == 0:
            try:
                part_path.unlink()
            finally:
                raise RuntimeError("Downloaded audio file is empty.")
        os.replace(part_path, final_path)
        return DownloadResult(
            path=final_path,
            final_url=response.url,
            content_type=content_type,
            size_bytes=size_bytes,
            sha256=sha256.hexdigest(),
        )


def existing_download_result(path: Path, original_url: str) -> DownloadResult:
    sha256 = hashlib.sha256()
    size_bytes = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            sha256.update(chunk)
            size_bytes += len(chunk)
    return DownloadResult(
        path=path,
        final_url=original_url,
        content_type=mimetypes.guess_type(path.name)[0],
        size_bytes=size_bytes,
        sha256=sha256.hexdigest(),
    )


def clean_content_type(value: str | None) -> str | None:
    if not value:
        return None
    return value.split(";", 1)[0].strip().lower() or None


def infer_extension(url: str, content_type: str | None) -> str:
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix in AUDIO_EXTENSIONS:
        return suffix
    if content_type:
        guessed = mimetypes.guess_extension(content_type)
        if guessed:
            if guessed == ".mpga":
                return ".mp3"
            if guessed == ".m4v":
                return ".m4a"
            return guessed
    return ".mp3"
