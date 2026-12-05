"""Модель задачи."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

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
    # Когда напомнить о сроке. None — напоминание не нужно или уже отправлено.
    remind_at: datetime | None = None
    done_at: datetime | None = None

    def __post_init__(self) -> None:
        """Вызывается сразу после создания объекта: проверяем данные."""
        if not self.title.strip():
            raise InvalidTaskError("текст задачи не может быть пустым")

    @property
    def is_done(self) -> bool:
        """Задача выполнена, если отмечено время выполнения."""
        return self.done_at is not None

    def to_dict(self) -> dict[str, Any]:
        """Превращает задачу в словарь, который умеет записывать json."""
        return {
            "id": self.id,
            "title": self.title,
            "list_name": self.list_name,
            "created_at": self.created_at.isoformat(),
            "tags": sorted(self.tags),
            "deadline": to_text(self.deadline),
            "remind_at": to_text(self.remind_at),
            "done_at": to_text(self.done_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Task":
        # Task в кавычках: класс ещё не до конца определён, когда читается эта строка.
        """Собирает задачу обратно из словаря, прочитанного из файла."""
        return cls(
            id=int(data["id"]),
            title=str(data["title"]),
            list_name=str(data["list_name"]),
            created_at=datetime.fromisoformat(data["created_at"]),
            tags=frozenset(str(tag) for tag in data["tags"]),
            deadline=to_moment(data["deadline"]),
            remind_at=to_moment(data["remind_at"]),
            done_at=to_moment(data["done_at"]),
        )


def to_text(moment: datetime | None) -> str | None:
    """Момент времени -> строка для файла. None остаётся None."""
    return None if moment is None else moment.isoformat()


def to_moment(text: str | None) -> datetime | None:
    """Строка из файла -> момент времени. None остаётся None."""
    return None if text is None else datetime.fromisoformat(text)
