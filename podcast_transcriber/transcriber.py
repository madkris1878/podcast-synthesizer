from __future__ import annotations

from pathlib import Path

from tqdm import tqdm

from .models import Segment, TranscriptResult


def transcribe(
    audio_path: Path,
    *,
    model: str = "turbo",
    device: str = "cpu",
    compute_type: str = "int8",
) -> TranscriptResult:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency 'faster-whisper'. Install requirements before transcribing."
        ) from exc

    whisper_model = WhisperModel(model, device=device, compute_type=compute_type)
    segments_iter, info = whisper_model.transcribe(str(audio_path))
    segments: list[Segment] = []
    for index, segment in enumerate(tqdm(segments_iter, desc="Transcribing")):
        segments.append(
            Segment(
                segment_index=index,
                start=round(float(segment.start), 3),
                end=round(float(segment.end), 3),
                text=str(segment.text).strip(),
            )
        )
    if not segments:
        raise RuntimeError("Transcription completed without producing any segments.")
    return TranscriptResult(
        language=getattr(info, "language", None),
        language_probability=getattr(info, "language_probability", None),
        segments=segments,
    )
