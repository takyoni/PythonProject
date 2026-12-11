"""Разбор команды /add: превращает текст сообщения в данные новой задачи."""

from dataclasses import dataclass
from datetime import datetime, time, timedelta

from todo_bot.errors import ParseError

# Слово-день -> сколько дней прибавить к сегодняшнему.
DAY_WORDS = {"сегодня": 0, "завтра": 1, "послезавтра": 2}
# Буква в «через 2ч» -> сколько длится одна такая единица.
DURATION_UNITS = {"м": timedelta(minutes=1), "ч": timedelta(hours=1), "д": timedelta(days=1)}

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

    list_name = words[0]
    rest = words[1:]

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

    Срок — это конец текста: «завтра 18:00» или «через 2ч». Возвращает
    (срок, оставшиеся слова). Если срока нет, возвращает (None, те же слова).
    """
    if not words:
        return None, words

    last = words[-1].lower()  # последнее слово
    if len(words) > 1:
        before = words[-2].lower()  # второе с конца
    else:
        before = ""

    if before == "через" and looks_like_duration(last):
        return now + parse_duration(last), words[:-2]
    if before in DAY_WORDS and looks_like_time(last):
        day = now.date() + timedelta(days=DAY_WORDS[before])
        return datetime.combine(day, parse_time(last), tzinfo=now.tzinfo), words[:-2]
    return None, words


def looks_like_time(word: str) -> bool:
    """Похоже ли слово на время: две части из цифр, разделённые двоеточием."""
    hours, colon, minutes = word.partition(":")
    return colon == ":" and hours.isdigit() and minutes.isdigit()


def looks_like_duration(word: str) -> bool:
    """Похоже ли слово на длительность: число и одна буква, например 2ч."""
    return len(word) > 1 and word[:-1].isdigit() and word[-1] in DURATION_UNITS


def parse_time(clock: str) -> time:
    """«18:00» -> time(18, 0)."""
    hours, colon, minutes = clock.partition(":")
    try:
        return time(int(hours), int(minutes))
    except ValueError as error:
        raise ParseError(f"Нет такого времени: {clock}") from error


def parse_duration(word: str) -> timedelta:
    """«2ч» -> timedelta(hours=2)."""
    return int(word[:-1]) * DURATION_UNITS[word[-1]]
