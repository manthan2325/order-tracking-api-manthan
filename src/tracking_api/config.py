from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_keys: list[str] = Field(min_length=1)
    courier_timeout_seconds: float = Field(default=2.0, gt=0)
    webhook_secret: SecretStr


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()