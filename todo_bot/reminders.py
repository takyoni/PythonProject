"""Напоминания о сроках."""

import heapq
from dataclasses import dataclass
from datetime import datetime, timedelta

from todo_bot.models import Task
from todo_bot.store import TaskStore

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


class ReminderQueue:
    """Расписание напоминаний для одного хранилища.

    В куче лежат пары (время напоминания, номер задачи). Куча всегда держит
    сверху самую раннюю пару, поэтому проверять «пора ли напоминать» дёшево:
    не нужно перебирать все задачи.
    """

    def __init__(self, store: TaskStore) -> None:
        self._store = store
        self._heap: list[tuple[datetime, int]] = []
        # После перезапуска расписание собирается заново из сохранённых задач.
        for task in store:
            self.schedule(task)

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
