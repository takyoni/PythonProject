"""Проверки генераторов-выборок."""

from collections.abc import Iterator
from datetime import datetime

from todo_bot.models import Task
from todo_bot.queries import due_on, open_tasks, overdue

NOW = datetime(2026, 12, 5, 12, 0)
YESTERDAY = datetime(2026, 12, 4, 18, 0)
TODAY = datetime(2026, 12, 5, 18, 0)
TOMORROW = datetime(2026, 12, 6, 9, 0)


def make_tasks() -> list[Task]:
    """Пять задач на все случаи: без срока, просроченная, выполненная."""
    return [
        Task(id=1, title="Позвонить маме", list_name="дом", created_at=NOW, deadline=TODAY),
        Task(id=2, title="Оплатить счёт", list_name="дом", created_at=NOW, deadline=YESTERDAY),
        Task(id=3, title="Купить книгу", list_name="дом", created_at=NOW, deadline=TOMORROW),
        Task(id=4, title="Вынести мусор", list_name="дом", created_at=NOW),
        Task(id=5, title="Полить цветы", list_name="дом", created_at=NOW, deadline=TODAY, done_at=NOW),
    ]


def test_open_tasks_skips_done() -> None:
    assert [task.id for task in open_tasks(make_tasks())] == [1, 2, 3, 4]


def test_due_on_keeps_only_that_day() -> None:
    assert [task.id for task in due_on(make_tasks(), NOW.date())] == [1, 5]


def test_overdue_keeps_only_missed_open_tasks() -> None:
    assert [task.id for task in overdue(make_tasks(), NOW)] == [2]


def test_functions_chain_into_pipeline() -> None:
    # Сначала оставляем открытые, потом среди них берём задачи на сегодня.
    today_open = due_on(open_tasks(make_tasks()), NOW.date())

    assert [task.id for task in today_open] == [1]


def test_pipeline_is_lazy() -> None:
    # Генератор ничего не считает, пока его не начали читать.
    steps = []

    def counted() -> Iterator[Task]:
        steps.append("read")
        yield from make_tasks()

    pipeline = open_tasks(counted())
    assert steps == []

    list(pipeline)
    assert steps == ["read"]
