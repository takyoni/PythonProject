"""Главный цикл бота: забирает сообщения из Telegram и отвечает на них."""

import sys
import time
from collections.abc import Callable
from datetime import datetime
from functools import partial
from typing import Any, Protocol

from todo_bot import telegram
from todo_bot.errors import RateLimited, TelegramError, TelegramFatal, TodoError
from todo_bot.service import TodoService
from todo_bot.settings import Settings, load_settings

# Сколько ждать перед новой попыткой, если Telegram недоступен.
RETRY_SECONDS = 5
# Больше этого Telegram в одном сообщении не принимает.
MAX_MESSAGE_CHARS = 4096


class TelegramApi(Protocol):
    """Что боту нужно от Telegram: два метода.

    Настоящий модуль telegram и fake в тестах умеют одно и то же, поэтому
    бот работает с обоими.
    """

    def get_updates(self, token: str, offset: int) -> list[dict[str, Any]]: ...

    def send_message(self, token: str, chat_id: int, text: str) -> None: ...


def now_in(settings: Settings) -> datetime:
    """Текущее время в таймзоне бота."""
    return datetime.now(settings.timezone)


def run(
    service: TodoService,
    settings: Settings,
    clock: Callable[[], datetime] | None = None,
    pause: Callable[[float], None] = time.sleep,
    api: TelegramApi = telegram,
) -> None:
    """Работает бесконечно, пока её не остановят (Ctrl+C) или не закончится токен.

    clock, pause и api нужны тестам: туда подставляют fake-объекты вместо
    настоящего времени, ожидания и Telegram.
    """
    if clock is None:
        clock = partial(now_in, settings)
    offset = 0  # 0 — «отдай всё, что накопилось»; дальше — номер следующего обновления
    while True:
        try:
            send_reminders(service, settings.bot_token, clock(), api)
            updates = api.get_updates(settings.bot_token, offset)
            for update in updates:
                # Такой offset подтверждает, что обновление обработано, и Telegram
                # его больше не пришлёт.
                offset = update["update_id"] + 1
                answer_update(service, settings, update, clock(), api)
        except RateLimited as error:
            pause(error.seconds)
        except TelegramFatal:
            # С этим бот сам не справится. Выходим: main() объяснит причину.
            raise
        except TelegramError as error:
            print(f"Проблема с Telegram: {error}. Новая попытка через {RETRY_SECONDS} с.", flush=True)
            pause(RETRY_SECONDS)


def send_reminders(service: TodoService, token: str, now: datetime, api: TelegramApi) -> None:
    """Отправляет напоминания, время которых наступило."""
    reminders = service.due_reminders(now)
    for reminder in reminders:
        api.send_message(token, reminder.chat_id, reminder.text)
        service.mark_sent(reminder)
    if reminders:
        warning = service.save()
        if warning:
            print(warning.strip(), flush=True)


def answer_update(
    service: TodoService,
    settings: Settings,
    update: dict[str, Any],
    now: datetime,
    api: TelegramApi,
) -> None:
    """Отвечает на одно сообщение, если оно текстовое и из разрешённого чата."""
    message = extract_message(update)
    if message is None:
        return
    chat_id, text = message
    if settings.allowed_chats and chat_id not in settings.allowed_chats:
        return
    reply = fit_message(service.handle(chat_id, text, now))
    api.send_message(settings.bot_token, chat_id, reply)


def extract_message(update: dict[str, Any]) -> tuple[int, str] | None:
    """Достаёт из обновления номер чата и текст. Если это не текст — None."""
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    text = message.get("text")
    if not isinstance(text, str):
        return None
    return int(chat["id"]), text


def fit_message(text: str) -> str:
    """Обрезает текст до лимита Telegram, чтобы длинный список задач дошёл."""
    if len(text) <= MAX_MESSAGE_CHARS:
        return text
    return text[:MAX_MESSAGE_CHARS - 1] + "…"


def main() -> int:
    """Запускает бота. Это входная точка команды todo-bot."""
    try:
        settings = load_settings()
        service = TodoService(settings.storage_path)
    except TodoError as error:
        # Настройки заданы неверно или файл с задачами повреждён.
        print(f"Не могу запустить бота: {error}", file=sys.stderr)
        return 1
    print("Бот запущен. Для остановки нажмите Ctrl+C.", flush=True)
    try:
        run(service, settings)
    except TelegramFatal as error:
        print(f"Останавливаюсь: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nБот остановлен.", flush=True)
    return 0
