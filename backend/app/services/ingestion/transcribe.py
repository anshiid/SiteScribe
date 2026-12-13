import logging
import threading
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)


class TranscriptionError(Exception):
    """A problem with the recording or the speech model that we can explain to the user."""


@dataclass
class Segment:
    start: float
    end: float
    text: str


@dataclass
class Transcript:
    segments: list[Segment]
    language: str | None
    duration: float


_model = None
_lock = threading.Lock()


def format_timestamp(seconds: int) -> str:
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def group_segments(segments: list[Segment], target_chars: int = 1000) -> list[tuple[int, str]]:
    """Join speech segments into passages of about target_chars. Each passage is labelled
    with the second at which it starts."""
    blocks: list[tuple[int, str]] = []
    current: list[str] = []
    start = 0.0
    length = 0
    for segment in segments:
        if current and length + len(segment.text) + 1 > target_chars:
            blocks.append((int(start), " ".join(current)))
            current, length = [], 0
        if not current:
            start = segment.start
        current.append(segment.text)
        length += len(segment.text) + 1
    if current:
        blocks.append((int(start), " ".join(current)))
    return blocks


def _get_model():
    global _model
    if _model is None:
        try:
            from faster_whisper import WhisperModel

            _model = WhisperModel(settings.whisper_model, device="cpu", compute_type="int8")
        except Exception as exc:
            logger.warning("Speech model could not be loaded: %s", type(exc).__name__)
            raise TranscriptionError(
                "The speech model could not be loaded. The first run needs an internet "
                "connection to download it; after that, reprocess the recording."
            ) from exc
    return _model


def transcribe(path: Path, max_seconds: int | None = None) -> Transcript:
    """Transcribe a recording on the CPU, one recording at a time."""
    with _lock:
        model = _get_model()
        try:
            stream, info = model.transcribe(
                str(path),
                language=settings.whisper_language or None,
                beam_size=5,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 500},
                condition_on_previous_text=False,
            )
            if max_seconds and info.duration > max_seconds:
                raise TranscriptionError(f"Recordings are limited to {max_seconds // 60} minutes.")
            segments = [
                Segment(float(item.start), float(item.end), item.text.strip())
                for item in stream
                if item.text.strip()
            ]
        except TranscriptionError:
            raise
        except Exception as exc:
            logger.warning("Transcription failed: %s", type(exc).__name__)
            raise TranscriptionError("Could not transcribe this recording.") from exc
    return Transcript(segments, getattr(info, "language", None), float(info.duration))
