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
