import re

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.rate_limit import limiter

is_dev = settings.environment == "development"
MAX_BODY_BYTES = (settings.max_upload_mb + 1) * 1024 * 1024
MAX_UPLOAD_BODY_BYTES = (max(settings.max_upload_mb, settings.max_audio_mb) + 1) * 1024 * 1024
DOCUMENT_UPLOAD = re.compile(r"^/api/v1/projects/\d+/documents/?$")


def body_limit_for(method: str, path: str) -> int:
    """Only the document upload endpoint may receive a large body (audio recordings)."""
    if method == "POST" and DOCUMENT_UPLOAD.match(path):
        return MAX_UPLOAD_BODY_BYTES
    return MAX_BODY_BYTES

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    docs_url="/docs" if is_dev else None,
    redoc_url=None,
    openapi_url="/openapi.json" if is_dev else None,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def limit_request_size(request: Request, call_next):
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > body_limit_for(request.method, request.url.path):
        return JSONResponse({"detail": "Request body too large"}, status_code=413)
    return await call_next(request)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if not is_dev:
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    return response


app.include_router(api_router)


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "service": "sitescribe-api", "environment": settings.environment}
