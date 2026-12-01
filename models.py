from typing import Any, Literal

from pydantic import BaseModel, Field

LeadType = Literal["целевой", "нецелевой", "неясно"]
Niche = Literal["beauty", "fitness", "edtech", "ecommerce", "realestate", "другая", "не ясно"]
Urgency = Literal["высокая", "обычная"]
Confidence = Literal["high", "medium", "low"]
Category = Literal[
    "аудит_сайта",
    "разработка_документов",
    "регистрация_ркн",
    "консультация",
    "другое",
]
Product = Literal[
    "Пакет для beauty",
    "Пакет для fitness",
    "Пакет для edtech",
    "Пакет для ecommerce",
    "Пакет для realestate",
    "Аудит сайта",
    "Пакет + аудит сайта",
    "Не наш профиль",
    "Не ясно",
]


class KeyData(BaseModel):
    client_type: str = "не указано"
    has_website: str = "не указано"
    employees: str = "не указано"
    data_channels: list[str] = Field(default_factory=list)


class LeadResult(BaseModel):
    company: str
    summary: str
    category: Category
    lead_type: LeadType
    niche: Niche
    product: Product
    key_data: KeyData
    missing_data: list[str]
    urgency: Urgency
    confidence: Confidence
    next_step: str
    reply_draft: str
    needs_human: bool
    human_reason: str


LEAD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "company": {
            "type": "string",
            "description": "Название компании или имя клиента. Если не названо — «не указано».",
        },
        "summary": {
            "type": "string",
            "description": "Суть запроса в одном-двух предложениях, только по тексту.",
        },
        "category": {
            "type": "string",
            "enum": ["аудит_сайта", "разработка_документов", "регистрация_ркн", "консультация", "другое"],
            "description": "Категория запроса по классификации Legal Privacy.",
        },
        "lead_type": {
            "type": "string",
            "enum": ["целевой", "нецелевой", "неясно"],
            "description": "Квалификация лида по правилам.",
        },
        "niche": {
            "type": "string",
            "enum": ["beauty", "fitness", "edtech", "ecommerce", "realestate", "другая", "не ясно"],
            "description": "Ниша клиента.",
        },
        "product": {
            "type": "string",
            "enum": [
                "Пакет для beauty",
                "Пакет для fitness",
                "Пакет для edtech",
                "Пакет для ecommerce",
                "Пакет для realestate",
                "Аудит сайта",
                "Пакет + аудит сайта",
                "Не наш профиль",
                "Не ясно",
            ],
            "description": "Подходящий продукт из каталога.",
        },
        "key_data": {
            "type": "object",
            "properties": {
                "client_type": {
                    "type": "string",
                    "description": "Самозанятый, ИП, ООО, физлицо или «не указано».",
                },
                "has_website": {
                    "type": "string",
                    "description": "«да», «нет» или «не указано».",
                },
                "employees": {
                    "type": "string",
                    "description": "«нет», «есть» с количеством, если названо, или «не указано».",
                },
                "data_channels": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Каналы сбора данных: формы, мессенджеры, оплата, рассылки, cookie. Если нет данных — [«не указано»].",
                },
            },
            "required": ["client_type", "has_website", "employees", "data_channels"],
            "additionalProperties": False,
        },
        "missing_data": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Каких важных данных не хватает. Только конкретные пункты, без общих слов.",
        },
        "urgency": {
            "type": "string",
            "enum": ["высокая", "обычная"],
            "description": "Срочность запроса.",
        },
        "confidence": {
            "type": "string",
            "enum": ["high", "medium", "low"],
            "description": "Уверенность в разборе: high — данные полные и непротиворечивые; medium — части данных не хватает, но суть ясна; low — запрос противоречив или данных недостаточно для надёжного вывода.",
        },
        "next_step": {
            "type": "string",
            "description": "Конкретное следующее действие для менеджера.",
        },
        "reply_draft": {
            "type": "string",
            "description": "Готовый черновик ответа клиенту на русском языке, 3–6 предложений. Поле обязательно и не может быть пустым.",
        },
        "needs_human": {
            "type": "boolean",
            "description": "Нужна ли передача специалисту.",
        },
        "human_reason": {
            "type": "string",
            "description": "Причина передачи человеку или «не требуется».",
        },
    },
    "required": [
        "company",
        "summary",
        "category",
        "lead_type",
        "niche",
        "product",
        "key_data",
        "missing_data",
        "urgency",
        "confidence",
        "next_step",
        "reply_draft",
        "needs_human",
        "human_reason",
    ],
    "additionalProperties": False,
}


def build_response_format() -> dict[str, Any]:
    return {
        "type": "json_schema",
        "schema": LEAD_SCHEMA,
        "strict": True,
    }


NICHE_LABELS = {
    "beauty": "Салоны красоты (beauty)",
    "fitness": "Фитнес и студии (fitness)",
    "edtech": "Онлайн-образование (edtech)",
    "ecommerce": "Интернет-магазины (ecommerce)",
    "realestate": "Недвижимость (realestate)",
    "другая": "Другая ниша",
    "не ясно": "Не ясно",
}

PRODUCT_LABELS = {
    "Пакет для beauty": "Пакет документов для салонов красоты",
    "Пакет для fitness": "Пакет документов для фитнеса",
    "Пакет для edtech": "Пакет документов для онлайн-образования",
    "Пакет для ecommerce": "Пакет документов для интернет-магазинов",
    "Пакет для realestate": "Пакет документов для недвижимости",
    "Аудит сайта": "Аудит сайта",
    "Пакет + аудит сайта": "Пакет документов + аудит сайта",
    "Не наш профиль": "Не наш профиль",
    "Не ясно": "Не ясно",
}

LEAD_TYPE_LABELS = {
    "целевой": "Целевой",
    "нецелевой": "Нецелевой",
    "неясно": "Неясно",
}

URGENCY_LABELS = {
    "высокая": "Высокая",
    "обычная": "Обычная",
}


def _text(value: Any, default: str = "не указано") -> str:
    if value is None:
        return default
    if isinstance(value, bool):
        return "да" if value else "нет"
    result = str(value).strip()
    return result if result else default


def _list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        parts = value.replace("\n", ";").split(";")
    elif isinstance(value, (list, tuple, set)):
        parts = list(value)
    else:
        parts = [value]
    result: list[str] = []
    for item in parts:
        text = _text(item, default="")
        if not text:
            continue
        if text.lower() in {"не указано", "нет данных", "ничего", "нет"}:
            continue
        if text not in result:
            result.append(text)
    return result


def _yes_no(value: Any) -> str:
    if isinstance(value, bool):
        return "да" if value else "нет"
    text = _text(value, default="не указано").lower()
    if text in {"да", "true", "1", "yes", "есть"}:
        return "да"
    if text in {"нет", "false", "0", "no", "отсутствует"}:
        return "нет"
    if "не указ" in text or "неизвест" in text:
        return "не указано"
    if text.startswith("нет") or "сайта нет" in text:
        return "нет"
    if "есть" in text:
        return "да"
    return _text(value)


def _employees(value: Any) -> str:
    if isinstance(value, bool):
        return "есть" if value else "нет"
    if isinstance(value, (int, float)):
        return f"есть ({int(value)})"
    text = _text(value, default="не указано")
    lowered = text.lower()
    if lowered in {"да", "true", "1", "yes"}:
        return "есть"
    if lowered in {"нет", "false", "0", "no", "отсутствуют"}:
        return "нет"
    return text


CHANNEL_MARKERS = (
    "сайт",
    "форм",
    "вконтакте",
    "vk",
    "telegram",
    "телеграм",
    "whatsapp",
    "ватсап",
    "мессенджер",
    "оплат",
    "рассылк",
    "cookie",
    "куки",
    "звонк",
    "анкет",
    "инстаграм",
    "email",
    "почт",
    "приложен",
    "запись",
)


def _channels(value: Any) -> list[str]:
    result = [item for item in _list(value) if any(marker in item.lower() for marker in CHANNEL_MARKERS)]
    return result or ["не указано"]


def _client_type(value: Any) -> str:
    text = _text(value, default="не указано")
    lowered = text.lower()
    if lowered in {"", "не указано", "не указан", "нет данных", "н/д"}:
        return "не указано"
    if " или " in lowered or "/" in lowered or " либо " in lowered:
        return "не указано"
    return text


def normalize_lead_type(value: Any) -> LeadType:
    text = _text(value, default="").lower()
    if any(marker in text for marker in ("нецелев", "не целев", "не наш", "не относится", "не профиль")):
        return "нецелевой"
    if "целев" in text or text in {"target", "да", "лид"}:
        return "целевой"
    return "неясно"


def normalize_niche(value: Any) -> Niche:
    text = _text(value, default="").lower()
    exact = {
        "beauty": "beauty",
        "fitness": "fitness",
        "edtech": "edtech",
        "ecommerce": "ecommerce",
        "e-commerce": "ecommerce",
        "realestate": "realestate",
        "real estate": "realestate",
        "другая": "другая",
        "другое": "другая",
        "не ясно": "не ясно",
        "неясно": "не ясно",
        "не указано": "не ясно",
    }
    if text in exact:
        return exact[text]
    groups = [
        ("beauty", ("beauty", "салон", "красот", "барбер", "космет", "ногт", "spa", "спа", "массаж", "парикмах")),
        ("fitness", ("fitness", "фитнес", "йог", "танц", "трениров", "спортзал", "кроссфит", "пилатес")),
        ("edtech", ("edtech", "онлайн-школ", "образова", "школ", "курс", "обучен", "репетитор", "академи", "универс")),
        ("ecommerce", ("ecommerce", "e-commerce", "интернет-магазин", "магазин", "маркетплейс", "доставк", "торговл", "продаж")),
        ("realestate", ("realestate", "недвижим", "риелтор", "риэлтор", "аренд", "застройщик", "квартир")),
        ("другая", ("другая", "другое", "иная", "иное")),
    ]
    for niche, markers in groups:
        if any(marker in text for marker in markers):
            return niche
    return "не ясно"


def normalize_product(value: Any, niche: Niche) -> Product:
    text = _text(value, default="").lower()
    if "не наш" in text or "не профиль" in text:
        return "Не наш профиль"
    if "не ясн" in text or "неясн" in text or "не указ" in text or not text:
        return "Не ясно"
    if "пакет" in text and "аудит" in text:
        return "Пакет + аудит сайта"
    if ("аудит" in text or "проверк" in text) and "сайт" in text:
        return "Аудит сайта"
    if "пакет" in text:
        if niche in {"beauty", "fitness", "edtech", "ecommerce", "realestate"}:
            return f"Пакет для {niche}"  # type: ignore[return-value]
        return "Не ясно"
    exact = {
        "пакет для beauty": "Пакет для beauty",
        "пакет для fitness": "Пакет для fitness",
        "пакет для edtech": "Пакет для edtech",
        "пакет для ecommerce": "Пакет для ecommerce",
        "пакет для realestate": "Пакет для realestate",
        "аудит сайта": "Аудит сайта",
        "пакет + аудит сайта": "Пакет + аудит сайта",
        "не наш профиль": "Не наш профиль",
        "не ясно": "Не ясно",
    }
    if text in exact:
        return exact[text]  # type: ignore[return-value]
    return "Не ясно"


def normalize_urgency(value: Any) -> Urgency:
    text = _text(value, default="").lower()
    if any(marker in text for marker in ("не сроч", "несроч", "обыч", "normal")):
        return "обычная"
    if any(marker in text for marker in ("высок", "сроч", "немедл", "high", "горит", "дедлайн")):
        return "высокая"
    return "обычная"


def normalize_needs_human(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = _text(value, default="").lower()
    if text in {"да", "true", "1", "yes", "нужен", "нужна"}:
        return True
    if text in {"нет", "false", "0", "no", "не нужен", "не нужна"}:
        return False
    return False


def normalize_confidence(value: Any) -> Confidence:
    text = _text(value, default="").lower()
    if "low" in text or "низк" in text:
        return "low"
    if "high" in text or "высок" in text:
        return "high"
    if "medium" in text or "средн" in text:
        return "medium"
    return "medium"


def normalize_category(value: Any, lead_type: LeadType, product: Product) -> Category:
    """Категория запроса (классификация Татьяны, согласована 22.11.2026).

    Если модель не вернула категорию или вернула незнакомую - восстанавливаем
    из квалификации лида и продукта.
    """
    text = _text(value, default="").lower()
    if "регистрац" in text and ("ркн" in text or "роскомнадзор" in text or "реестр" in text):
        return "регистрация_ркн"
    if "аудит_сайта" in text or "аудит сайта" in text:
        return "аудит_сайта"
    if "разработка_документов" in text or "документ" in text:
        return "разработка_документов"
    if "консульт" in text:
        return "консультация"
    if text in {"другое", "не_по_профилю", "не по профилю", "нецелевой", "не_ясно", "не ясно", "неясно"}:
        return "другое"
    if "аудит" in text or ("проверк" in text and "сайт" in text):
        return "аудит_сайта"
    if lead_type == "нецелевой":
        return "другое"
    if product in {"Аудит сайта", "Пакет + аудит сайта"}:
        return "аудит_сайта"
    if product.startswith("Пакет для"):
        return "разработка_документов"
    if lead_type == "неясно":
        return "другое"
    return "консультация"


def normalize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    lead_type = normalize_lead_type(payload.get("lead_type"))
    niche = normalize_niche(payload.get("niche"))
    product = normalize_product(payload.get("product"), niche)
    if lead_type != "нецелевой" and product == "Не наш профиль":
        product = "Не ясно"
    key_data_raw = payload.get("key_data")
    if not isinstance(key_data_raw, dict):
        key_data_raw = {}
    raw_channels = key_data_raw.get("data_channels")
    if isinstance(raw_channels, str):
        raw_channels = raw_channels.replace(",", ";")
    key_data = {
        "client_type": _client_type(key_data_raw.get("client_type")),
        "has_website": _yes_no(key_data_raw.get("has_website")),
        "employees": _employees(key_data_raw.get("employees")),
        "data_channels": _channels(raw_channels),
    }
    needs_human = normalize_needs_human(payload.get("needs_human"))
    human_reason = _text(payload.get("human_reason"))
    if not needs_human:
        human_reason = "не требуется"
    elif human_reason in {"", "не указано", "нет", "не требуется"}:
        human_reason = "Требуется проверка специалистом"
    return {
        "company": _text(payload.get("company")),
        "summary": _text(payload.get("summary")),
        "category": normalize_category(payload.get("category"), lead_type, product),
        "lead_type": lead_type,
        "niche": niche,
        "product": product,
        "key_data": key_data,
        "missing_data": _list(payload.get("missing_data")),
        "urgency": normalize_urgency(payload.get("urgency")),
        "confidence": normalize_confidence(payload.get("confidence")),
        "next_step": _text(payload.get("next_step")),
        "reply_draft": _text(payload.get("reply_draft")),
        "needs_human": needs_human,
        "human_reason": human_reason,
    }


def build_result(payload: dict[str, Any]) -> LeadResult:
    return LeadResult.model_validate(normalize_payload(payload))
