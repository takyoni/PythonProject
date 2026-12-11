"""Проверки расписания напоминаний."""

from datetime import datetime, timedelta

from todo_bot.store import TaskStore, reminder_time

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
    queue = make_store().reminders

    assert queue.pop_due(NOW) == []
    assert [task.title for task in queue.pop_due(NOW + timedelta(hours=1))] == ["Позвонить"]
    # Одно напоминание достаётся из кучи один раз.
    assert queue.pop_due(NOW + timedelta(hours=1)) == []


def test_reminder_is_scheduled_when_task_is_added() -> None:
    # У двух задач из трёх есть напоминание.
    assert len(make_store().reminders) == 2


def test_done_task_is_not_reminded() -> None:
    store = make_store()

    store.mark_done(1, NOW)

    due = store.reminders.pop_due(NOW + timedelta(hours=5))
    assert [task.title for task in due] == ["Купить молоко"]


def test_deleted_task_is_not_reminded() -> None:
    store = make_store()

    store.delete(2)

    due = store.reminders.pop_due(NOW + timedelta(days=1))
    assert [task.title for task in due] == ["Позвонить"]


def test_dismissed_reminder_is_not_repeated() -> None:
    # Запись в куче осталась, но задача говорит, что напоминание уже не нужно.
    store = make_store()

    store.dismiss_reminder(1)

    due = store.reminders.pop_due(NOW + timedelta(days=1))
    assert [task.title for task in due] == ["Купить молоко"]
