from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "SiteScribe"
    environment: str = "development"
    secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    invitation_hours: int = 48
    frontend_url: str = "http://localhost:5173"
    cors_origins: list[str] = ["http://localhost:5173"]
    rate_limit_enabled: bool = True
    ocr_enabled: bool = True
    ocr_dpi: int = 200
    ocr_max_pages: int = 60
    max_audio_mb: int = 60
    max_audio_minutes: int = 90
    whisper_model: str = "small"
    whisper_language: str = ""
    max_upload_mb: int = 15
    upload_dir: str = str(DATA_DIR / "uploads")
    embedding_backend: str = "sentence-transformers"
    embedding_model: str = "intfloat/multilingual-e5-small"
    index_dir: str = str(DATA_DIR / "indexes")
    ollama_timeout_seconds: int = 180
    ifm_timeout_seconds: int = 60
    min_vector_score: float = 0.0
    ollama_reasoning_effort: str = "none"
    database_url: str = f"sqlite:///{(DATA_DIR / 'sitescribe.db').as_posix()}"

    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "qwen3:4b-instruct"
    ifm_base_url: str = "https://api.ifm.ai/v1"
    ifm_model: str = "IFM/K2-Horizon-375B-A23B"
    ifm_api_key: str = ""


settings = Settings()
