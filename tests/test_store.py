"""Проверки хранилища TaskStore."""

from collections.abc import Iterable
from datetime import datetime

import pytest

from todo_bot.errors import NotFoundError
from todo_bot.models import Task
from todo_bot.store import TaskStore

NOW = datetime(2026, 12, 5, 12, 0)


def make_store() -> TaskStore:
    """Хранилище с тремя задачами, чтобы не создавать их в каждом тесте."""
    store = TaskStore()
    store.add(title="Купить молоко", list_name="дом", created_at=NOW, tags={"продукты"})
    store.add(title="Сдать отчёт", list_name="работа", created_at=NOW)
    store.add(title="Купить хлеб", list_name="дом", created_at=NOW, tags={"продукты", "магазин"})
    return store


def titles(tasks: Iterable[Task]) -> list[str]:
    return [task.title for task in tasks]


def test_add_numbers_tasks_in_order() -> None:
    store = make_store()

    assert [task.id for task in store] == [1, 2, 3]
    assert len(store) == 3


def test_get_returns_task_and_missing_task_raises() -> None:
    store = make_store()

    assert store.get(2).title == "Сдать отчёт"
    with pytest.raises(NotFoundError):
        store.get(99)


def test_mark_done_replaces_task_in_store() -> None:
    store = make_store()

    task = store.mark_done(1, NOW)

    assert task.is_done
    assert store.get(1).is_done


def test_delete_removes_task_from_dict_and_indexes() -> None:
    store = make_store()

    store.delete(1)

    with pytest.raises(NotFoundError):
        store.get(1)
    assert titles(store.select(list_name="дом")) == ["Купить хлеб"]
    assert titles(store.select(tag="продукты")) == ["Купить хлеб"]


def test_select_by_list_or_tag() -> None:
    store = make_store()

    assert titles(store.select(list_name="дом")) == ["Купить молоко", "Купить хлеб"]
    assert titles(store.select(list_name="работа")) == ["Сдать отчёт"]
    assert titles(store.select(tag="магазин")) == ["Купить хлеб"]


def test_select_by_list_and_tag_intersects_sets() -> None:
    store = make_store()

    assert titles(store.select(list_name="дом", tag="магазин")) == ["Купить хлеб"]
    assert titles(store.select(list_name="работа", tag="продукты")) == []


def test_select_keeps_creation_order() -> None:
    # У множества номеров свой порядок. Выборка должна идти по порядку создания.
    assert titles(make_store().select(tag="продукты")) == ["Купить молоко", "Купить хлеб"]


def test_select_without_conditions_returns_all_tasks() -> None:
    assert len(list(make_store().select())) == 3


def test_store_survives_save_and_load() -> None:
    store = TaskStore.from_dict(make_store().to_dict())

    assert [task.id for task in store] == [1, 2, 3]
    # Индексы после загрузки работают так же.
    assert titles(store.select(tag="продукты")) == ["Купить молоко", "Купить хлеб"]
    assert store.add(title="Ещё", list_name="дом", created_at=NOW).id == 4
