from dataclasses import dataclass

CONTACT_REQUIRED_MESSAGE = "Заполните хотя бы одно поле контакта и текст заявки"
UNKNOWN_VALUE = "не указано"


def _clean(value: str) -> str:
    text = (value or "").strip()
    return text or UNKNOWN_VALUE


@dataclass
class LeadContact:
    name: str = ""
    phone: str = ""
    email: str = ""

    @property
    def display_name(self) -> str:
        return _clean(self.name)

    @property
    def display_phone(self) -> str:
        return _clean(self.phone)

    @property
    def display_email(self) -> str:
        return _clean(self.email)

    def has_contact(self) -> bool:
        return bool(self.phone.strip() or self.email.strip())

    def summary_line(self) -> str:
        parts = [
            value
            for value in (self.name.strip(), self.phone.strip(), self.email.strip())
            if value
        ]
        return ", ".join(parts)


def validate_lead_input(text: str, phone: str, email: str) -> str | None:
    if not (text or "").strip():
        return CONTACT_REQUIRED_MESSAGE
    if not ((phone or "").strip() or (email or "").strip()):
        return CONTACT_REQUIRED_MESSAGE
    return None
