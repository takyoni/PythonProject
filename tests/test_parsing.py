"""Проверки разбора команды /add."""

from datetime import datetime, timedelta

import pytest

from todo_bot.errors import ParseError
from todo_bot.parsing import parse_add

NOW = datetime(2026, 12, 5, 12, 0)  # суббота


def test_simple_task() -> None:
    draft = parse_add("дом Купить молоко", NOW)

    assert draft.list_name == "дом"
    assert draft.title == "Купить молоко"
    assert draft.tags == frozenset()
    assert draft.deadline is None


def test_list_and_tags_are_lowercased() -> None:
    # «Дом» и «дом» — один список. Текст задачи при этом не меняется.
    draft = parse_add("Дом Купить МОЛОКО #Продукты #Дом", NOW)

    assert draft.list_name == "дом"
    assert draft.tags == frozenset({"продукты", "дом"})
    assert draft.title == "Купить МОЛОКО"


@pytest.mark.parametrize(
    ("text", "deadline"),
    [
        ("дом Купить молоко", None),
        ("дом Купить молоко завтра 18:00", datetime(2026, 12, 6, 18, 0)),
        ("дом Купить молоко сегодня 9:30", datetime(2026, 12, 5, 9, 30)),
        ("дом Купить молоко послезавтра 00:00", datetime(2026, 12, 7, 0, 0)),
        ("дом Купить молоко 25.12 18:00", datetime(2026, 12, 25, 18, 0)),
        ("дом Позвонить через 30м", NOW + timedelta(minutes=30)),
        ("дом Позвонить через 2ч", NOW + timedelta(hours=2)),
        ("дом Позвонить через 1д", NOW + timedelta(days=1)),
        # Без времени берётся 9:00.
        ("дом Купить молоко завтра", datetime(2026, 12, 6, 9, 0)),
        ("дом Поздравить 01.01", datetime(2027, 1, 1, 9, 0)),
    ],
)
def test_deadline_forms(text: str, deadline: datetime | None) -> None:
    assert parse_add(text, NOW).deadline == deadline


@pytest.mark.parametrize(
    "title",
    [
        "Завтра экзамен",
        "Пройти через лес",
        "через 5 попугаев",
        "Созвон в 18:00",
        "25.12 что-то",
    ],
)
def test_words_that_look_like_deadline_stay_in_title(title: str) -> None:
    # Срок узнаётся по концу текста. Если конец не похож на срок,
    # все слова остаются текстом задачи.
    assert parse_add(f"дом {title}", NOW).title == title


def test_deadline_goes_before_tags() -> None:
    draft = parse_add("дом Купить молоко завтра 18:00 #продукты", NOW)

    assert draft.deadline == datetime(2026, 12, 6, 18, 0)
    assert draft.title == "Купить молоко"
    assert draft.tags == frozenset({"продукты"})


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "дом",
        "дом #тег",
        "дом Купить #",
        "дом завтра 18:00",
        "дом через 2ч",
        "дом Купить завтра 25:00",
        "дом Купить 32.05 10:00",
    ],
)
def test_bad_command_raises_parse_error(text: str) -> None:
    with pytest.raises(ParseError):
        parse_add(text, NOW)


def test_error_message_names_the_problem() -> None:
    with pytest.raises(ParseError, match="25:00"):
        parse_add("дом Купить завтра 25:00", NOW)
