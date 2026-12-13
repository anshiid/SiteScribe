import sys
import time
from pathlib import Path

from app.services.ingestion.transcribe import format_timestamp, transcribe

path = Path(sys.argv[1])
start = time.time()
result = transcribe(path)
print(f"language: {result.language}, audio: {result.duration:.0f} s, transcription took: {time.time() - start:.0f} s")
for segment in result.segments:
    print(f"[{format_timestamp(int(segment.start))}] {segment.text!a}")
