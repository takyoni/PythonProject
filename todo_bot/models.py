"""Модель задачи."""

from dataclasses import dataclass
from datetime import datetime

from todo_bot.errors import InvalidTaskError


@dataclass(frozen=True)
class Task:
    """Одна задача.

    Задача неизменяемая. Чтобы изменить поле, создают копию через
    dataclasses.replace(task, ...) и кладут её в хранилище вместо старой.
    Поэтому одну и ту же задачу можно держать в нескольких структурах:
    испортить её «через ссылку» не получится.
    """

    id: int
    title: str
    list_name: str
    created_at: datetime
    tags: frozenset[str] = frozenset()
    deadline: datetime | None = None
    done_at: datetime | None = None

    def __post_init__(self) -> None:
        """Вызывается сразу после создания объекта: проверяем данные."""
        if not self.title.strip():
            raise InvalidTaskError("текст задачи не может быть пустым")

    @property
    def is_done(self) -> bool:
        """Задача выполнена, если отмечено время выполнения."""
        return self.done_at is not None
