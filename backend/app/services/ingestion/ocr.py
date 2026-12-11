import logging
import threading

import numpy as np

logger = logging.getLogger(__name__)


class OcrUnavailable(Exception):
    """OCR could not run (library missing or model failed to load)."""


_engine = None
_lock = threading.Lock()


def _get_engine():
    global _engine
    with _lock:
        if _engine is None:
            try:
                from rapidocr import RapidOCR

                _engine = RapidOCR()
            except Exception as exc:
                logger.warning("OCR engine could not start: %s", type(exc).__name__)
                raise OcrUnavailable("OCR engine could not start.") from exc
        return _engine


def ocr_image(image: np.ndarray) -> str:
    """Return the text found in a BGR image (height x width x 3), one line per row of text."""
    engine = _get_engine()
    try:
        with _lock:
            result = engine(image)
    except Exception as exc:
        logger.warning("OCR failed: %s", type(exc).__name__)
        raise OcrUnavailable("OCR failed on a page.") from exc
    texts = getattr(result, "txts", None)
    if not texts:
        return ""
    return "\n".join(t for t in texts if t and t.strip())
