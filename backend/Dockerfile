FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# libgl1 and libglib2.0-0 are needed by the OpenCV build that rapidocr pulls in
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 1000 app \
    && mkdir -p /data/uploads /data/indexes /home/app/.cache \
    && chown -R app:app /data /home/app/.cache

WORKDIR /app

# CPU-only torch first, otherwise sentence-transformers pulls the multi-GB CUDA build
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install -r requirements.txt

# Bake the OCR models into the image (non-root cannot write to site-packages at runtime)
RUN python -c "from rapidocr import RapidOCR; RapidOCR()" || true

COPY . .
RUN chown -R app:app /app

USER app
EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
