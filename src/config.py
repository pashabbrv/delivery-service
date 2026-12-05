from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    app_name: str = "Delivery Service"
    app_env: Literal["development", "testing", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"

    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_database: str = "delivery_service"
    mysql_user: str = "delivery_user"
    mysql_password: SecretStr = SecretStr("change-me")

    redis_host: str = "127.0.0.1"
    redis_port: int = 6379
    redis_db: int = 0

    cbr_api_url: str = "https://www.cbr-xml-daily.ru/daily_json.js"

    session_cookie_name: str = "delivery_session"
    session_ttl_seconds: int = 2592000

    scheduler_interval_minutes: int = 5

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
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
