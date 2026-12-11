"""Превращает задачи в текст для ответа пользователю."""

from collections.abc import Iterable
from datetime import datetime

from todo_bot.models import Task


def format_task(task: Task, now: datetime) -> str:
    """Одна строка: номер, текст, срок и теги. Просроченные задачи помечаются."""
    line = f"№{task.id} {task.title}"
    if task.deadline is not None:
        line += " — до " + task.deadline.strftime("%d.%m %H:%M")
        if not task.is_done and task.deadline < now:
            line += " (просрочена)"
    for tag in sorted(task.tags):
        line += f" #{tag}"
    return line


def format_task_list(title: str, tasks: Iterable[Task], now: datetime) -> str:
    """Несколько строк под общим заголовком. Если задач нет — пишем об этом."""
    lines = []
    for task in tasks:
        lines.append(format_task(task, now))
    if not lines:
        return f"{title}: задач нет."
    return "\n".join([title + ":"] + lines)
