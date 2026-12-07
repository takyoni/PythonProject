"""Проверки запросов к Telegram. Сети нет: urlopen подменяется заготовками."""

import io
import json
import urllib.error
import urllib.request
from http.client import HTTPMessage
from typing import Any

import pytest

from todo_bot import telegram
from todo_bot.errors import RateLimited, TelegramError, TelegramFatal

TOKEN = "1:abc"


class FakeResponse(io.BytesIO):
    """Тело ответа, которое умеет работать внутри with."""

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        pass


def body(request: urllib.request.Request) -> Any:
    """JSON-тело запроса в виде объекта Python."""
    data = request.data
    assert isinstance(data, bytes)
    return json.loads(data)


def http_error(code: int, body: bytes) -> urllib.error.HTTPError:
    """Ошибка, которую бросает urlopen, если сервер ответил кодом 4xx или 5xx."""
    return urllib.error.HTTPError(
        "https://api.telegram.org", code, "error", HTTPMessage(), io.BytesIO(body)
    )


def install(monkeypatch: pytest.MonkeyPatch, replies: list[object]) -> list[urllib.request.Request]:
    """Подменяет urlopen. Возвращает список запросов, которые отправил бот."""
    sent: list[urllib.request.Request] = []

    def fake_urlopen(request: urllib.request.Request, timeout: float) -> FakeResponse:
        sent.append(request)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        assert isinstance(reply, bytes)
        return FakeResponse(reply)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return sent


def test_get_updates_sends_json_and_returns_result(monkeypatch: pytest.MonkeyPatch) -> None:
    sent = install(monkeypatch, [b'{"ok": true, "result": [{"update_id": 5}]}'])

    assert telegram.get_updates(TOKEN, 6) == [{"update_id": 5}]
    assert sent[0].full_url == f"https://api.telegram.org/bot{TOKEN}/getUpdates"
    assert body(sent[0]) == {"offset": 6, "timeout": 30}
    assert sent[0].get_header("Content-type") == "application/json"


def test_send_message(monkeypatch: pytest.MonkeyPatch) -> None:
    sent = install(monkeypatch, [b'{"ok": true, "result": {"message_id": 9}}'])

    telegram.send_message(TOKEN, 42, "привет")

    assert sent[0].full_url == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert body(sent[0]) == {"chat_id": 42, "text": "привет"}


def test_network_error_is_telegram_error(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, [urllib.error.URLError("нет сети")])

    with pytest.raises(TelegramError) as caught:
        telegram.get_updates(TOKEN, 0)

    assert not isinstance(caught.value, RateLimited)
    assert not isinstance(caught.value, TelegramFatal)


def test_timeout_is_telegram_error(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, [TimeoutError("timed out")])

    with pytest.raises(TelegramError):
        telegram.send_message(TOKEN, 1, "текст")


def test_rate_limit_asks_to_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    body = (
        b'{"ok": false, "error_code": 429, "description": "Too Many Requests",'
        b' "parameters": {"retry_after": 12}}'
    )
    install(monkeypatch, [http_error(429, body)])

    with pytest.raises(RateLimited) as caught:
        telegram.send_message(TOKEN, 1, "текст")

    assert caught.value.seconds == 12


def test_rate_limit_without_number_waits_five_seconds(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, [http_error(429, b'{"ok": false, "error_code": 429}')])

    with pytest.raises(RateLimited) as caught:
        telegram.send_message(TOKEN, 1, "текст")

    assert caught.value.seconds == 5


@pytest.mark.parametrize("code", [401, 409])
def test_bad_token_and_second_bot_are_fatal(monkeypatch: pytest.MonkeyPatch, code: int) -> None:
    # 401 — неверный токен, 409 — второй бот с тем же токеном.
    install(monkeypatch, [http_error(code, b'{"ok": false, "description": "nope"}')])

    with pytest.raises(TelegramFatal):
        telegram.get_updates(TOKEN, 0)


def test_server_error_can_be_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, [http_error(500, b'{"ok": false, "description": "Server error"}')])

    with pytest.raises(TelegramError) as caught:
        telegram.get_updates(TOKEN, 0)

    assert not isinstance(caught.value, TelegramFatal)


def test_non_json_error_body_still_becomes_telegram_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Например, прокси вместо Telegram вернул HTML-страницу.
    install(monkeypatch, [http_error(502, b"<html>Bad Gateway</html>")])

    with pytest.raises(TelegramError, match="502"):
        telegram.get_updates(TOKEN, 0)
