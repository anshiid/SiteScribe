from types import SimpleNamespace

import pytest

from app.services.ingestion import extractors
from app.services.ingestion.extractors import ExtractionError, extract
from app.services.ingestion.storage import _looks_like_audio, detect_kind
from app.services.ingestion.transcribe import (
    Segment,
    Transcript,
    TranscriptionError,
    format_timestamp,
    group_segments,
)
from app.services.qa.answering import citation_label


def test_format_timestamp():
    assert format_timestamp(0) == "0:00"
    assert format_timestamp(5) == "0:05"
    assert format_timestamp(754) == "12:34"
    assert format_timestamp(3725) == "1:02:05"


def test_group_segments_builds_passages_with_start_seconds():
    segments = [Segment(i * 10.0, i * 10.0 + 5, "a" * 400) for i in range(4)]
    blocks = group_segments(segments)
    assert [start for start, _ in blocks] == [0, 20]
    assert all(len(text) <= 1000 for _, text in blocks)


def test_audio_extraction_uses_the_transcript(tmp_path, monkeypatch):
    path = tmp_path / "meeting.wav"
    path.write_bytes(b"not decoded in this test")
    transcript = Transcript(
        [Segment(0.0, 4.0, "Ahmed will submit the permit."), Segment(65.0, 70.0, "Sara will finish the survey.")],
        "en",
        70.0,
    )
    monkeypatch.setattr(extractors, "transcribe", lambda p, max_seconds=None: transcript)
    result = extract(path, "audio")
    assert result.page_count is None
    assert result.pages == [(0, "Ahmed will submit the permit. Sara will finish the survey.")]


def test_recording_without_speech_is_refused(tmp_path, monkeypatch):
    path = tmp_path / "silence.wav"
    path.write_bytes(b"x")
    monkeypatch.setattr(extractors, "transcribe", lambda p, max_seconds=None: Transcript([], "en", 3.0))
    with pytest.raises(ExtractionError, match="No speech"):
        extract(path, "audio")


def test_transcription_problems_become_clear_messages(tmp_path, monkeypatch):
    path = tmp_path / "long.wav"
    path.write_bytes(b"x")

    def fail(p, max_seconds=None):
        raise TranscriptionError("Recordings are limited to 90 minutes.")

    monkeypatch.setattr(extractors, "transcribe", fail)
    with pytest.raises(ExtractionError, match="limited to 90 minutes"):
        extract(path, "audio")


def test_audio_types_are_allowed_and_checked_by_content():
    assert detect_kind("meeting.MP3") == (".mp3", "audio")
    assert _looks_like_audio(b"RIFF\x00\x00\x00\x00WAVEfmt ")
    assert _looks_like_audio(b"ID3\x04\x00")
    assert _looks_like_audio(b"\x00\x00\x00\x18ftypM4A ")
    assert _looks_like_audio(b"\xff\xfb\x90\x00")
    assert not _looks_like_audio(b"%PDF-1.7")
    assert not _looks_like_audio(b"hello world, this is text")


def test_citation_label_shows_time_for_audio_and_pages_for_pdf():
    def hit(file_type, page, name, start=None):
        return SimpleNamespace(chunk=SimpleNamespace(page_number=page, start_seconds=start), document=SimpleNamespace(filename=name, file_type=file_type))

    assert citation_label(hit("audio", None, "m.wav", 754)) == "m.wav, at 12:34"
    assert citation_label(hit("audio", None, "m.wav", 0)) == "m.wav, at 0:00"
    assert citation_label(hit("pdf", 2, "r.pdf")) == "r.pdf, p. 2"
    assert citation_label(hit("txt", None, "n.txt")) == "n.txt"
