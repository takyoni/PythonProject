"""Настройки бота: читаются из переменных окружения."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from todo_bot.errors import ConfigError

# С чего может начинаться адрес прокси.
PROXY_SCHEMES = ("http://", "https://", "socks4://", "socks4a://", "socks5://")


@dataclass(frozen=True)
class Settings:
    """Все настройки бота в одном месте."""

    # Токен бота, полученный у @BotFather.
    bot_token: str
    # Номера чатов, которым можно пользоваться ботом. Пусто — можно всем.
    allowed_chats: frozenset[int]
    # В какой таймзоне понимать «завтра 18:00» и считать сроки.
    timezone: ZoneInfo
    # Файл, в котором хранятся задачи.
    storage_path: Path
    # Прокси для связи с Telegram, например socks5://127.0.0.1:1080. None — без прокси.
    proxy: str | None = None


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    """Читает настройки из переменных окружения и проверяет их.

    environ нужен тестам: туда передаётся словарь вместо настоящих
    переменных окружения.
    """
    if environ is None:
        environ = os.environ

    token = environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if ":" not in token:
        raise ConfigError("Задайте TELEGRAM_BOT_TOKEN — токен бота, полученный у @BotFather.")

    allowed_chats: frozenset[int] = frozenset()
    raw_chats = environ.get("TODO_ALLOWED_CHATS", "").strip()
    if raw_chats:
        names = [name.strip() for name in raw_chats.split(",")]
        try:
            allowed_chats = frozenset(int(name) for name in names)
        except ValueError:
            raise ConfigError(
                "TODO_ALLOWED_CHATS — номера чатов через запятую, "
                "например 123456789 или 123456789,987654321."
            ) from None

    zone_name = environ.get("TODO_TIMEZONE", "").strip()
    if not zone_name:
        raise ConfigError(
            "Задайте TODO_TIMEZONE — название часового пояса, "
            "например Asia/Yekaterinburg или Europe/Moscow."
        )
    try:
        timezone = ZoneInfo(zone_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ConfigError(
            f"TODO_TIMEZONE: не знаю часовой пояс «{zone_name}». "
            "Нужно название вида Asia/Yekaterinburg или Europe/Moscow."
        ) from None

    storage_path = Path(environ.get("TODO_STORAGE", "tasks.json"))

    proxy = environ.get("TELEGRAM_PROXY", "").strip() or None
    if proxy is not None and not proxy.startswith(PROXY_SCHEMES):
        raise ConfigError(
            "TELEGRAM_PROXY задан неверно. Нужен адрес вида "
            "socks5://127.0.0.1:1080 или http://user:пароль@proxy:3128."
        )

    return Settings(token, allowed_chats, timezone, storage_path, proxy)
