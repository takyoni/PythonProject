"""Превращает задачи в текст для ответа пользователю."""

from collections.abc import Iterable
from datetime import datetime

from todo_bot.models import Task


def format_task(task: Task, now: datetime) -> str:
    """Одна строка: номер, текст, срок и теги. Просроченные задачи помечаются."""
    line = f"№{task.id} {task.title}"
    if task.deadline is not None:
        line += f" — до {task.deadline:%d.%m %H:%M}"
        if not task.is_done and task.deadline < now:
            line += " (просрочена)"
    for tag in sorted(task.tags):
        line += f" #{tag}"
    return line


def format_task_list(title: str, tasks: Iterable[Task], now: datetime) -> str:
    """Несколько строк под общим заголовком. Если задач нет — пишем об этом."""
    lines = [format_task(task, now) for task in tasks]
    if not lines:
        return f"{title}: задач нет."
    return "\n".join([f"{title}:", *lines])
