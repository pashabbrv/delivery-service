from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    app_name: str
    app_env: Literal["development", "testing", "production"]
    debug: bool
    log_level: str

    mysql_host: str
    mysql_port: int = Field(gt=0, le=65535)
    mysql_database: str
    mysql_user: str
    mysql_password: SecretStr

    redis_host: str
    redis_port: int = Field(gt=0, le=65535)
    redis_db: int = Field(ge=0)

    cbr_api_url: str
    cbr_cache_ttl_seconds: int = Field(gt=0)
    cbr_request_timeout_seconds: float = Field(gt=0)

    calculation_batch_size: int = Field(gt=0)

    session_cookie_name: str
    session_ttl_seconds: int = Field(gt=0)

    scheduler_interval_minutes: int = Field(gt=0)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="mysql+aiomysql",
            username=self.mysql_user,
            password=self.mysql_password.get_secret_value(),
            host=self.mysql_host,
            port=self.mysql_port,
            database=self.mysql_database,
        )

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


settings = Settings()
