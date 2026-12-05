"""Проверки бота целиком: команда на входе, ответ на выходе."""

from datetime import datetime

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
