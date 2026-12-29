from typing import Self
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: str = Field(pattern=r"^postgresql\+psycopg://", repr=False)
    secret_key: str = Field(min_length=32, repr=False)
    base_url: str
    auth_url: str
    auth_api_key: str | None = Field(default=None, repr=False)

    @model_validator(mode="after")
    def validate_urls(self) -> Self:
        for url in (self.base_url, self.auth_url):
            parts = urlsplit(url)
            local = parts.hostname in {"localhost", "127.0.0.1", "::1"}
            if not parts.hostname or not (
                parts.scheme == "https" or local and parts.scheme == "http"
            ):
                raise ValueError("Use HTTPS or a loopback HTTP service.")
            if parts.username or parts.query or parts.fragment or url.endswith("/"):
                raise ValueError("Use a service URL without credentials, query or trailing slash.")
        return self
