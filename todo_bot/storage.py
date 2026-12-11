"""Сохранение задач в JSON-файл."""

import json
from pathlib import Path
from typing import IO, Any

from todo_bot.errors import InvalidTaskError, StorageError
from todo_bot.store import TaskStore


class AtomicWrite:
    """Записывает файл целиком или не трогает его вовсе.

        with AtomicWrite(path) as file:
            json.dump(data, file)

    Пока идёт блок with, данные пишутся во временный файл. Если блок
    закончился без ошибки, временный файл одним действием системы заменяет
    основной. Если внутри блока была ошибка, временный файл удаляется,
    а основной остаётся каким был. Поэтому на диске не бывает «наполовину
    записанного» файла, даже если запись оборвалась.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._tmp_path = path.with_name(path.name + ".tmp")

    def __enter__(self) -> IO[str]:
        """Начало блока with: открываем временный файл и отдаём его."""
        self._file = self._tmp_path.open("w", encoding="utf-8")
        return self._file

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        """Конец блока with. В exc_type лежит тип ошибки или None, если ошибки не было."""
        self._file.close()
        if exc_type is None:
            # Ошибки не было: временный файл одним действием заменяет основной.
            self._tmp_path.replace(self._path)
        else:
            # Была ошибка: удаляем временный файл, основной остаётся прежним.
            # Ничего не возвращаем, поэтому сама ошибка идёт дальше, а не глушится.
            self._tmp_path.unlink(missing_ok=True)


def save(path: Path, stores: dict[int, TaskStore]) -> None:
    """Записывает задачи всех чатов в файл. Файл заменяется целиком."""
    # У ключей объекта в JSON бывают только строки, поэтому номер чата
    # превращаем в строку.
    data: dict[str, Any] = {}
    for chat_id, store in stores.items():
        data[str(chat_id)] = store.to_dict()
    try:
        with AtomicWrite(path) as file:
            json.dump(data, file, ensure_ascii=False)
    except OSError as error:
        raise StorageError(f"Не получилось записать файл {path.name}: {error}") from error


def load(path: Path) -> dict[int, TaskStore]:
    """Читает задачи всех чатов из файла. Если файла нет, задач тоже нет."""
    if not path.exists():
        return {}
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
        stores: dict[int, TaskStore] = {}
        for chat_id, raw_store in data.items():
            stores[int(chat_id)] = TaskStore.from_dict(raw_store)
        return stores
    except (OSError, ValueError, TypeError, KeyError, InvalidTaskError) as error:
        raise StorageError(f"Файл {path.name} повреждён: {error}") from error
