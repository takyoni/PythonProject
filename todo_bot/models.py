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
        if not self.list_name.strip():
            raise InvalidTaskError("имя списка не может быть пустым")

    @property
    def is_done(self) -> bool:
        """Задача выполнена, если отмечено время выполнения."""
        return self.done_at is not None


def task_to_dict(task: Task) -> dict[str, Any]:
    """Превращает задачу в словарь, который умеет записывать json."""
    return {
        "id": task.id,
        "title": task.title,
        "list_name": task.list_name,
        "created_at": task.created_at.isoformat(),
        "tags": sorted(task.tags),
        "deadline": to_text(task.deadline),
        "remind_at": to_text(task.remind_at),
        "done_at": to_text(task.done_at),
    }


def task_from_dict(data: dict[str, Any]) -> Task:
    """Собирает задачу обратно из словаря, прочитанного из файла."""
    tags = set()
    for tag in data["tags"]:
        tags.add(str(tag))
    return Task(
        id=int(data["id"]),
        title=str(data["title"]),
        list_name=str(data["list_name"]),
        created_at=datetime.fromisoformat(data["created_at"]),
        tags=frozenset(tags),
        deadline=to_moment(data["deadline"]),
        remind_at=to_moment(data["remind_at"]),
        done_at=to_moment(data["done_at"]),
    )


def to_text(moment: datetime | None) -> str | None:
    """Момент времени -> строка для файла. None остаётся None."""
    if moment is None:
        return None
    return moment.isoformat()


def to_moment(text: str | None) -> datetime | None:
    """Строка из файла -> момент времени. None остаётся None."""
    if text is None:
        return None
    return datetime.fromisoformat(text)
