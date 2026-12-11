"""Проверки отправки напоминаний. Telegram заменён функцией-заглушкой."""

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from aiogram.client.session.aiohttp import AiohttpSession

from todo_bot.bot import fit_message, make_bot, send_due_reminders
from todo_bot.service import TodoService
from todo_bot.settings import Settings

NOW = datetime(2026, 12, 11, 12, 0)
REMIND_TIME = NOW + timedelta(hours=1)
REMINDER_TEXT = "Напоминание: №1 Позвонить маме — до 11.12 14:00"


class FakeSend:
    """Вместо отправки в Telegram: записывает текст и может поднять ошибку."""

    def __init__(self, *failures: Exception) -> None:
        self.failures = list(failures)
        self.sent: list[tuple[int, str]] = []

    async def __call__(self, chat_id: int, text: str) -> None:
        if self.failures:
            raise self.failures.pop(0)
        self.sent.append((chat_id, text))


def make_settings(tmp_path: Path) -> Settings:
    return Settings("1:abc", frozenset(), ZoneInfo("Asia/Yekaterinburg"), tmp_path / "tasks.json")


def service_with_reminder(tmp_path: Path) -> TodoService:
    """Бот с одной задачей, напоминание о которой наступает в REMIND_TIME."""
    service = TodoService(tmp_path / "tasks.json")
    service.handle(1, "/add дом Позвонить маме через 2ч", NOW)
    return service


def test_due_reminders_are_sent_and_marked(tmp_path: Path) -> None:
    service = service_with_reminder(tmp_path)
    send = FakeSend()

    asyncio.run(send_due_reminders(service, REMIND_TIME, send))
    asyncio.run(send_due_reminders(service, REMIND_TIME, send))

    # Второй проход ничего не отправляет: напоминание уже отмечено отправленным.
    assert send.sent == [(1, REMINDER_TEXT)]


def test_failed_reminder_is_not_marked_as_sent(tmp_path: Path) -> None:
    service = service_with_reminder(tmp_path)
    failing = FakeSend(OSError("нет сети"))

    with pytest.raises(OSError):
        asyncio.run(send_due_reminders(service, REMIND_TIME, failing))

    # Напоминание осталось в списке: следующая попытка его отправит.
    send = FakeSend()
    asyncio.run(send_due_reminders(service, REMIND_TIME, send))

    assert send.sent == [(1, REMINDER_TEXT)]


def test_long_reply_is_cut_to_telegram_limit() -> None:
    short = "короткий ответ"

    assert fit_message(short) is short
    assert len(fit_message("а" * 5000)) == 4096


def test_bot_uses_proxy_setting(tmp_path: Path) -> None:
    plain = make_bot(make_settings(tmp_path))
    behind_proxy = make_bot(replace(make_settings(tmp_path), proxy="socks5://127.0.0.1:1080"))

    assert isinstance(plain.session, AiohttpSession)
    assert isinstance(behind_proxy.session, AiohttpSession)
    assert plain.session.proxy is None
    assert behind_proxy.session.proxy == "socks5://127.0.0.1:1080"
