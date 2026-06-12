"""
Application configuration module.

Loads and validates environment variables using pydantic-settings.
Reads from a .env file at the project root if present.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    """
    Central configuration loaded from environment variables.

    Attributes:
        GROQ_API_KEY: Secret API key for the Groq LLM service.
                      Must be a non-empty string starting with 'gsk_'.
        APP_NAME:     Human-readable application title.
        DEBUG:        Toggle debug-level logging and verbose errors.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )

    GROQ_API_KEY: str = Field(
        ...,
        min_length=1,
        description="Groq API key (required, must not be empty)",
    )
    APP_NAME: str = "Ride Fare Aggregator API"
    DEBUG: bool = False


# Singleton instance – import this everywhere instead of re-instantiating.
settings = Settings()
