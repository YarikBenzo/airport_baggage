import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv
from sqlalchemy import URL


class ConfigError(Exception):
    pass


APP_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
load_dotenv(APP_DIR / ".env")


def database_url(owner=False):
    user_key = "DB_OWNER_USER" if owner else "DB_USER"
    password_key = "DB_OWNER_PASSWORD" if owner else "DB_PASSWORD"
    user = os.getenv(user_key, "baggage_owner" if owner else "baggage_app")
    password = os.getenv(password_key)
    if not password:
        raise ConfigError(f"Укажите {password_key} для подключения к PostgreSQL.")
    try:
        port = int(os.getenv("DB_PORT", "5432"))
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise ConfigError("DB_PORT должен содержать номер порта от 1 до 65535.") from None
    return URL.create(
        "postgresql+psycopg",
        username=user,
        password=password,
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=port,
        database=os.getenv("DB_NAME", "airport_baggage"),
    )


def app_timezone():
    try:
        return ZoneInfo(os.getenv("APP_TIMEZONE", "Europe/Moscow"))
    except ZoneInfoNotFoundError:
        raise ConfigError("Укажите правильный часовой пояс в APP_TIMEZONE.") from None
