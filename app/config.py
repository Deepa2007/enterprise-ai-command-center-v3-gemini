from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "Enterprise AI Command Center"
    environment: str = "development"
    database_url: str = "sqlite:///./enterprise_ai_v2.db"
    jwt_secret: str = "unsafe-development-secret-change-me"
    jwt_expire_minutes: int = 480
    bootstrap_admin_username: str = "admin"
    bootstrap_admin_password: str = "ChangeThis-Immediately-123!"
    # The OpenAI SDK is used as a compatibility client for Gemini or OpenAI.
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    openai_model: str = "gemini-4-hydrogen"
    openai_embedding_model: str = "gemini-embedding-2"
    require_llm: bool = False
    max_upload_mb: int = 15
    chunk_size: int = 900
    chunk_overlap: int = 120
    github_token: str | None = None
    github_api_url: str = "https://api.github.com"
    slack_webhook_url: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_starttls: bool = True
    business_database_url: str | None = None
    business_allowed_tables: str = ""
    docker_worker_image: str = "enterprise-ai-worker:3.0"
    enable_docker_runner: bool = False
    workspace_max_mb: int = 20
    sql_max_rows: int = 200
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

settings = Settings()
