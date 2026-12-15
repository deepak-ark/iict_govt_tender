from functools import lru_cache
from typing import List

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Application
    APP_NAME: str = "IICT Resume & Placement Platform"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    SECRET_KEY: str = "dev-secret-change-me"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 43200
    CORS_ORIGINS: str = "http://localhost:4200,http://13.204.185.75,http://13.204.185.75:8080"
    API_PUBLIC_BASE_URL: str = "http://localhost:8010"
    FRONTEND_BASE_URL: str = "http://localhost:4200"

    # Database
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_NAME: str = "iict_resume"
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DATABASE_URL: str = ""

    # Redis / Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # AI gateway
    AI_PROVIDER: str = "deepseek"
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_API_BASE: str = "https://api.deepseek.com"
    DEEPSEEK_MODEL: str = "deepseek-chat"
    # .env may name the OpenAI key AI_API_KEY
    OPENAI_API_KEY: str = Field(default="", validation_alias=AliasChoices("OPENAI_API_KEY", "AI_API_KEY"))
    # Model used for the OpenAI web-search tender lookup (Responses API + web_search tool)
    OPENAI_SEARCH_MODEL: str = ""  # empty = OPENAI_MODEL
    OPENAI_MODEL: str = "gpt-4o-mini"
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-5-5"
    AI_REQUEST_TIMEOUT_SECONDS: int = 60

    # Storage
    STORAGE_BACKEND: str = "local"
    STORAGE_LOCAL_PATH: str = "./storage"
    MAX_RESUME_SIZE_MB: int = 10
    MAX_PROOF_SIZE_MB: int = 10

    # Scheduler
    DEFAULT_JOB_EXTRACTION_CRON: str = "0 7 * * *"
    # AI Job Finder: refreshes every programme's job-target openings (midnight IST by default).
    JOB_FINDER_CRON: str = "0 0 * * *"
    # Optional live job-search providers (free-tier keys). Without any, the finder falls back to AI opportunity profiles.
    ADZUNA_APP_ID: str = ""
    ADZUNA_APP_KEY: str = ""
    JOOBLE_API_KEY: str = ""
    SCHEDULER_TIMEZONE: str = "Asia/Kolkata"

    # Notifications — choose "ses", "mandrill", or "azure" (Microsoft Graph).
    EMAIL_PROVIDER: str = "ses"
    MANDRILL_API_KEY: str = ""
    MANDRILL_API_BASE: str = "https://mandrillapp.com/api/1.0"
    GRAPH_TENANT_ID: str = ""
    GRAPH_CLIENT_ID: str = ""
    GRAPH_CLIENT_SECRET: str = ""
    GRAPH_SENDER_EMAIL: str = ""
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_SESSION_TOKEN: str = ""
    AWS_SES_REGION: str = Field(default="ap-south-1", validation_alias=AliasChoices("AWS_SES_REGION", "AWS_REGION"))
    # Verified SES sender for the tender digest; falls back to NOTIFY_FROM_EMAIL when empty
    AWS_FROM_EMAIL: str = ""
    AWS_SES_CONFIGURATION_SET: str = ""
    NOTIFY_FROM_EMAIL: str = "noreply@iict.example"
    NOTIFY_FROM_NAME: str = "IICT Resume Platform"
    NOTIFY_ADMIN_EMAILS: str = ""

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def notify_admin_emails_list(self) -> List[str]:
        return [e.strip() for e in self.NOTIFY_ADMIN_EMAILS.split(",") if e.strip()]

    @property
    def sqlalchemy_database_uri(self):
        if self.DATABASE_URL:
            return self.DATABASE_URL

        return URL.create(
            drivername="mysql+pymysql",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=int(self.DB_PORT),
            database=self.DB_NAME,
            query={"charset": "utf8mb4"},
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
