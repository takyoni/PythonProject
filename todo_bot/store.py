"""Хранилище задач одного пользователя."""

from collections.abc import Iterable, Iterator
from dataclasses import replace
from datetime import datetime
from typing import Any

from todo_bot.errors import NotFoundError
from todo_bot.models import Task


class TaskStore:
    """Задачи одного пользователя.

    Сама задача лежит только в словаре _tasks. Индексы хранят номера задач,
    а не сами задачи, поэтому их нельзя испортить «через ссылку».
    """

    def __init__(self) -> None:
        # Номер задачи -> задача. Поиск по номеру занимает O(1).
        # Словарь помнит порядок добавления, поэтому задачи идут в порядке создания.
        self._tasks: dict[int, Task] = {}
        # Тег -> номера задач с этим тегом. Номера без повторов и без порядка.
        self._by_tag: dict[str, set[int]] = {}
        # Имя списка -> номера задач этого списка.
        self._by_list: dict[str, set[int]] = {}
        # Номер, который получит следующая задача.
        self._next_id = 1

    def add(
        self,
        title: str,
        list_name: str,
        created_at: datetime,
        tags: Iterable[str] = (),
        deadline: datetime | None = None,
        remind_at: datetime | None = None,
    ) -> Task:
        """Создаёт задачу и добавляет её в словарь и в индексы."""
        task = Task(
            id=self._next_id,
            title=title,
            list_name=list_name,
            created_at=created_at,
            tags=frozenset(tags),
            deadline=deadline,
            remind_at=remind_at,
        )
        self._next_id += 1
        self._add_to_indexes(task)
        return task

    def get(self, task_id: int) -> Task:
        """Задача по номеру. Если её нет — NotFoundError."""
        task = self._tasks.get(task_id)
        if task is None:
            raise NotFoundError(f"Задачи №{task_id} нет")
        return task

    def find(self, task_id: int) -> Task | None:
        """Задача по номеру или None, если её нет."""
        return self._tasks.get(task_id)

    def mark_done(self, task_id: int, moment: datetime) -> Task:
        """Отмечает задачу выполненной и возвращает её новую версию."""
        task = replace(self.get(task_id), done_at=moment)
        self._tasks[task_id] = task
        return task

    def dismiss_reminder(self, task_id: int) -> Task:
        """Отменяет напоминание: оно уже отправлено."""
        task = replace(self.get(task_id), remind_at=None)
        self._tasks[task_id] = task
        return task

    def delete(self, task_id: int) -> Task:
        """Удаляет задачу из словаря и из индексов и возвращает её."""
        task = self.get(task_id)
        del self._tasks[task_id]
        self._by_list[task.list_name].discard(task.id)
        for tag in task.tags:
            self._by_tag[tag].discard(task.id)
        return task

    def select(self, list_name: str | None = None, tag: str | None = None) -> Iterator[Task]:
        """Задачи заданного списка и с заданным тегом, в порядке создания.

        Без условий отдаёт все задачи. Номера берутся из индексов, поэтому
        перебирать все задачи не нужно. Если заданы и список, и тег, два
        множества номеров пересекаются операцией &.
        """
        ids: set[int] | None = None  # None означает «любая задача»
        if list_name is not None:
            ids = self._by_list.get(list_name, set())
        if tag is not None:
            with_tag = self._by_tag.get(tag, set())
            ids = with_tag if ids is None else ids & with_tag
        if ids is None:
            for task in self._tasks.values():
                yield task
        else:
            # У множества свой порядок, а нам нужен порядок создания,
            # поэтому номера сортируем.
            for task_id in sorted(ids):
                yield self._tasks[task_id]

    def to_dict(self) -> dict[str, Any]:
        """Превращает хранилище в словарь для записи в файл."""
        return {
            "next_id": self._next_id,
            "tasks": [task.to_dict() for task in self._tasks.values()],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskStore":
        # TaskStore в кавычках: класс ещё не до конца определён, когда читается эта строка.
        """Собирает хранилище обратно из словаря, прочитанного из файла."""
        store = cls()
        for raw_task in data["tasks"]:
            store._add_to_indexes(Task.from_dict(raw_task))
        store._next_id = int(data["next_id"])
        return store

    def _add_to_indexes(self, task: Task) -> None:
        """Кладёт задачу в словарь и регистрирует её номера в индексах."""
        self._tasks[task.id] = task
        self._by_list.setdefault(task.list_name, set()).add(task.id)
        for tag in task.tags:
            self._by_tag.setdefault(tag, set()).add(task.id)

    def __iter__(self) -> Iterator[Task]:
        return iter(self._tasks.values())

    def __len__(self) -> int:
        return len(self._tasks)
