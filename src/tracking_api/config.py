from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_keys: list[str] = Field(min_length=1)
    courier_timeout_seconds: float = Field(default=2.0, gt=0)
    webhook_secret: SecretStr

    swiftkart_base_url: str = "http://127.0.0.1:8001"
    bluepost_base_url: str = "http://127.0.0.1:8002"
    dashline_base_url: str = "http://127.0.0.1:8003"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
