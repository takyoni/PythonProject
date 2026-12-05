"""Разбор команды /add: превращает текст сообщения в данные новой задачи."""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from todo_bot.errors import ParseError

# Слово-день -> сколько дней прибавить к сегодняшнему.
DAY_WORDS = {"сегодня": 0, "завтра": 1, "послезавтра": 2}
# Буква в «через 2ч» -> сколько длится одна такая единица.
DURATION_UNITS = {"м": timedelta(minutes=1), "ч": timedelta(hours=1), "д": timedelta(days=1)}
# Время срока, если оно не указано: «Купить молоко завтра» значит «завтра в 9:00».
DEFAULT_TIME = time(9, 0)

TIME = re.compile(r"(\d{1,2}):(\d{2})")
DAY_MONTH = re.compile(r"(\d{1,2})\.(\d{1,2})")
DURATION = re.compile(r"(\d+)([мчд])")

ADD_EXAMPLE = "/add дом Купить молоко завтра 18:00 #продукты"


@dataclass(frozen=True)
class TaskDraft:
    """Данные новой задачи. Номера и времени создания у неё ещё нет."""

    list_name: str
    title: str
    tags: frozenset[str]
    deadline: datetime | None


def parse_add(text: str, now: datetime) -> TaskDraft:
    """Раскладывает текст после /add на список, срок, текст задачи и теги.

    Первое слово — имя списка. Слова через # — теги. Срок, если он есть,
    стоит в конце остального текста: «завтра 18:00» или «через 2ч».
    То, что осталось, — текст задачи.
    """
    words = text.split()
    if not words:
        raise ParseError(f"Напишите, что добавить. Пример: {ADD_EXAMPLE}")

    list_name, rest = words[0], words[1:]

    # Сначала убираем теги, чтобы срок искать в конце чистого текста задачи.
    tags: set[str] = set()
    words_without_tags: list[str] = []
    for word in rest:
        if not word.startswith("#"):
            words_without_tags.append(word)
        elif len(word) > 1:
            tags.add(word[1:].lower())
        else:
            raise ParseError("После # должен быть текст тега, например #дом")

    deadline, title_words = take_deadline(words_without_tags, now)
    if not title_words:
        raise ParseError(f"Не понял текст задачи. Пример: {ADD_EXAMPLE}")

    # Имена списков и теги — в нижнем регистре, чтобы «Дом» и «дом»
    # были одним списком.
    return TaskDraft(list_name.lower(), " ".join(title_words), frozenset(tags), deadline)


def take_deadline(words: list[str], now: datetime) -> tuple[datetime | None, list[str]]:
    """Забирает срок с конца списка слов.

    Срок — это конец текста: «завтра», «завтра 18:00», «25.12 18:00»
    или «через 2ч». Возвращает (срок, оставшиеся слова). Если срока нет,
    возвращает (None, те же слова).
    """
    if not words:
        return None, words

    last = words[-1].lower()
    before = words[-2].lower() if len(words) > 1 else ""

    # «через 2ч»
    if before == "через" and DURATION.fullmatch(last) is not None:
        return now + parse_duration(last), words[:-2]

    # «завтра 18:00» и «25.12 18:00»
    is_day_before = before in DAY_WORDS or DAY_MONTH.fullmatch(before) is not None
    if TIME.fullmatch(last) is not None and is_day_before:
        day = day_word_to_date(before, now)
        return on_day(day, parse_time(last), now), words[:-2]

    # «завтра» и «25.12» без времени: берём время по умолчанию
    is_day_last = last in DAY_WORDS or DAY_MONTH.fullmatch(last) is not None
    if is_day_last:
        return on_day(day_word_to_date(last, now), DEFAULT_TIME, now), words[:-1]

    return None, words


def day_word_to_date(word: str, now: datetime) -> date:
    """«завтра» или «25.12» -> дата."""
    if word in DAY_WORDS:
        return now.date() + timedelta(days=DAY_WORDS[word])
    return parse_day(word, now)


def on_day(day: date, clock: time, now: datetime) -> datetime:
    """Дата и время -> момент в той же таймзоне, что и now."""
    return datetime.combine(day, clock, tzinfo=now.tzinfo)


def parse_time(clock: str) -> time:
    """«18:00» -> time(18, 0)."""
    match = TIME.fullmatch(clock)
    if match is None:
        raise ParseError(f"Не понимаю время «{clock}». Нужен формат ЧЧ:ММ, например 18:00")
    try:
        return time(int(match[1]), int(match[2]))
    except ValueError as error:
        raise ParseError(f"Нет такого времени: {clock}") from error


def parse_day(word: str, now: datetime) -> date:
    """«25.12» -> дата. Если день в этом году уже прошёл, берётся следующий год."""
    match = DAY_MONTH.fullmatch(word)
    if match is None:
        raise ParseError(f"Не понимаю дату «{word}». Нужен формат ДД.ММ, например 25.12")
    try:
        day = date(now.year, int(match[2]), int(match[1]))
        if day < now.date():
            day = day.replace(year=now.year + 1)
    except ValueError as error:
        raise ParseError(f"Нет такой даты: {word}") from error
    return day


def parse_duration(word: str) -> timedelta:
    """«2ч» -> timedelta(hours=2)."""
    match = DURATION.fullmatch(word)
    if match is None:
        raise ParseError(f"Не понимаю срок «{word}». Нужно: через 30м, через 2ч или через 1д")
    return int(match[1]) * DURATION_UNITS[match[2]]
