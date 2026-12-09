"""Логика бота: принимает сообщение с командой и возвращает ответ."""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from todo_bot import storage
from todo_bot.errors import ParseError, StorageError, TodoError
from todo_bot.formatting import format_task, format_task_list
from todo_bot.parsing import parse_add
from todo_bot.queries import due_on, open_tasks, overdue
from todo_bot.reminders import Reminder, ReminderQueue, reminder_time
from todo_bot.store import TaskStore

HELP = "\n".join([
    "/add список текст задачи [#теги] [срок] — добавить задачу.",
    "    Срок пишется в конце: завтра, завтра 18:00, 25.12 18:00 или через 2ч.",
    "/list [список] [#тег] — открытые задачи, все или по списку и тегу.",
    "/today — задачи со сроком на сегодня.",
    "/overdue — просроченные задачи.",
    "/done номер — отметить задачу выполненной.",
    "/del номер — удалить задач.",
])


class TodoService:
    """Хранит задачи всех чатов, отвечает на команды и выдаёт напоминания."""

    def __init__(self, storage_path: Path | None = None) -> None:
        """
        storage_path — файл, в котором хранятся задачи. Если он None,
        задачи живут только в памяти: так удобно в тестах.
        """
        self._storage_path = storage_path
        # Номер чата -> задачи этого чата. У каждого чата свои задачи.
        self._stores: dict[int, TaskStore] = (
            {} if storage_path is None else storage.load(storage_path)
        )
        # Номер чата -> расписание напоминаний этого чата.
        self._queues: dict[int, ReminderQueue] = {
            chat_id: ReminderQueue(store) for chat_id, store in self._stores.items()
        }
        # Напоминания, которые пора отправить. Они ждут здесь, пока не отправятся.
        self._outbox: list[Reminder] = []

    def handle(self, chat_id: int, text: str, now: datetime) -> str:
        """Обрабатывает одно сообщение и возвращает текст ответа."""
        command, _, args = text.partition(" ")
        handler = COMMANDS.get(command)
        if handler is None:
            return f"Не знаю команду {command}.\n{HELP}"
        try:
            reply = handler(self, chat_id, args.strip(), now)
        except TodoError as error:
            # Пользователь ошибся в команде. Отвечаем текстом ошибки, не падаем.
            return str(error)
        return reply + self.save()

    def due_reminders(self, now: datetime) -> list[Reminder]:
        """Напоминания, которые пора отправить.

        Напоминание остаётся в списке, пока бот не сообщит через mark_sent(),
        что оно отправлено. Поэтому сбой сети в момент отправки ничего не теряет.
        """
        for chat_id, queue in self._queues.items():
            for task in queue.pop_due(now):
                text = f"Напоминание: {format_task(task, now)}"
                self._outbox.append(Reminder(chat_id, task.id, text))
        return list(self._outbox)

    def mark_sent(self, reminder: Reminder) -> None:
        """Помечает напоминание отправленным, чтобы оно не повторилось после перезапуска."""
        self._outbox.remove(reminder)
        self._stores[reminder.chat_id].dismiss_reminder(reminder.task_id)

    def save(self) -> str:
        """Записывает задачи в файл. Если не получилось, возвращает предупреждение."""
        if self._storage_path is None:
            return ""
        try:
            storage.save(self._storage_path, self._stores)
        except StorageError as error:
            # Задачи остались в памяти, бот продолжает работать.
            return f"\nВнимание: {error}"
        return ""

    def cmd_add(self, chat_id: int, args: str, now: datetime) -> str:
        draft = parse_add(args, now)
        remind_at = None
        if draft.deadline is not None:
            remind_at = reminder_time(draft.deadline, now)
        # Расписание берём до добавления задачи: для нового чата оно строится
        # по задачам, которые уже есть, а новая задача попадёт в него строкой ниже.
        queue = self._queue(chat_id)
        task = self._store(chat_id).add(
            title=draft.title,
            list_name=draft.list_name,
            created_at=now,
            tags=draft.tags,
            deadline=draft.deadline,
            remind_at=remind_at,
        )
        queue.schedule(task)
        return f"Добавил: {format_task(task, now)}"

    def cmd_list(self, chat_id: int, args: str, now: datetime) -> str:
        # После /list может стоять имя списка, тег через #, оба или ничего.
        list_name: str | None = None
        tag: str | None = None
        for word in args.split():
            if word.startswith("#"):
                tag = word[1:].lower()
            else:
                list_name = word.lower()
        if args:
            title = f"Открытые задачи ({args.lower()})"
        else:
            title = "Открытые задачи"
        tasks = self._store(chat_id).select(list_name=list_name, tag=tag)
        return format_task_list(title, open_tasks(tasks), now)

    def cmd_today(self, chat_id: int, args: str, now: datetime) -> str:
        tasks = due_on(open_tasks(self._store(chat_id)), now.date())
        return format_task_list("На сегодня", tasks, now)

    def cmd_overdue(self, chat_id: int, args: str, now: datetime) -> str:
        tasks = overdue(open_tasks(self._store(chat_id)), now)
        return format_task_list("Просроченные", tasks, now)

    def cmd_done(self, chat_id: int, args: str, now: datetime) -> str:
        task_id = parse_number(args, "/done")
        task = self._store(chat_id).get(task_id)
        if task.is_done:
            return f"Задача уже выполнена: {format_task(task, now)}"
        task = self._store(chat_id).mark_done(task_id, now)
        return f"Выполнена: {format_task(task, now)}"

    def cmd_del(self, chat_id: int, args: str, now: datetime) -> str:
        task_id = parse_number(args, "/del")
        task = self._store(chat_id).delete(task_id)
        return f"Удалена: {format_task(task, now)}"

    def cmd_help(self, chat_id: int, args: str, now: datetime) -> str:
        # Номер чата нужен, чтобы разрешить боту отвечать (TODO_ALLOWED_CHATS).
        return f"{HELP}\n\nНомер этого чата: {chat_id}"

    def _store(self, chat_id: int) -> TaskStore:
        """Задачи чата. Если чат пишет впервые, для него создаётся пустое хранилище."""
        if chat_id not in self._stores:
            self._stores[chat_id] = TaskStore()
        return self._stores[chat_id]

    def _queue(self, chat_id: int) -> ReminderQueue:
        """Расписание напоминаний чата."""
        if chat_id not in self._queues:
            self._queues[chat_id] = ReminderQueue(self._store(chat_id))
        return self._queues[chat_id]


def parse_number(args: str, command: str) -> int:
    """Номер задачи из текста после команды: '/done 12' -> 12."""
    if not args.isdigit():
        raise ParseError(f"После {command} укажите номер задачи. Например: {command} 12")
    return int(args)


# Команда -> метод, который её обрабатывает. По словарю команда находится
# сразу, без цепочки if/elif. Новая команда = новый метод и одна строка здесь.
COMMANDS: dict[str, Callable[[TodoService, int, str, datetime], str]] = {
    "/add": TodoService.cmd_add,
    "/list": TodoService.cmd_list,
    "/today": TodoService.cmd_today,
    "/overdue": TodoService.cmd_overdue,
    "/done": TodoService.cmd_done,
    "/del": TodoService.cmd_del,
    "/start": TodoService.cmd_help,
    "/help": TodoService.cmd_help,
}
