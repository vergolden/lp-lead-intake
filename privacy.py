"""Анонимизация персональных данных перед отправкой текста заявки в GigaChat.

Модуль детерминированный: словари имён и регулярные выражения, без внешних
сервисов. Соответствие «токен -> реальное значение» живёт только внутри одного
вызова analyze_request и нигде не сохраняется и не логируется.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from lead import LeadContact
from models import LeadResult

TOKEN_PREFIX = {
    "phone": "ТЕЛЕФОН",
    "email": "EMAIL",
    "inn": "ИНН",
    "name": "ИМЯ",
    "address": "АДРЕС",
}

KIND_ORDER = {"email": 0, "phone": 1, "inn": 2, "address": 3, "name": 4}

COUNT_ORDER = ("name", "phone", "email", "inn", "address")

KIND_SYNONYMS = {
    "ТЕЛЕФОН": "phone",
    "EMAIL": "email",
    "ПОЧТА": "email",
    "ИНН": "inn",
    "ИМЯ": "name",
    "ФИО": "name",
    "АДРЕС": "address",
}

MALE_NAMES = (
    "александр", "алексей", "анатолий", "андрей",
    "антон", "аркадий", "арсений", "артём",
    "артем", "артур", "богдан", "борис",
    "вадим", "валентин", "валерий", "василий",
    "виктор", "виталий", "владимир", "владислав",
    "всеволод", "вячеслав", "геннадий", "георгий",
    "герман", "глеб", "григорий", "даниил",
    "данил", "денис", "дмитрий", "евгений",
    "егор", "иван", "игорь", "илья",
    "иннокентий", "кирилл", "клим", "константин",
    "лев", "леонид", "макар", "максим",
    "марат", "марк", "матвей", "михаил",
    "никита", "николай", "олег", "павел",
    "пётр", "петр", "платон", "прохор",
    "родион", "роман", "ростислав", "руслан",
    "савва", "семён", "семен", "сергей",
    "станислав", "степан", "святослав", "тарас",
    "тимофей", "тимур", "тихон", "фёдор",
    "федор", "феликс", "филипп", "эдуард",
    "юрий", "яков", "ян", "ярослав",
)

FEMALE_NAMES = (
    "александра", "алёна", "алена", "алина",
    "алла", "анастасия", "анна", "антонина",
    "валентина", "валерия", "варвара", "василиса",
    "вера", "вероника", "виктория", "виталина",
    "владислава", "галина", "дарья", "диана",
    "дина", "елизавета", "зинаида", "зоя",
    "инна", "ирина", "карина", "кира",
    "клавдия", "ксения", "лада", "лариса",
    "лидия", "лилия", "любовь", "людмила",
    "маргарита", "марина", "мария", "марфа",
    "милана", "надежда", "наталья", "нина",
    "нонна", "оксана", "олеся", "ольга",
    "полина", "раиса", "регина", "римма",
    "роза", "светлана", "софья", "софия",
    "тамара", "татьяна", "ульяна", "яна",
    "ярослава", "юлия",
)

NAMES = frozenset(MALE_NAMES + FEMALE_NAMES)

STOP_WORDS = frozenset(
    (
        "роскомнадзор", "роскомнадзора", "роскомнадзору", "фстэк",
        "фсб", "мвд", "гигачат", "gigachat",
        "telegram", "телеграм", "вконтакте", "whatsapp",
        "ватсап", "сбербанк", "тинькофф",
        "сколько", "столько", "только", "насколько", "поскольку", "нисколько",
        "какой", "какая", "какое", "какие", "каком", "когда", "где",
        "зачем", "почему", "можно", "нужно", "нужен", "нужна", "нужны",
        "здравствуйте", "добрый", "доброе", "доброго", "спасибо",
        "пожалуйста", "подскажите", "скажите",
    )
)

COMPANY_WORDS = (
    "ооо",
    "ип",
    "ао",
    "пао",
    "зао",
    "нко",
    "салон",
    "студия",
    "школа",
    "клуб",
    "центр",
    "компания",
    "агентство",
    "магазин",
    "фирма",
)

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+7|8|7)[\s\-()]*\d{3}[\s\-()]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}(?!\d)"
)
INN_RE = re.compile(r"(?<!\d)(?:\d{12}|\d{10})(?!\d)")
POSTAL_RE = re.compile(r"(?:почтовый\s+)?индекс\s*:?\s*\d{6}", re.IGNORECASE)

ADDR_ABBR = r"(?:г|гор|ул|пр-т|пер|ш|наб|пл|б-р|мкр|обл|р-н|дер|пос|корп|стр|оф|пом|кв|д)"
ADDR_WORD = (
    r"(?:город|улица|проспект|переулок|шоссе|набережная|площадь|бульвар|"
    r"микрорайон|область|район|деревня|посёлок|поселок|корпус|строение|офис|"
    r"помещение|квартира|дом|село)"
)
ADDR_MARKER = rf"(?:{ADDR_ABBR}|{ADDR_WORD})"
ADDR_LOCALITY = rf"{ADDR_MARKER}\.?\s+[А-ЯЁ][\w\-]+"
ADDR_STREET = rf"{ADDR_MARKER}\.?\s+[А-ЯЁа-яё0-9][\w\-]*(?:\s+[А-ЯЁа-яё][\w\-]*){{0,2}}"
ADDR_PART = rf"{ADDR_MARKER}\.?\s*[\dА-ЯЁа-яё][\w\-/]*"
ADDRESS_RE = re.compile(
    rf"(?<![\w])(?:{ADDR_LOCALITY}|{ADDR_STREET})(?:\s*,\s*{ADDR_PART}){{0,5}}"
)

CAP_WORD_RE = re.compile(r"[А-ЯЁ][а-яё]*(?:-[А-ЯЁ][а-яё]*)?")
PATRONYMIC_RE = re.compile(r"^[А-ЯЁ][а-яё]*(?:ович|евич|ьевич|овн|евн|ичн|иничн)[а-яё]{0,3}$")
SURNAME_RE = re.compile(
    r"^[А-ЯЁ][а-яё]{2,}(?:ов|ев|ёв|ин|ын|ский|цкий|ская|цкая|ых|их|ко|ук|юк|ян|дзе|швили|енко|чук|ич)"
    r"[а-яё]{0,3}$"
)
SETTLEMENT_SUFFIXES = ("ово", "ево", "ино", "ыно", "ское", "цкое")
ADJECTIVE_SURNAME_ENDINGS = ("ая", "яя", "ой")

TOKEN_RE = re.compile(
    r"\[\s*(?P<bt>ТЕЛЕФОН|EMAIL|ПОЧТА|ИНН|ИМЯ|ФИО|АДРЕС)\s*[_\- ]?\s*(?P<bn>\d+)\s*\]"
    r"|(?<![\w])(?P<kt>ТЕЛЕФОН|EMAIL|ПОЧТА|ИНН|ИМЯ|ФИО|АДРЕС)[_\-](?P<kn>\d+)(?![\w])"
    r"|(?<![\w])(?P<st>ТЕЛЕФОН|EMAIL|ПОЧТА|ИНН|ИМЯ|ФИО|АДРЕС)\s+(?P<sn>\d+)(?![\w])",
    re.IGNORECASE,
)


@dataclass
class AnonymizedText:
    text: str
    mapping: dict[str, str]
    counts: dict[str, int] = field(default_factory=dict)


def format_counts(counts: Mapping[str, int]) -> str:
    """Журнал замен: только типы и числа, без самих значений."""
    return "; ".join(
        f"{TOKEN_PREFIX[kind]}: {counts[kind]}"
        for kind in COUNT_ORDER
        if counts.get(kind)
    )


@dataclass
class _Candidate:
    start: int
    end: int
    kind: str
    value: str
    token: str | None = None


def _dedupe(items: list[str]) -> list[str]:
    result: list[str] = []
    for item in items:
        if item and item not in result:
            result.append(item)
    return result


def _word_norm(value: str) -> str:
    return value.strip().lower().replace("ё", "е")


def _normalize(kind: str, value: str) -> str:
    if kind == "phone":
        digits = re.sub(r"\D", "", value)
        if len(digits) == 11 and digits.startswith("8"):
            digits = "7" + digits[1:]
        return digits
    if kind == "email":
        return value.strip().lower()
    if kind == "name":
        return " ".join(_word_norm(part) for part in value.split())
    return " ".join(value.split()).lower()


def _overlaps(left: _Candidate, right: _Candidate) -> bool:
    return left.start < right.end and right.start < left.end


def _is_word_sequence(inner: str, outer: str) -> bool:
    short = inner.split()
    long = outer.split()
    if not short or len(short) > len(long):
        return False
    for index in range(len(long) - len(short) + 1):
        if long[index : index + len(short)] == short:
            return True
    return False


def _is_company_context(text: str, start: int) -> bool:
    window = text[max(0, start - 40) : start].lower()
    return bool(
        re.search(
            r"(?:^|[\s«\"'])(?:" + "|".join(COMPANY_WORDS) + r")\s+[«\"]?\s*$",
            window,
        )
    )


def _name_kind(word: str) -> str | None:
    norm = _word_norm(word)
    if len(norm) < 3 or norm in STOP_WORDS:
        return None
    if norm in NAMES:
        return "first"
    if len(norm) > 3 and norm[-1] in "аяуеыой" and norm[:-1] in NAMES:
        return "first"
    if PATRONYMIC_RE.match(word):
        return "patronymic"
    if norm.endswith(SETTLEMENT_SUFFIXES):
        return None
    if SURNAME_RE.match(word):
        return "surname"
    return None


def _name_spans(text: str) -> list[_Candidate]:
    words = [(match.start(), match.end(), match.group()) for match in CAP_WORD_RE.finditer(text)]
    runs: list[list[tuple[int, int, str]]] = []
    current: list[tuple[int, int, str]] = []
    for word in words:
        if current:
            gap = text[current[-1][1] : word[0]]
            if gap.strip() or len(gap) > 2:
                runs.append(current)
                current = []
        current.append(word)
    if current:
        runs.append(current)

    candidates: list[_Candidate] = []
    for run in runs:
        index = 0
        while index < len(run):
            matched = False
            for size in (3, 2, 1):
                window = run[index : index + size]
                if len(window) < size:
                    continue
                kinds = [_name_kind(word[2]) for word in window]
                if any(kind is None for kind in kinds):
                    continue
                if size == 1 and kinds[0] == "surname":
                    word = window[0][2]
                    if word.lower().endswith(ADJECTIVE_SURNAME_ENDINGS):
                        continue
                    if len(_word_norm(word)) < 5:
                        continue
                if _is_company_context(text, window[0][0]):
                    continue
                candidates.append(
                    _Candidate(
                        start=window[0][0],
                        end=window[-1][1],
                        kind="name",
                        value=text[window[0][0] : window[-1][1]],
                    )
                )
                index += size
                matched = True
                break
            if not matched:
                index += 1
    return candidates


def _form_name_spans(text: str, name: str) -> list[_Candidate]:
    words = name.split()
    if not words:
        return []
    pattern = r"(?<![\w])" + r"\s+".join(re.escape(word) for word in words) + r"(?![\w])"
    return [
        _Candidate(start=match.start(), end=match.end(), kind="name", value=match.group())
        for match in re.finditer(pattern, text, re.IGNORECASE)
    ]


def _merge_name_spans(
    generic: list[_Candidate], form: list[_Candidate], text: str
) -> list[_Candidate]:
    merged: list[_Candidate] = []
    used_form = [False] * len(form)
    for candidate in generic:
        hit = False
        for index, form_span in enumerate(form):
            if _overlaps(candidate, form_span):
                start = min(candidate.start, form_span.start)
                end = max(candidate.end, form_span.end)
                merged.append(
                    _Candidate(
                        start=start,
                        end=end,
                        kind="name",
                        value=text[start:end],
                        token=form_span.token,
                    )
                )
                used_form[index] = True
                hit = True
                break
        if not hit:
            merged.append(candidate)
    for index, form_span in enumerate(form):
        if not used_form[index]:
            merged.append(form_span)
    return merged


def anonymize(text: str, contact: LeadContact | None = None) -> AnonymizedText:
    source = text or ""
    registry: dict[tuple[str, str], str] = {}
    mapping: dict[str, str] = {}
    counters: dict[str, int] = {}

    def make_token(kind: str, value: str) -> str:
        norm = _normalize(kind, value)
        token = registry.get((kind, norm))
        if token is None and kind == "name":
            for (reg_kind, reg_norm), reg_token in registry.items():
                if reg_kind != "name":
                    continue
                if _is_word_sequence(norm, reg_norm) or _is_word_sequence(reg_norm, norm):
                    token = reg_token
                    break
        if token is None:
            counters[kind] = counters.get(kind, 0) + 1
            token = f"[{TOKEN_PREFIX[kind]}_{counters[kind]}]"
        registry[(kind, norm)] = token
        if len(value) > len(mapping.get(token, "")):
            mapping[token] = value
        return token

    form_spans: list[_Candidate] = []
    if contact is not None:
        if contact.name.strip():
            spans = _form_name_spans(source, contact.name.strip())
            if spans:
                token = make_token("name", contact.name.strip())
                for span in spans:
                    span.token = token
                    form_spans.append(span)
        if contact.phone.strip():
            target = _normalize("phone", contact.phone)
            spans = [
                _Candidate(match.start(), match.end(), "phone", match.group())
                for match in PHONE_RE.finditer(source)
                if _normalize("phone", match.group()) == target
            ]
            if spans:
                token = make_token("phone", contact.phone.strip())
                for span in spans:
                    span.token = token
                    form_spans.append(span)
        if contact.email.strip():
            target = _normalize("email", contact.email)
            spans = [
                _Candidate(match.start(), match.end(), "email", match.group())
                for match in EMAIL_RE.finditer(source)
                if _normalize("email", match.group()) == target
            ]
            if spans:
                token = make_token("email", contact.email.strip())
                for span in spans:
                    span.token = token
                    form_spans.append(span)

    candidates: list[_Candidate] = []
    candidates.extend(_Candidate(m.start(), m.end(), "email", m.group()) for m in EMAIL_RE.finditer(source))
    candidates.extend(_Candidate(m.start(), m.end(), "phone", m.group()) for m in PHONE_RE.finditer(source))
    candidates.extend(_Candidate(m.start(), m.end(), "inn", m.group()) for m in INN_RE.finditer(source))
    candidates.extend(
        _Candidate(m.start(), m.end(), "address", m.group()) for m in ADDRESS_RE.finditer(source)
    )
    candidates.extend(
        _Candidate(m.start(), m.end(), "address", m.group()) for m in POSTAL_RE.finditer(source)
    )
    candidates.extend(
        _merge_name_spans(
            _name_spans(source),
            [span for span in form_spans if span.kind == "name"],
            source,
        )
    )
    candidates.extend(span for span in form_spans if span.kind in {"phone", "email"})

    candidates.sort(key=lambda item: (KIND_ORDER[item.kind], -(item.end - item.start), item.start))
    accepted: list[_Candidate] = []
    for candidate in candidates:
        if any(_overlaps(candidate, taken) for taken in accepted):
            continue
        accepted.append(candidate)

    accepted.sort(key=lambda item: item.start)
    counts: dict[str, int] = {}
    for candidate in accepted:
        counts[candidate.kind] = counts.get(candidate.kind, 0) + 1
    parts: list[str] = []
    cursor = 0
    for candidate in accepted:
        token = candidate.token or make_token(candidate.kind, candidate.value)
        parts.append(source[cursor : candidate.start])
        parts.append(token)
        cursor = candidate.end
    parts.append(source[cursor:])

    return AnonymizedText(text="".join(parts), mapping=mapping, counts=counts)


def restore_text(text: str, mapping: Mapping[str, str]) -> tuple[str, list[str]]:
    leftovers: list[str] = []

    def replace(match: re.Match[str]) -> str:
        kind_raw = match.group("bt") or match.group("kt") or match.group("st") or ""
        number = match.group("bn") or match.group("kn") or match.group("sn") or ""
        kind = KIND_SYNONYMS.get(kind_raw.upper())
        if kind is None:
            return match.group(0)
        canonical = f"[{TOKEN_PREFIX[kind]}_{number}]"
        value = mapping.get(canonical)
        if value is None:
            leftovers.append(match.group(0))
            return match.group(0)
        return value

    restored = TOKEN_RE.sub(replace, text or "")
    return restored, _dedupe(leftovers)


def restore_lead(result: LeadResult, mapping: Mapping[str, str]) -> tuple[LeadResult, list[str]]:
    leftovers: list[str] = []

    for field_name in ("company", "summary", "next_step", "reply_draft", "human_reason"):
        restored, left = restore_text(getattr(result, field_name), mapping)
        setattr(result, field_name, restored)
        leftovers.extend(left)

    missing: list[str] = []
    for item in result.missing_data:
        restored, left = restore_text(item, mapping)
        missing.append(restored)
        leftovers.extend(left)
    result.missing_data = missing

    for field_name in ("client_type", "employees"):
        restored, left = restore_text(getattr(result.key_data, field_name), mapping)
        setattr(result.key_data, field_name, restored)
        leftovers.extend(left)

    channels: list[str] = []
    for channel in result.key_data.data_channels:
        restored, left = restore_text(channel, mapping)
        channels.append(restored)
        leftovers.extend(left)
    result.key_data.data_channels = channels

    return result, _dedupe(leftovers)
