"""Проверки бота целиком: команда на входе, ответ на выходе."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from todo_bot.errors import StorageError
from todo_bot.service import TodoService

NOW = datetime(2026, 12, 5, 12, 0)


def test_add_then_list() -> None:
    service = TodoService()
    service.handle(1, "/add дом Купить молоко завтра 18:00 #продукты", NOW)
    service.handle(1, "/add работа Сдать отчёт через 3ч", NOW)

    assert service.handle(1, "/list дом", NOW) == (
        "Открытые задачи (дом):\n№1 Купить молоко — до 06.12 18:00 #продукты"
    )
    assert service.handle(1, "/list #продукты", NOW) == (
        "Открытые задачи (#продукты):\n№1 Купить молоко — до 06.12 18:00 #продукты"
    )
    # Список и тег вместе: остаются задачи, которые подходят под оба условия.
    assert service.handle(1, "/list работа #продукты", NOW) == (
        "Открытые задачи (работа #продукты): задач нет."
    )
    assert service.handle(1, "/list", NOW) == (
        "Открытые задачи:\n"
        "№1 Купить молоко — до 06.12 18:00 #продукты\n"
        "№2 Сдать отчёт — до 05.12 15:00"
    )


def test_today() -> None:
    service = TodoService()
    service.handle(1, "/add дом Позвонить маме сегодня 18:00", NOW)
    service.handle(1, "/add дом Сдать отчёт завтра 10:00", NOW)

    assert service.handle(1, "/today", NOW) == "На сегодня:\n№1 Позвонить маме — до 05.12 18:00"


def test_overdue_lists_missed_open_tasks() -> None:
    service = TodoService()
    service.handle(1, "/add дом Оплатить счёт сегодня 9:00", NOW)
    service.handle(1, "/add дом Позвонить маме завтра 10:00", NOW)
    service.handle(1, "/add работа Сдать отчёт сегодня 8:00", NOW)
    service.handle(1, "/done 3", NOW)

    reply = service.handle(1, "/overdue", NOW)

    # Выполненная задача не просрочена, а будущая ещё не.
    assert reply == "Просроченные:\n№1 Оплатить счёт — до 05.12 09:00 (просрочена)"


def test_overdue_task_is_marked() -> None:
    service = TodoService()

    reply = service.handle(1, "/add дом Оплатить счёт сегодня 9:00", NOW)

    assert reply == "Добавил: №1 Оплатить счёт — до 05.12 09:00 (просрочена)"


def test_done_and_del() -> None:
    service = TodoService()
    service.handle(1, "/add дом Купить молоко", NOW)

    assert service.handle(1, "/done 1", NOW) == "Выполнена: №1 Купить молоко"
    assert service.handle(1, "/done 1", NOW) == "Задача уже выполнена: №1 Купить молоко"
    assert service.handle(1, "/list", NOW) == "Открытые задачи: задач нет."
    assert service.handle(1, "/del 1", NOW) == "Удалена: №1 Купить молоко"


def test_chats_do_not_share_tasks() -> None:
    service = TodoService()
    service.handle(1, "/add дом Задача первого чата", NOW)
    service.handle(2, "/add дом Задача второго чата", NOW)

    reply = service.handle(2, "/list", NOW)

    assert "№1 Задача второго чата" in reply
    assert "первого" not in reply


def test_unknown_command_shows_help() -> None:
    reply = TodoService().handle(1, "/foo", NOW)

    assert reply.startswith("Не знаю команду /foo.")
    assert "/add" in reply


def test_user_mistakes_get_an_answer_instead_of_crash() -> None:
    service = TodoService()

    # Ошибки ParseError: команду не удалось понять.
    assert "Напишите" in service.handle(1, "/add", NOW)
    assert "номер задачи" in service.handle(1, "/done", NOW)
    # Ошибка NotFoundError: задачи с таким номером нет.
    assert "Задачи №5 нет" in service.handle(1, "/done 5", NOW)
    assert "Задачи №5 нет" in service.handle(1, "/del 5", NOW)


def test_reminder_comes_an_hour_before_deadline() -> None:
    service = TodoService()
    service.handle(1, "/add дом Позвонить маме завтра 18:00", NOW)

    # За час до срока ещё рано, в час напоминания — пора.
    assert service.due_reminders(datetime(2026, 12, 6, 16, 59)) == []
    reminders = service.due_reminders(datetime(2026, 12, 6, 17, 0))
    assert [(reminder.chat_id, reminder.text) for reminder in reminders] == [
        (1, "Напоминание: №1 Позвонить маме — до 06.12 18:00"),
    ]
    # Пока отправка не подтверждена, напоминание ждёт в списке и не дублируется.
    assert service.due_reminders(datetime(2026, 12, 6, 17, 5)) == reminders
    service.mark_sent(reminders[0])
    assert service.due_reminders(datetime(2026, 12, 6, 17, 5)) == []


def test_reminder_is_not_repeated_after_restart(tmp_path: Path) -> None:
    path = tmp_path / "tasks.json"
    service = TodoService(path)
    service.handle(1, "/add дом Позвонить маме через 2ч", NOW)
    service.handle(2, "/add работа Проверить почту через 3ч", NOW)

    # Перезапуск: напоминание из первого чата отправлено и осталось в файле отменённым.
    first = TodoService(path)
    reminders = first.due_reminders(NOW + timedelta(hours=1, minutes=1))
    assert [reminder.chat_id for reminder in reminders] == [1]
    first.mark_sent(reminders[0])
    first.save()

    # Снова перезапуск: пришло напоминание из второго чата, первое не повторилось.
    second = TodoService(path)
    reminders = second.due_reminders(NOW + timedelta(hours=2, minutes=1))
    assert [reminder.chat_id for reminder in reminders] == [2]
    second.mark_sent(reminders[0])
    second.save()
    assert TodoService(path).due_reminders(NOW + timedelta(days=1)) == []


def test_unsent_reminder_survives_restart(tmp_path: Path) -> None:
    # Бот собрал напоминание, но не успел отправить (сбой сети) и был перезапущен.
    path = tmp_path / "tasks.json"
    service = TodoService(path)
    service.handle(1, "/add дом Позвонить маме через 2ч", NOW)
    moment = NOW + timedelta(hours=1, minutes=5)
    service.due_reminders(moment)
    service.save()

    restarted = TodoService(path)
    reminders = restarted.due_reminders(moment)

    assert [reminder.text for reminder in reminders] == [
        "Напоминание: №1 Позвонить маме — до 05.12 14:00",
    ]


def test_tasks_survive_restart(tmp_path: Path) -> None:
    path = tmp_path / "tasks.json"
    service = TodoService(path)
    service.handle(1, "/add дом Купить молоко завтра 18:00 #продукты", NOW)
    service.handle(1, "/done 1", NOW)

    restarted = TodoService(path)

    assert restarted.handle(1, "/list", NOW) == "Открытые задачи: задач нет."
    reply = restarted.handle(1, "/del 1", NOW)
    assert reply == "Удалена: №1 Купить молоко — до 06.12 18:00 #продукты"
    assert TodoService(path).handle(1, "/list", NOW) == "Открытые задачи: задач нет."


def test_broken_storage_file_is_reported_at_start(tmp_path: Path) -> None:
    path = tmp_path / "tasks.json"
    path.write_text("{не json", encoding="utf-8")

    # Бот не стартует и не перезаписывает битый файл: данные пользователя не теряются.
    with pytest.raises(StorageError):
        TodoService(path)
    assert path.read_text(encoding="utf-8") == "{не json"


def test_save_failure_is_reported_and_bot_keeps_working(tmp_path: Path) -> None:
    # Папки нет, поэтому записать файл не получится.
    service = TodoService(tmp_path / "нет-папки" / "tasks.json")
    service.handle(1, "/add дом Купить молоко", NOW)

    reply = service.handle(1, "/add дом Купить хлеб", NOW)

    assert reply.startswith("Добавил: №2 Купить хлеб")
    assert "Не получилось записать" in reply
    # Задачи остались в памяти.
    assert "№1 Купить молоко" in service.handle(1, "/list", NOW)
