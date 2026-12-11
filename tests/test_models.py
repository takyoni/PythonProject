"""Проверки модели Task."""

from dataclasses import replace
from datetime import datetime

import pytest

from todo_bot.errors import InvalidTaskError, TodoError
from todo_bot.models import Task, task_from_dict, task_to_dict

NOW = datetime(2026, 12, 1, 12, 0)


def make_task(title: str = "Купить молоко") -> Task:
    """Создаёт задачу с обычными данными, чтобы не повторять их в каждом тесте."""
    return Task(id=1, title=title, list_name="дом", created_at=NOW)


def test_new_task_is_not_done() -> None:
    assert not make_task().is_done


def test_replace_creates_changed_copy_and_keeps_original() -> None:
    task = make_task()

    done = replace(task, done_at=NOW)

    assert done.is_done
    assert not task.is_done
    assert done.title == task.title


def test_tasks_do_not_share_tags() -> None:
    first = make_task()

    second = replace(first, tags=frozenset({"продукты"}))

    assert first.tags == frozenset()
    assert second.tags == frozenset({"продукты"})


def test_task_can_be_set_element() -> None:
    task = make_task()

    assert len({task, task}) == 1


def test_empty_title_is_rejected() -> None:
    with pytest.raises(InvalidTaskError):
        make_task(title="   ")


def test_empty_list_name_is_rejected() -> None:
    with pytest.raises(InvalidTaskError):
        replace(make_task(), list_name="   ")


def test_invalid_task_error_is_todo_error() -> None:
    assert issubclass(InvalidTaskError, TodoError)


def test_task_survives_save_and_load() -> None:
    task = replace(
        make_task(),
        tags=frozenset({"продукты"}),
        deadline=NOW,
        remind_at=NOW,
        done_at=NOW,
    )

    assert task_from_dict(task_to_dict(task)) == task
