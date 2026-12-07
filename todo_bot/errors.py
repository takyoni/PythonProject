"""Свои исключения сервиса.

Все ошибки сервиса наследуются от TodoError. Поэтому их можно ловить одним
`except TodoError` и не перехватывать случайно программные баги вроде KeyError
или TypeError, которые должны всплывать как есть.
"""


class TodoError(Exception):
    """Общий предок всех ошибок сервиса."""


class InvalidTaskError(TodoError):
    """Задачу нельзя создать с такими данными: например, пустой текст."""


class ParseError(TodoError):
    """Команду пользователя не удалось понять."""


class NotFoundError(TodoError):
    """Задачи с таким номером нет."""


class StorageError(TodoError):
    """Не получилось прочитать или записать файл с задачами."""


class ConfigError(TodoError):
    """Настройки заданы неверно, бот не может запуститься."""


class TelegramError(TodoError):
    """Telegram недоступен или ответил ошибкой."""


class RateLimited(TelegramError):
    """Слишком много запросов: Telegram просит подождать."""

    def __init__(self, seconds: int) -> None:
        super().__init__(f"Слишком много запросов, Telegram просит подождать {seconds} с")
        self.seconds = seconds


class TelegramFatal(TelegramError):
    """Ошибка, с которой бот сам не справится: токен неверный или с тем же
    токеном уже работает второй бот. Остаётся остановиться и объяснить причину."""
