"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List

from pydantic import Field, validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "Paymenter Python"
    APP_ENV: str = "production"
    APP_SECRET: str = "CHANGE_ME"
    APP_DEBUG: bool = False

    ADMIN_NAME: str = "Administrator"
    ADMIN_EMAIL: str = "admin@example.com"
    ADMIN_PASSWORD: str = "CHANGE_ME"

    DATABASE_URL: str = "sqlite:///data/data.db"

    # Security
    SESSION_SECRET_KEY: str = "CHANGE_ME"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    ALGORITHM: str = "HS256"

    # Mail (optional, for password reset / verification)
    MAIL_FROM: str = "noreply@example.com"
    MAIL_FROM_NAME: str = "Paymenter Python"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_TLS: bool = True

    # Extension settings
    EXTENSIONS_DIR: str = "extensions"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
