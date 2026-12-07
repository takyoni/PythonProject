"""Запросы к серверу Telegram.

Без библиотек: боту нужны всего два метода Bot API — забрать новые сообщения
и отправить текст. Каждый метод — это HTTPS-запрос с JSON-телом.
"""

import http.client
import json
import urllib.error
import urllib.request
from typing import Any

from todo_bot.errors import RateLimited, TelegramError, TelegramFatal

# Сколько секунд ждать новые сообщения в одном запросе (длинный опрос).
LONG_POLL_SECONDS = 30
# Запрос может висеть LONG_POLL_SECONDS, поэтому таймаут ставим с запасом.
TIMEOUT_SECONDS = LONG_POLL_SECONDS + 10


def get_updates(token: str, offset: int) -> list[dict[str, Any]]:
    """Новые сообщения. offset — номер обновления, с которого нужны новые."""
    result = call("getUpdates", token, {"offset": offset, "timeout": LONG_POLL_SECONDS})
    return list(result)


def send_message(token: str, chat_id: int, text: str) -> None:
    """Отправляет текст в чат."""
    call("sendMessage", token, {"chat_id": chat_id, "text": text})


def call(method: str, token: str, payload: dict[str, Any]) -> Any:
    """Вызывает метод Bot API и возвращает поле result из ответа.

    На любую проблему отвечает своим исключением. RateLimited — подождать
    и повторить, TelegramFatal — остановиться, TelegramError — другие сбои.
    """
    request = urllib.request.Request(
        url=f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            answer = json.loads(response.read())
    except urllib.error.HTTPError as error:
        # Telegram ответил, но с ошибкой. Тело ответа объясняет, какой.
        # Эта ветка стоит раньше общей ошибки сети: HTTPError — её частный случай.
        raise describe_error(error.code, error.read()) from None
    except (OSError, http.client.HTTPException) as error:
        # Сеть недоступна, ответ не дошёл или оборвался.
        raise TelegramError(f"Telegram недоступен: {error}") from error
    if not answer["ok"]:
        raise describe_error(0, json.dumps(answer).encode("utf-8"))
    return answer["result"]


def describe_error(status: int, body: bytes) -> TelegramError:
    """Превращает ошибку Telegram в подходящее своё исключение."""
    answer = parse_json(body)
    code = int(answer.get("error_code", status))
    description = str(answer.get("description", "без описания"))
    if code == 429:
        retry_after = answer.get("parameters", {}).get("retry_after", 5)
        return RateLimited(int(retry_after))
    if code in (401, 409):
        # 401 — токен неверный. 409 — другой бот уже принимает сообщения с тем же токеном.
        return TelegramFatal(f"Telegram: {description}")
    return TelegramError(f"Telegram ответил с ошибкой {code}: {description}")


def parse_json(body: bytes) -> dict[str, Any]:
    """Читает JSON из ответа. Если это не JSON (например, страница ошибки) — пустой словарь."""
    try:
        answer = json.loads(body)
    except ValueError:
        return {}
    return answer if isinstance(answer, dict) else {}
