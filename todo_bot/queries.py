"""Выборки задач.

Каждая функция здесь — генератор: она отдаёт задачи по одной и не строит
промежуточных списков. Функции соединяются в цепочку, как конвейер:
задача проходит по цепочке и доходит до конца, только если подходит под все
условия.
"""

from collections.abc import Iterable, Iterator
from datetime import date, datetime

from todo_bot.models import Task


def open_tasks(tasks: Iterable[Task]) -> Iterator[Task]:
    """Невыполненные задачи."""
    for task in tasks:
        if not task.is_done:
            yield task


def due_on(tasks: Iterable[Task], day: date) -> Iterator[Task]:
    """Задачи со сроком в заданный день."""
    for task in tasks:
        if task.deadline is not None and task.deadline.date() == day:
            yield task


def overdue(tasks: Iterable[Task], now: datetime) -> Iterator[Task]:
    """Невыполненные задачи, у которых срок уже прошёл."""
    for task in tasks:
        if task.deadline is not None and task.deadline < now and not task.is_done:
            yield task
