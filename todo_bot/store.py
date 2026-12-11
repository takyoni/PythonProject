"""Задачи одного чата: словарь по номеру, индексы и расписание напоминаний."""

from __future__ import annotations

import heapq
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

from todo_bot.errors import NotFoundError
from todo_bot.models import Task, task_from_dict, task_to_dict

# За сколько до срока напоминать.
REMIND_BEFORE = timedelta(hours=1)


@dataclass(frozen=True)
class Reminder:
    """Напоминание, которое пора отправить."""

    chat_id: int
    task_id: int
    text: str


def reminder_time(deadline: datetime, now: datetime) -> datetime:
    """Когда напомнить о сроке: за час до него, а если до срока меньше часа — сразу."""
    return max(deadline - REMIND_BEFORE, now)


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
        # Расписание напоминаний для задач этого хранилища.
        self.reminders = ReminderQueue(self)

    def add(
        self,
        title: str,
        list_name: str,
        created_at: datetime,
        tags: Iterable[str] = (),
        deadline: datetime | None = None,
        remind_at: datetime | None = None,
    ) -> Task:
        """Создаёт задачу и добавляет её в словарь, индексы и расписание."""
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
        self._remember(task)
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
        # discard убирает номер, если он есть, и ничего не делает, если его нет.
        self._by_list[task.list_name].discard(task.id)
        for tag in task.tags:
            self._by_tag[tag].discard(task.id)
        return task

    def select(self, list_name: str | None = None, tag: str | None = None) -> Iterator[Task]:
        """Задачи заданного списка и с заданным тегом, в порядке создания.

        Это генератор: он отдаёт задачи по одной. Номера берутся из индексов,
        поэтому перебирать все задачи не нужно.
        """
        if list_name is not None and tag is not None:
            # Нужны задачи, которые и в списке, и с тегом. Для этого пересекаем
            # два множества номеров операцией &.
            ids = self._by_list.get(list_name, set()) & self._by_tag.get(tag, set())
        elif list_name is not None:
            ids = self._by_list.get(list_name, set())
        elif tag is not None:
            ids = self._by_tag.get(tag, set())
        else:
            # Условий нет: отдаём все задачи. Словарь хранит их по порядку создания.
            for task in self._tasks.values():
                yield task
            return

        # У множества свой порядок, а нам нужен порядок создания,
        # поэтому номера сортируем.
        for task_id in sorted(ids):
            yield self._tasks[task_id]

    def to_dict(self) -> dict[str, Any]:
        """Превращает хранилище в словарь для записи в файл."""
        tasks = []
        for task in self._tasks.values():
            tasks.append(task_to_dict(task))
        return {"next_id": self._next_id, "tasks": tasks}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TaskStore:
        """Собирает хранилище обратно из словаря, прочитанного из файла."""
        store = cls()
        for raw_task in data["tasks"]:
            store._remember(task_from_dict(raw_task))
        store._next_id = int(data["next_id"])
        return store

    def _remember(self, task: Task) -> None:
        """Кладёт задачу в словарь, её номер — в индексы, напоминание — в расписание."""
        self._tasks[task.id] = task

        if task.list_name not in self._by_list:
            self._by_list[task.list_name] = set()
        self._by_list[task.list_name].add(task.id)

        for tag in task.tags:
            if tag not in self._by_tag:
                self._by_tag[tag] = set()
            self._by_tag[tag].add(task.id)

        self.reminders.schedule(task)

    def __iter__(self) -> Iterator[Task]:
        return iter(self._tasks.values())

    def __len__(self) -> int:
        return len(self._tasks)


class ReminderQueue:
    """Расписание напоминаний для одного хранилища.

    В куче лежат пары (время напоминания, номер задачи). Куча всегда держит
    сверху самую раннюю пару, поэтому проверять «пора ли напоминать» дёшево:
    не нужно перебирать все задачи.
    """

    def __init__(self, store: TaskStore) -> None:
        self._store = store
        self._heap: list[tuple[datetime, int]] = []

    def schedule(self, task: Task) -> None:
        """Ставит задачу в расписание, если у неё есть время напоминания."""
        if task.remind_at is not None and not task.is_done:
            heapq.heappush(self._heap, (task.remind_at, task.id))

    def pop_due(self, now: datetime) -> list[Task]:
        """Достаёт из кучи задачи, время напоминания для которых уже наступило."""
        due: list[Task] = []
        while self._heap and self._heap[0][0] <= now:
            remind_at, task_id = heapq.heappop(self._heap)
            task = self._store.find(task_id)
            # Запись в куче могла устареть: задачу удалили, выполнили, или время
            # напоминания поменялось. Источник правды — задача, поэтому сверяем с ней.
            if task is None or task.is_done or task.remind_at != remind_at:
                continue
            due.append(task)
        return due

    def __len__(self) -> int:
        return len(self._heap)
