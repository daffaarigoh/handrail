from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    internal_api_key: str

    groq_api_key: str = ""
    groq_models: str = "qwen/qwen3.8-27b"
    # Kosongkan untuk memakai bawaan model.
    groq_reasoning_effort: str = ""

    embedding_model: str
    embedding_cache: str

    admin_telegram_id: str = ""
    daily_message_limit: int = 30

    refund_window_days: int = 7


settings = Settings()
