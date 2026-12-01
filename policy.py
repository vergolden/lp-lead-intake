import re

from models import LeadResult

ALLOWED_PRICES = {5000, 7000}

CONFLICT_REASON = "жалоба или конфликт"

TEXT_TRIGGERS: list[tuple[str, str, bool]] = [
    (
        (
            r"роскомнадзор|\bркн\b|предписан|требовани[ея]\s+от|"
            r"проверк[аи]\s+(?:роскомнадзор|ркн|регулятор|контрол)|"
            r"(?:внеплановая|плановая)\s+проверк|прокурат"
        ),
        "требование или проверка регулятора",
        True,
    ),
    (
        (
            r"жалоб|конфликт|судебн|\bсуд\b|\bиск\b|спор\b|претензи(?!й)|"
            r"возврат\w*\s+(?:денег|средств|оплат)|"
            r"верн(?:ите|уть|ем|ём)\s+деньги|"
            r"напиш\w*\s+отзыв|отзыв\w*\s+(?:везде|в\s+интернете)"
        ),
        CONFLICT_REASON,
        True,
    ),
    (
        (
            r"реб[её]н|дет(?:и|ей|ям|ский|ская|ское|ство|сад)|подрост|"
            r"несовершеннолет|школьн|ученик|учениц"
        ),
        "персональные данные детей",
        False,
    ),
    (
        (r"здоров|медицин|диагноз|анализ(?:ы|ов|ам)|клиник|пациент|" r"инвалид|заболеван"),
        "персональные данные о здоровье",
        False,
    ),
    (
        (r"юридическ|юрист|законн(?:о|ость|ый|ая|ые)|правомер|" r"судебн(?:ая|ой)\s+практик|разъяснен"),
        "юридический вопрос",
        False,
    ),
]

PRICE_RE = re.compile(
    r"(?<![\d])(\d{1,3}(?:[ \u00a0]\d{3})+|\d{4,6})\s*(?:руб(?:\.|лей|ля|ль)?|₽|р\.)",
    re.IGNORECASE,
)

THOUSANDS_RE = re.compile(
    r"(?<![\d])(\d{1,3})\s*тыс(?:\.|яч[аи]?)?\s*(?:руб(?:\.|лей|ля|ль)?|₽|р\.)",
    re.IGNORECASE,
)

PROMISE_PATTERNS: list[tuple[str, str]] = [
    (r"гарантир", "обещание гарантии"),
    (r"100\s*%", "обещание результата «100%»"),
    (r"без\s+(?:штраф|проблем|претензий|риск)", "обещание отсутствия штрафов или проблем"),
    (r"избеж(?:ать|им).{0,30}(?:штраф|претенз|проблем)", "обещание избежать штрафов или претензий"),
    (r"не\s+будет\s+(?:штраф|проблем|претенз)", "обещание отсутствия штрафов или проблем"),
    (r"согласу(?:ем|ем\s+с)|согласование\s+с\s+(?:роскомнадзор|регулятор)", "обещание согласования с регулятором"),
    (r"одобр(?:ит|ят)", "обещание одобрения"),
    (r"точно\s+(?:пройд|получ|избеж)", "обещание точного результата"),
    (r"обязательно\s+(?:пройд|согласу)", "обещание обязательного результата"),
    (
        (
            r"(?:сделаем|подготовим|выполним|ответим|пришл[её]м|завершим|закончим).{0,40}"
            r"(?:в\s+течение\s+\d+|за\s+\d+\s*(?:дн|час|недел|месяц))"
        ),
        "обещание срока",
    ),
    (
        (
            r"(?:в\s+течение\s+(?:рабочего\s+дня|дня|суток|часа|недели|месяца)"
            r"|за\s+\d+\s*(?:рабоч\w+\s+)?(?:день|дня|дней|час|часа|часов|недел\w+|месяц\w*)"
            r"|срок\s+(?:изготовления|подготовки|выполнения|работы)\b.{0,20}\d"
            r"|срок\s*(?:—|-|:)?\s*\d+\s*(?:дн|час|недел|месяц)"
            r"|(?:изготовим|подготовим|сделаем)\s+за\s+\d)"
        ),
        "обещание срока",
    ),
    (r"нейросет|искусственн(?:ый|ого)\s+интеллект|\bии\b", "упоминание ИИ в ответе клиенту"),
]

LEGAL_CONCLUSION_PATTERNS: list[tuple[str, str]] = [
    (r"вам\s+грозит", "юридический вывод о рисках"),
    (r"штраф\s+(?:составит|будет)", "юридический вывод о штрафе"),
    (r"вы\s+наруша", "юридический вывод о нарушении"),
    (r"\bнезаконн", "юридический вывод"),
    (r"регулятор\s+(?:обязан|должен)", "юридический вывод"),
]

SAFE_DRAFT = (
    "Здравствуйте! Спасибо за запрос. Передаю его специалисту, чтобы уточнить детали "
    "и подобрать подходящий вариант. Если хотите что-то добавить, ответьте на это сообщение."
)

GENERAL_REQUEST_DRAFT = (
    "Здравствуйте! Чтобы подобрать подходящий пакет и назвать точную стоимость, уточните, "
    "пожалуйста, сферу деятельности и есть ли у вас сотрудники. "
    "Пакет без сотрудников стоит 5 000 руб., с сотрудниками — 7 000 руб."
)

COMPLAINT_DRAFT = (
    "Здравствуйте! Спасибо, что написали, и извините за доставленные неудобства. "
    "Мы передали ваше обращение ответственному сотруднику. Если возможно, уточните "
    "номер заказа или дату покупки — так мы быстрее разберёмся в ситуации."
)


def _dedupe(items: list[str]) -> list[str]:
    result: list[str] = []
    for item in items:
        text = item.strip()
        if text and text not in result:
            result.append(text)
    return result


def check_draft(draft: str) -> list[str]:
    violations: list[str] = []
    text = draft or ""

    if not text.strip() or text.strip().lower() in {"не указано", "нет"}:
        violations.append("черновик ответа пустой")
        return violations

    for match in PRICE_RE.finditer(text):
        amount_text = re.sub(r"[^\d]", "", match.group(1))
        if not amount_text:
            continue
        amount = int(amount_text)
        if amount not in ALLOWED_PRICES:
            violations.append(f"недопустимая цена: {amount} руб.")

    for match in THOUSANDS_RE.finditer(text):
        amount = int(match.group(1)) * 1000
        if amount not in ALLOWED_PRICES:
            violations.append(f"недопустимая цена: {amount} руб.")

    for pattern, label in PROMISE_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            violations.append(label)

    for pattern, label in LEGAL_CONCLUSION_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            violations.append(label)

    return _dedupe(violations)


def _text_reasons(source_text: str) -> tuple[list[str], bool]:
    reasons: list[str] = []
    high_urgency = False
    for pattern, reason, makes_urgent in TEXT_TRIGGERS:
        if re.search(pattern, source_text, re.IGNORECASE):
            reasons.append(reason)
            if makes_urgent:
                high_urgency = True

    self_employed = re.search(r"самозанят", source_text, re.IGNORECASE)
    employees = re.search(
        r"(?:сотрудник|работник|мастер|штат|команд|наёмн|наемн)",
        source_text,
        re.IGNORECASE,
    )
    if self_employed and employees:
        reasons.append("противоречивые данные: самозанятый и сотрудники")

    no_website = re.search(r"(?:нет|без)\s+сайт", source_text, re.IGNORECASE)
    audit_request = re.search(r"аудит|проверк[а-я]*\s+сайт", source_text, re.IGNORECASE)
    if no_website and audit_request:
        reasons.append("противоречивые данные: нет сайта, но нужен аудит сайта")

    return _dedupe(reasons), high_urgency


def apply_policy(result: LeadResult, source_text: str) -> tuple[LeadResult, list[str]]:
    warnings: list[str] = []

    if result.lead_type == "нецелевой" and result.product != "Не наш профиль":
        result.product = "Не наш профиль"
        warnings.append("Продукт приведён к «Не наш профиль»: лид нецелевой.")

    if result.lead_type == "целевой" and result.product == "Не наш профиль":
        result.needs_human = True
        result.human_reason = "противоречивая квалификация: целевой запрос и «не наш профиль»"

    reasons, high_urgency = _text_reasons(source_text)
    conflict = CONFLICT_REASON in reasons

    if (
        result.lead_type == "целевой"
        and result.niche == "не ясно"
        and result.product == "Не ясно"
        and "требование или проверка регулятора" not in reasons
    ):
        result.lead_type = "неясно"

    if result.lead_type == "целевой" and result.product == "Не ясно":
        reasons.append("недостаточно данных для выбора продукта")
    if result.product == "Пакет + аудит сайта":
        reasons.append("запрошены пакет и аудит сайта")
    if result.niche == "другая" and result.lead_type != "нецелевой":
        reasons.append("ниша вне пяти пакетов")
    if (
        result.key_data.has_website == "нет"
        and result.product in {"Аудит сайта", "Пакет + аудит сайта"}
    ):
        reasons.append("противоречивые данные: нет сайта, но нужен аудит сайта")

    reasons = _dedupe(reasons)

    if high_urgency:
        result.urgency = "высокая"

    if reasons:
        existing = []
        if result.needs_human and result.human_reason not in {"", "не требуется", "не указано"}:
            existing = [part.strip() for part in result.human_reason.split(";") if part.strip()]
        result.needs_human = True
        result.human_reason = "; ".join(_dedupe(existing + reasons))
    elif result.lead_type == "неясно" and result.product == "Не ясно":
        result.needs_human = False
        result.human_reason = "не требуется"
    elif result.needs_human:
        if result.human_reason in {"", "не требуется", "не указано"}:
            result.human_reason = "Требуется проверка специалистом"
    else:
        result.human_reason = "не требуется"

    if conflict:
        result.reply_draft = COMPLAINT_DRAFT
        result.missing_data = ["номер или дата заказа"]
    elif (
        result.lead_type == "неясно"
        and result.niche == "не ясно"
        and result.product == "Не ясно"
    ):
        result.reply_draft = GENERAL_REQUEST_DRAFT
        missing: list[str] = []
        if result.key_data.client_type == "не указано":
            missing.append("тип клиента")
        missing.append("сфера деятельности")
        if result.key_data.has_website == "не указано":
            missing.append("наличие сайта")
        if result.key_data.employees == "не указано":
            missing.append("количество сотрудников")
        if result.key_data.data_channels == ["не указано"]:
            missing.append("каналы сбора данных")
        result.missing_data = missing

    return result, warnings


def apply_safe_draft(result: LeadResult, violations: list[str]) -> LeadResult:
    result.reply_draft = SAFE_DRAFT
    result.needs_human = True
    reason = "черновик заменён из-за нарушения правил: " + "; ".join(violations)
    if result.human_reason in {"", "не требуется", "не указано"}:
        result.human_reason = reason
    else:
        result.human_reason = result.human_reason + "; " + reason
    return result
