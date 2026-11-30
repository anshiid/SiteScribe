from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings

is_dev = settings.environment == "development"

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    docs_url="/docs" if is_dev else None,
    redoc_url=None,
    openapi_url="/openapi.json" if is_dev else None,
)
app.include_router(api_router)


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "service": "sitescribe-api", "environment": settings.environment}
