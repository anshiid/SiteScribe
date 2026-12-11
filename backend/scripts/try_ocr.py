import sys
import time
from pathlib import Path

from app.services.ingestion.extractors import extract

path = Path(sys.argv[1])
start = time.time()
result = extract(path, "pdf")
print(f"pages: {result.page_count}, OCR pages: {result.ocr_pages}, seconds: {time.time() - start:.1f}")
for number, text in result.pages:
    print(f"--- page {number} ({len(text)} characters) ---")
    print(text[:600])
