"""Проверки чтения настроек."""

from pathlib import Path

import pytest

from todo_bot.errors import ConfigError
from todo_bot.settings import load_settings

GOOD = {"TELEGRAM_BOT_TOKEN": "123:abc", "TODO_TIMEZONE": "Asia/Yekaterinburg"}


def test_minimal_settings() -> None:
    settings = load_settings(GOOD)

    assert settings.bot_token == "123:abc"
    assert settings.allowed_chats == frozenset()
    assert str(settings.timezone) == "Asia/Yekaterinburg"
    assert settings.storage_path == Path("tasks.json")


def test_allowed_chats_and_storage_path() -> None:
    settings = load_settings({
        **GOOD,
        "TODO_ALLOWED_CHATS": " 123456789, 987654321 ",
        "TODO_STORAGE": "data/tasks.json",
    })

    assert settings.allowed_chats == frozenset({123456789, 987654321})
    assert settings.storage_path == Path("data/tasks.json")


def test_proxy_is_optional() -> None:
    assert load_settings(GOOD).proxy is None

    settings = load_settings({**GOOD, "TELEGRAM_PROXY": " socks5://127.0.0.1:1080 "})

    assert settings.proxy == "socks5://127.0.0.1:1080"


@pytest.mark.parametrize(
    ("changes", "variable"),
    [
        ({"TELEGRAM_BOT_TOKEN": ""}, "TELEGRAM_BOT_TOKEN"),
        ({"TODO_TIMEZONE": ""}, "TODO_TIMEZONE"),
        ({"TODO_TIMEZONE": "Mars/Olympus"}, "TODO_TIMEZONE"),
        ({"TODO_ALLOWED_CHATS": "123, abc"}, "TODO_ALLOWED_CHATS"),
        ({"TELEGRAM_PROXY": "127.0.0.1:1080"}, "TELEGRAM_PROXY"),
    ],
)
def test_bad_settings_name_the_variable(changes: dict[str, str], variable: str) -> None:
    # Ошибка настройки называет переменную, которую нужно исправить.
    with pytest.raises(ConfigError, match=variable):
        load_settings({**GOOD, **changes})
