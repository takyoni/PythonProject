"""Проверки расписания напоминаний."""

from datetime import datetime, timedelta

from todo_bot.reminders import ReminderQueue, reminder_time
from todo_bot.store import TaskStore

NOW = datetime(2026, 12, 5, 12, 0)
DEADLINE = NOW + timedelta(hours=3)


def test_reminder_time_is_an_hour_before_deadline() -> None:
    assert reminder_time(DEADLINE, NOW) == NOW + timedelta(hours=2)


def test_reminder_time_is_now_when_deadline_is_close() -> None:
    # До срока меньше часа — напоминание приходит сразу.
    assert reminder_time(NOW + timedelta(minutes=20), NOW) == NOW


def make_store() -> TaskStore:
    """Три задачи: у двух есть напоминание, у одной срока нет."""
    store = TaskStore()
    store.add(
        title="Позвонить",
        list_name="дом",
        created_at=NOW,
        deadline=DEADLINE,
        remind_at=NOW + timedelta(hours=1),
    )
    store.add(
        title="Купить молоко",
        list_name="дом",
        created_at=NOW,
        deadline=NOW + timedelta(hours=5),
        remind_at=NOW + timedelta(hours=4),
    )
    store.add(title="Без срока", list_name="дом", created_at=NOW)
    return store


def test_pop_due_returns_tasks_whose_time_has_come() -> None:
    queue = ReminderQueue(make_store())

    assert queue.pop_due(NOW) == []
    assert [task.title for task in queue.pop_due(NOW + timedelta(hours=1))] == ["Позвонить"]
    # Одно напоминание достаётся из кучи один раз.
    assert queue.pop_due(NOW + timedelta(hours=1)) == []


def test_queue_is_built_from_store() -> None:
    # После перезапуска расписание собирается заново из сохранённых задач.
    assert len(ReminderQueue(make_store())) == 2


def test_done_task_is_not_reminded() -> None:
    store = make_store()
    queue = ReminderQueue(store)

    store.mark_done(1, NOW)

    assert [task.title for task in queue.pop_due(NOW + timedelta(hours=5))] == ["Купить молоко"]


def test_deleted_task_is_not_reminded() -> None:
    store = make_store()
    queue = ReminderQueue(store)

    store.delete(2)

    assert [task.title for task in queue.pop_due(NOW + timedelta(days=1))] == ["Позвонить"]


def test_dismissed_reminder_is_not_repeated() -> None:
    # Запись в куче осталась, но задача говорит, что напоминание уже не нужно.
    store = make_store()
    queue = ReminderQueue(store)

    store.dismiss_reminder(1)

    assert [task.title for task in queue.pop_due(NOW + timedelta(days=1))] == ["Купить молоко"]
