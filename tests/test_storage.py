"""Проверки сохранения задач в файл."""

from datetime import datetime
from pathlib import Path

import pytest

from todo_bot.errors import StorageError
from todo_bot.storage import AtomicWrite, load, save
from todo_bot.store import TaskStore

NOW = datetime(2026, 12, 5, 12, 0)


class Boom(Exception):
    """Ошибка для проверки: поднимается внутри блока with."""


def make_stores() -> dict[int, TaskStore]:
    """Один чат с одной задачей."""
    store = TaskStore()
    store.add(
        title="Купить молоко",
        list_name="дом",
        created_at=NOW,
        tags={"продукты"},
        deadline=NOW,
        remind_at=NOW,
    )
    return {7: store}


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "tasks.json"
    save(path, make_stores())

    loaded = load(path)[7]

    assert loaded.get(1).title == "Купить молоко"
    assert loaded.get(1).tags == frozenset({"продукты"})
    assert loaded.get(1).deadline == NOW
    # Номер следующей задачи тоже сохраняется.
    assert loaded.add(title="Ещё", list_name="дом", created_at=NOW).id == 2


def test_cyrillic_is_readable_in_file(tmp_path: Path) -> None:
    path = tmp_path / "tasks.json"
    save(path, make_stores())

    assert "Купить молоко" in path.read_text(encoding="utf-8")


def test_load_missing_file_gives_no_tasks(tmp_path: Path) -> None:
    assert load(tmp_path / "tasks.json") == {}


def test_load_broken_file_raises_storage_error(tmp_path: Path) -> None:
    path = tmp_path / "tasks.json"
    path.write_text("{не json", encoding="utf-8")

    with pytest.raises(StorageError):
        load(path)


def test_atomic_write_replaces_file_on_success(tmp_path: Path) -> None:
    path = tmp_path / "tasks.json"

    with AtomicWrite(path) as file:
        file.write("новое")

    assert path.read_text(encoding="utf-8") == "новое"
    assert not path.with_name("tasks.json.tmp").exists()


def test_atomic_write_keeps_old_file_when_error_inside_block(tmp_path: Path) -> None:
    path = tmp_path / "tasks.json"
    path.write_text("старое", encoding="utf-8")

    with pytest.raises(Boom):
        with AtomicWrite(path) as file:
            file.write("новое, но не всё")
            raise Boom

    assert path.read_text(encoding="utf-8") == "старое"
    assert not path.with_name("tasks.json.tmp").exists()
