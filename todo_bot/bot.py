"""Запуск бота: сообщения принимает библиотека aiogram и передаёт в TodoService."""

import asyncio
import logging
import sys
from collections.abc import Awaitable, Callable
from datetime import datetime
from functools import partial

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.exceptions import TelegramRetryAfter, TelegramUnauthorizedError
from aiogram.types import Message

from todo_bot.errors import ConfigError, TodoError
from todo_bot.service import TodoService
from todo_bot.settings import Settings, load_settings

# Как часто проверять, не пора ли отправить напоминание.
CHECK_SECONDS = 15
# Сколько ждать перед новой попыткой, если Telegram недоступен.
RETRY_SECONDS = 5
# Больше этого Telegram в одном сообщении не принимает.
MAX_MESSAGE_CHARS = 4096

# Функция «отправить текст в чат». Тесты подставляют вместо неё свою.
Send = Callable[[int, str], Awaitable[None]]
# Функция «подождать N секунд».
Sleep = Callable[[float], Awaitable[None]]


def now_in(settings: Settings) -> datetime:
    """Текущее время в таймзоне бота."""
    return datetime.now(settings.timezone)


def make_bot(settings: Settings) -> Bot:
    """Подключение к Telegram: напрямую или через прокси."""
    if settings.proxy is None:
        return Bot(settings.bot_token)
    return Bot(settings.bot_token, session=AiohttpSession(proxy=settings.proxy))


async def check_token(bot: Bot) -> None:
    """Проверяет токен и связь до запуска, чтобы сразу объяснить проблему."""
    try:
        await bot.me()
    except TelegramUnauthorizedError as error:
        raise ConfigError(
            f"Telegram не принимает токен TELEGRAM_BOT_TOKEN: {error.message}"
        ) from None
    except Exception as error:
        # Сюда попадает любая ошибка связи: нет сети или не отвечает прокси.
        raise ConfigError(
            f"Telegram недоступен: {error}. "
            "Проверьте доступ к api.telegram.org и настройку прокси TELEGRAM_PROXY."
        ) from None


async def run(service: TodoService, settings: Settings) -> None:
    """Запускает бота, а после остановки закрывает соединение с Telegram."""
    bot = make_bot(settings)
    try:
        await check_token(bot)
        await serve(bot, service, settings)
    finally:
        await bot.session.close()


async def serve(bot: Bot, service: TodoService, settings: Settings) -> None:
    """Принимает сообщения и отправляет напоминания, пока бот не остановят."""
    dispatcher = Dispatcher()

    @dispatcher.message()
    async def on_message(message: Message) -> None:
        # Чужим чатам не отвечаем. На сообщения без текста тоже.
        allowed = not settings.allowed_chats or message.chat.id in settings.allowed_chats
        if allowed and message.text:
            reply = fit_message(service.handle(message.chat.id, message.text, now_in(settings)))
            await message.answer(reply)

    async def send_text(chat_id: int, text: str) -> None:
        await bot.send_message(chat_id, text)

    # Два дела работают одновременно: приём сообщений и напоминания.
    asyncio.create_task(run_reminders(service, settings, send_text))
    await dispatcher.start_polling(bot)


async def run_reminders(
    service: TodoService,
    settings: Settings,
    send: Send,
    sleep: Sleep = asyncio.sleep,
    clock: Callable[[], datetime] | None = None,
) -> None:
    """Работает бесконечно: отправляет напоминания, время которых наступило.

    sleep и clock нужны тестам: туда подставляют подмены вместо настоящего
    ожидания и времени.
    """
    if clock is None:
        clock = partial(now_in, settings)
    while True:
        try:
            await send_due_reminders(service, clock(), send)
        except TelegramRetryAfter as error:
            # Telegram просит подождать. Напоминание осталось в списке и уйдёт дальше.
            await sleep(error.retry_after)
        except Exception as error:
            # Цикл не должен останавливаться молча: пишем об ошибке и пробуем снова.
            print(
                f"Проблема с отправкой напоминаний: {error}."
                f" Новая попытка через {RETRY_SECONDS} с.",
                flush=True,
            )
            await sleep(RETRY_SECONDS)
        await sleep(CHECK_SECONDS)


async def send_due_reminders(service: TodoService, now: datetime, send: Send) -> None:
    """Один проход: отправляет напоминания, время которых наступило."""
    reminders = service.due_reminders(now)
    for reminder in reminders:
        await send(reminder.chat_id, reminder.text)
        service.mark_sent(reminder)
    if reminders:
        warning = service.save()
        if warning:
            print(warning.strip(), flush=True)


def fit_message(text: str) -> str:
    """Обрезает текст до лимита Telegram, чтобы длинный список задач дошёл."""
    if len(text) <= MAX_MESSAGE_CHARS:
        return text
    return text[:MAX_MESSAGE_CHARS - 1] + "…"


def main() -> int:
    """Запускает бота. Это входная точка команды todo-bot."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        settings = load_settings()
        service = TodoService(settings.storage_path)
        asyncio.run(run(service, settings))
    except TodoError as error:
        # Настройки заданы неверно, Telegram недоступен или файл с задачами повреждён.
        print(f"Не могу запустить бота: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nБот остановлен.")
    return 0
