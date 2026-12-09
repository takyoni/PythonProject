"""Проверки главного цикла: без Telegram и без настоящего времени."""

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from todo_bot import bot
from todo_bot.bot import (
    RETRY_SECONDS,
    answer_update,
    extract_message,
    fit_message,
    main,
    run,
    send_reminders,
)
from todo_bot.errors import RateLimited, TelegramError, TelegramFatal
from todo_bot.service import TodoService
from todo_bot.settings import Settings

NOW = datetime(2026, 12, 7, 12, 0)
REMIND_TIME = NOW + timedelta(hours=1)
REMINDER_TEXT = "Напоминание: №1 Позвонить маме — до 07.12 14:00"


class StopTest(Exception):
    """Заготовки кончились: эта ошибка останавливает цикл в тесте."""


class FakeTelegram:
    """Вместо Telegram: выдаёт заготовленные обновления и записывает отправленное."""

    def __init__(self) -> None:
        # Что вернёт следующий get_updates: список обновлений или исключение.
        self.updates: list[object] = []
        # Что сделает следующий send_message: None — отправит, иначе исключение.
        self.replies: list[object] = []
        self.offsets: list[int] = []
        self.sent: list[tuple[int, str]] = []

    def get_updates(self, token: str, offset: int) -> list[dict[str, Any]]:
        self.offsets.append(offset)
        return list(self._take(self.updates))

    def send_message(self, token: str, chat_id: int, text: str) -> None:
        self._take(self.replies)
        self.sent.append((chat_id, text))

    def _take(self, queue: list[object]) -> Any:
        """Забирает следующий заготовленный ответ: исключение поднимается."""
        if not queue:
            raise StopTest
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make_settings(tmp_path: Path) -> Settings:
    """Настройки бота, которому разрешён только чат 1."""
    return Settings(
        bot_token="1:abc",
        allowed_chats=frozenset({1}),
        timezone=ZoneInfo("Asia/Yekaterinburg"),
        storage_path=tmp_path / "tasks.json",
    )


def message(update_id: int, chat_id: int, text: str) -> dict[str, Any]:
    """Обновление с текстовым сообщением — в том же виде, что присылает Telegram."""
    return {"update_id": update_id, "message": {"chat": {"id": chat_id}, "text": text}}


def never_pause(seconds: float) -> None:
    raise AssertionError("Ждать в этом тесте не должны")


def at(moment: datetime) -> Callable[[], datetime]:
    return lambda: moment


def test_bot_answers_messages_and_moves_offset(tmp_path: Path) -> None:
    api = FakeTelegram()
    api.updates += [[message(10, 1, "/add дом Купить молоко"), message(11, 1, "/list")]]
    api.replies += [None, None]

    with pytest.raises(StopTest):
        run(TodoService(), make_settings(tmp_path), clock=at(NOW), pause=never_pause, api=api)

    # Первый запрос с нулём, второй — с номером после последнего обновления.
    assert api.offsets == [0, 12]
    assert api.sent == [
        (1, "Добавил: №1 Купить молоко"),
        (1, "Открытые задачи:\n№1 Купить молоко"),
    ]


def test_bot_sends_reminder_once(tmp_path: Path) -> None:
    service = TodoService()
    service.handle(1, "/add дом Позвонить маме через 2ч", NOW)
    api = FakeTelegram()
    api.updates += [[], []]
    api.replies += [None]

    with pytest.raises(StopTest):
        run(service, make_settings(tmp_path), clock=at(REMIND_TIME), pause=never_pause, api=api)

    assert api.sent == [(1, REMINDER_TEXT)]


def test_reminder_is_retried_after_network_error(tmp_path: Path) -> None:
    service = TodoService()
    service.handle(1, "/add дом Позвонить маме через 2ч", NOW)
    api = FakeTelegram()
    api.replies += [TelegramError("Telegram недоступен: нет сети"), None]
    api.updates += [[]]
    sleeps: list[float] = []

    with pytest.raises(StopTest):
        run(service, make_settings(tmp_path), clock=at(REMIND_TIME), pause=sleeps.append, api=api)

    # Первая отправка не удалась. Бот подождал и напоминание дошло со второй попытки.
    assert sleeps == [RETRY_SECONDS]
    assert api.sent == [(1, REMINDER_TEXT)]


def test_rate_limit_waits_as_long_as_telegram_asks(tmp_path: Path) -> None:
    service = TodoService()
    service.handle(1, "/add дом Позвонить маме через 2ч", NOW)
    api = FakeTelegram()
    api.replies += [RateLimited(12), None]
    api.updates += [[]]
    sleeps: list[float] = []

    with pytest.raises(StopTest):
        run(service, make_settings(tmp_path), clock=at(REMIND_TIME), pause=sleeps.append, api=api)

    assert sleeps == [12]
    assert api.sent == [(1, REMINDER_TEXT)]


def test_network_error_while_polling_is_retried(tmp_path: Path) -> None:
    api = FakeTelegram()
    api.updates += [TelegramError("Telegram недоступен: нет сети"), [message(1, 1, "/help")]]
    api.replies += [None]
    sleeps: list[float] = []

    with pytest.raises(StopTest):
        run(TodoService(), make_settings(tmp_path), clock=at(NOW), pause=sleeps.append, api=api)

    assert sleeps == [RETRY_SECONDS]
    assert len(api.sent) == 1


def test_fatal_error_stops_the_bot(tmp_path: Path) -> None:
    api = FakeTelegram()
    api.updates += [TelegramFatal("Telegram: Unauthorized")]

    # Неверный токен повторами не исправить: цикл выходит с ошибкой.
    with pytest.raises(TelegramFatal):
        run(TodoService(), make_settings(tmp_path), clock=at(NOW), pause=never_pause, api=api)


def test_failed_update_is_not_repeated(tmp_path: Path) -> None:
    # Ответ на /add не ушёл. Обновление всё равно подтверждено, иначе задача
    # создалась бы второй раз.
    service = TodoService()
    api = FakeTelegram()
    api.updates += [[message(10, 1, "/add дом Купить молоко")], [message(11, 1, "/list")]]
    api.replies += [TelegramError("Telegram недоступен"), None]
    sleeps: list[float] = []

    with pytest.raises(StopTest):
        run(service, make_settings(tmp_path), clock=at(NOW), pause=sleeps.append, api=api)

    assert sleeps == [RETRY_SECONDS]
    # Второй запрос ушёл с номером 11, а не с нулём: обновление не повторилось.
    assert api.offsets == [0, 11, 12]
    assert api.sent == [(1, "Открытые задачи:\n№1 Купить молоко")]


def test_foreign_chat_is_ignored(tmp_path: Path) -> None:
    api = FakeTelegram()

    # Разрешён только чат 1, а сообщение из чата 2.
    answer_update(TodoService(), make_settings(tmp_path), message(1, 2, "/add дом Чужая"), NOW, api)

    assert api.sent == []


def test_only_text_messages_are_taken() -> None:
    sticker = {"update_id": 1, "message": {"chat": {"id": 1}, "sticker": {"file_id": "x"}}}

    assert extract_message(sticker) is None
    assert extract_message(message(2, 1, "привет")) == (1, "привет")


def test_long_reply_is_cut_to_telegram_limit() -> None:
    short = "короткий ответ"

    assert fit_message(short) is short
    assert len(fit_message("а" * 5000)) == 4096


def test_reminder_is_sent_even_if_save_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Папки для файла нет, поэтому после отправки сохранение не удаётся.
    service = TodoService(tmp_path / "нет-папки" / "tasks.json")
    service.handle(1, "/add дом Позвонить маме через 2ч", NOW)
    api = FakeTelegram()
    api.replies += [None]

    send_reminders(service, "1:abc", REMIND_TIME, api)

    assert api.sent == [(1, REMINDER_TEXT)]
    assert "Не получилось записать" in capsys.readouterr().out


def test_main_refuses_to_start_without_settings(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TODO_TIMEZONE", raising=False)

    assert main() == 1

    # Сообщение называет переменную, которую нужно задать.
    assert "TELEGRAM_BOT_TOKEN" in capsys.readouterr().err


def test_main_stops_on_fatal_telegram_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1:abc")
    monkeypatch.setenv("TODO_TIMEZONE", "Asia/Yekaterinburg")
    monkeypatch.setenv("TODO_STORAGE", str(tmp_path / "tasks.json"))

    def fake_run(service: TodoService, settings: Settings) -> None:
        raise TelegramFatal("Telegram: Unauthorized")

    monkeypatch.setattr(bot, "run", fake_run)

    assert main() == 1

    assert "Unauthorized" in capsys.readouterr().err
