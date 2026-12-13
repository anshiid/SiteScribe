from importlib.metadata import version


def test_pyav_is_compatible_with_faster_whisper():
    """PyAV 19 removed an argument that faster-whisper 1.2.x passes to av.open(), which makes
    every transcription fail. Keep av below 19 until faster-whisper supports it."""
    av_major = int(version("av").split(".")[0])
    whisper = version("faster-whisper")
    assert not (av_major >= 19 and whisper.startswith("1.2.")), (
        f"av {version('av')} breaks faster-whisper {whisper}; install av<19"
    )
