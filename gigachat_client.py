import logging
import os
import ssl
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

logger = logging.getLogger(__name__)


class GigaChatError(Exception):
    def __init__(self, user_message: str, details: str = "") -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.details = details


class ConfigError(GigaChatError):
    pass


class AuthError(GigaChatError):
    pass


class ApiError(GigaChatError):
    pass


class SchemaError(ApiError):
    pass


@dataclass(frozen=True)
class Settings:
    credentials: str
    scope: str
    model: str
    fallback_model: str
    auth_url: str
    api_url: str
    ca_bundle: Path | None
    timeout: float
    max_tokens: int
    temperature: float

    @classmethod
    def from_env(cls) -> "Settings":
        credentials = os.getenv("GIGACHAT_CREDENTIALS", "").strip()
        if credentials.lower().startswith("basic "):
            credentials = credentials[6:].strip()

        ca_raw = os.getenv("GIGACHAT_CA_BUNDLE", "certs/ca_bundle.pem").strip()
        ca_bundle = None
        if ca_raw:
            path = Path(ca_raw)
            ca_bundle = path if path.is_absolute() else BASE_DIR / path

        try:
            timeout = float(os.getenv("GIGACHAT_TIMEOUT", "60"))
        except ValueError:
            timeout = 60.0
        try:
            max_tokens = int(os.getenv("GIGACHAT_MAX_TOKENS", "2000"))
        except ValueError:
            max_tokens = 2000
        try:
            temperature = float(os.getenv("GIGACHAT_TEMPERATURE", "0.1"))
        except ValueError:
            temperature = 0.1
        temperature = min(max(temperature, 0.0), 1.0)

        return cls(
            credentials=credentials,
            scope=os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS").strip() or "GIGACHAT_API_PERS",
            model=os.getenv("GIGACHAT_MODEL", "GigaChat-2").strip() or "GigaChat-2",
            fallback_model=os.getenv("GIGACHAT_FALLBACK_MODEL", "GigaChat-2-Pro").strip(),
            auth_url=os.getenv(
                "GIGACHAT_AUTH_URL",
                "https://ngw.devices.sberbank.ru:9443/api/v2/oauth",
            ).strip(),
            api_url=os.getenv("GIGACHAT_API_URL", "https://api.giga.chat/v1").strip().rstrip("/"),
            ca_bundle=ca_bundle,
            timeout=timeout,
            max_tokens=max_tokens,
            temperature=temperature,
        )


@dataclass
class ChatResponse:
    content: str
    model: str
    usage: dict[str, Any]


def is_configured() -> bool:
    return bool(Settings.from_env().credentials)


def configuration_hint() -> str:
    return (
        "Не настроен доступ к GigaChat. Откройте файл .env в папке проекта и заполните "
        "GIGACHAT_CREDENTIALS ключом авторизации из личного кабинета Studio. "
        "Пошаговая инструкция — в README.md."
    )


def _short_body(response: httpx.Response) -> str:
    try:
        body = response.text
    except Exception:
        body = ""
    body = " ".join(body.split())
    return body[:300]


def _transport_error(exc: Exception, timeout: float) -> GigaChatError:
    text = str(exc).lower()
    if isinstance(exc, (httpx.ConnectTimeout, httpx.ReadTimeout, httpx.WriteTimeout, httpx.PoolTimeout)):
        return GigaChatError(
            f"GigaChat не ответил за {int(timeout)} секунд. Попробуйте ещё раз.",
            "timeout",
        )
    if isinstance(exc, ssl.SSLError) or "certificate" in text or "ssl" in text:
        return GigaChatError(
            "Не удалось проверить сертификат GigaChat. Выполните шаг с сертификатом "
            "Минцифры из README: bash scripts/setup_cert.sh",
            "certificate verify failed",
        )
    if isinstance(exc, httpx.ConnectError):
        return GigaChatError(
            "Не удалось соединиться с GigaChat. Проверьте интернет и повторите попытку.",
            "connect error",
        )
    return GigaChatError(
        "Не удалось связаться с GigaChat. Попробуйте ещё раз.",
        type(exc).__name__,
    )


class GigaChatClient:
    def __init__(self, settings: Settings) -> None:
        if not settings.credentials:
            raise ConfigError(configuration_hint())
        if settings.ca_bundle is not None and not settings.ca_bundle.exists():
            raise ConfigError(
                "Не найден файл сертификатов Минцифры. Выполните в папке проекта: "
                "bash scripts/setup_cert.sh",
                f"missing CA bundle: {settings.ca_bundle}",
            )
        self.settings = settings
        self._token: str | None = None
        self._expires_at: float = 0.0

    @property
    def _verify(self) -> Any:
        return str(self.settings.ca_bundle) if self.settings.ca_bundle else True

    def _client(self) -> httpx.Client:
        return httpx.Client(
            verify=self._verify,
            timeout=httpx.Timeout(self.settings.timeout, connect=min(20.0, self.settings.timeout)),
        )

    def get_token(self, force: bool = False) -> str:
        if not force and self._token and time.time() < self._expires_at - 60:
            return self._token

        headers = {
            "Authorization": f"Basic {self.settings.credentials}",
            "RqUID": str(uuid.uuid4()),
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }
        started = time.monotonic()
        try:
            with self._client() as client:
                response = client.post(
                    self.settings.auth_url,
                    headers=headers,
                    data={"scope": self.settings.scope},
                )
        except Exception as exc:
            raise _transport_error(exc, self.settings.timeout) from exc

        duration = time.monotonic() - started
        if response.status_code in {400, 401, 403}:
            logger.warning("GigaChat auth failed status=%s duration=%.2fs", response.status_code, duration)
            raise AuthError(
                "GigaChat отклонил ключ авторизации. Проверьте, что ключ скопирован полностью, "
                "не истёк и относится к выбранному scope.",
                f"HTTP {response.status_code}: {_short_body(response)}",
            )
        if response.status_code >= 400:
            logger.warning("GigaChat auth error status=%s duration=%.2fs", response.status_code, duration)
            raise ApiError(
                "GigaChat временно не принял запрос авторизации. Попробуйте ещё раз.",
                f"HTTP {response.status_code}: {_short_body(response)}",
            )

        try:
            payload = response.json()
            token = payload["access_token"]
        except Exception as exc:
            raise ApiError(
                "GigaChat вернул неожиданный ответ при авторизации. Попробуйте ещё раз.",
                "invalid token response",
            ) from exc

        expires_raw = payload.get("expires_at")
        if isinstance(expires_raw, (int, float)) and expires_raw > 0:
            expires_at = float(expires_raw)
            if expires_at > 10_000_000_000:
                expires_at = expires_at / 1000
        else:
            expires_at = time.time() + 1500

        self._token = str(token)
        self._expires_at = expires_at
        logger.info(
            "GigaChat token received scope=%s duration=%.2fs expires_in=%ds",
            self.settings.scope,
            duration,
            max(0, int(expires_at - time.time())),
        )
        return self._token

    def _post_chat(self, payload: dict[str, Any], model: str) -> httpx.Response:
        token = self.get_token()
        body = dict(payload)
        body["model"] = model
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        with self._client() as client:
            return client.post(f"{self.settings.api_url}/chat/completions", headers=headers, json=body)

    def chat(self, messages: list[dict[str, str]], response_format: dict[str, Any] | None = None) -> ChatResponse:
        payload: dict[str, Any] = {
            "messages": messages,
            "temperature": self.settings.temperature,
            "max_tokens": self.settings.max_tokens,
            "stream": False,
        }
        if response_format is not None:
            payload["response_format"] = response_format

        models = [self.settings.model]
        if self.settings.fallback_model and self.settings.fallback_model not in models:
            models.append(self.settings.fallback_model)

        last_error: ApiError | None = None
        for model in models:
            for attempt in range(2):
                started = time.monotonic()
                try:
                    response = self._post_chat(payload, model)
                except Exception as exc:
                    raise _transport_error(exc, self.settings.timeout) from exc
                duration = time.monotonic() - started

                if response.status_code == 401 and attempt == 0:
                    logger.info("GigaChat token rejected, refreshing")
                    self.get_token(force=True)
                    continue

                if response.status_code in {429, 500, 502, 503, 504} and attempt == 0:
                    logger.warning(
                        "GigaChat temporary error model=%s status=%s, retrying",
                        model,
                        response.status_code,
                    )
                    time.sleep(1.5)
                    continue

                if (
                    response.status_code == 400
                    and response_format is not None
                    and "response_format" in _short_body(response).lower()
                ):
                    logger.warning("GigaChat rejected JSON schema model=%s", model)
                    raise SchemaError(
                        "GigaChat не принял JSON-схему ответа. Приложение попробует другой режим.",
                        f"HTTP {response.status_code}: {_short_body(response)}",
                    )

                if response.status_code in {404, 422}:
                    body_text = _short_body(response).lower()
                    if "model" in body_text and "response_format" not in body_text:
                        logger.warning("GigaChat model unavailable model=%s status=%s", model, response.status_code)
                        last_error = ApiError(
                            f"Модель {model} недоступна для вашего доступа. Укажите другую модель "
                            "в .env (например, GigaChat-2) и перезапустите приложение.",
                            f"HTTP {response.status_code}: {_short_body(response)}",
                        )
                        break
                    if response.status_code == 422 and response_format is not None:
                        logger.warning("GigaChat rejected JSON schema model=%s", model)
                        raise SchemaError(
                            "GigaChat не принял JSON-схему ответа. Приложение попробует другой режим.",
                            f"HTTP {response.status_code}: {_short_body(response)}",
                        )
                    raise ApiError(
                        "GigaChat отклонил структуру запроса. Попробуйте ещё раз; если ошибка "
                        "повторится, проверьте настройки модели и scope.",
                        f"HTTP {response.status_code}: {_short_body(response)}",
                    )

                if response.status_code >= 400:
                    logger.warning(
                        "GigaChat chat error model=%s status=%s duration=%.2fs",
                        model,
                        response.status_code,
                        duration,
                    )
                    message = "GigaChat вернул ошибку. Попробуйте ещё раз."
                    if response.status_code == 403:
                        message = (
                            "У ключа нет доступа к этой модели или версии API. Проверьте scope "
                            "в .env и тариф GigaChat."
                        )
                    raise ApiError(message, f"HTTP {response.status_code}: {_short_body(response)}")

                try:
                    data = response.json()
                    message_obj = data["choices"][0]["message"]
                    content = message_obj.get("content", "")
                    if isinstance(content, list):
                        content = "".join(
                            part.get("text", "") for part in content if isinstance(part, dict)
                        )
                    usage = data.get("usage") or {}
                    model_used = data.get("model") or model
                except Exception as exc:
                    raise ApiError(
                        "GigaChat вернул ответ в неожиданном формате. Попробуйте ещё раз.",
                        "invalid chat response",
                    ) from exc

                logger.info(
                    "GigaChat chat ok model=%s duration=%.2fs tokens=%s",
                    model_used,
                    duration,
                    usage.get("total_tokens", "n/a"),
                )
                return ChatResponse(content=str(content), model=str(model_used), usage=usage)

        if last_error is not None:
            raise last_error
        raise ApiError("GigaChat не смог обработать запрос. Попробуйте ещё раз.")

    def list_models(self) -> list[str]:
        token = self.get_token()
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        try:
            with self._client() as client:
                response = client.get(f"{self.settings.api_url}/models", headers=headers)
        except Exception as exc:
            raise _transport_error(exc, self.settings.timeout) from exc
        if response.status_code >= 400:
            raise ApiError(
                "Не удалось получить список моделей GigaChat.",
                f"HTTP {response.status_code}: {_short_body(response)}",
            )
        try:
            payload = response.json()
            return [str(item["id"]) for item in payload.get("data", [])]
        except Exception as exc:
            raise ApiError(
                "GigaChat вернул список моделей в неожиданном формате.",
                "invalid models response",
            ) from exc


_client: GigaChatClient | None = None
_client_lock = threading.Lock()


def get_client() -> GigaChatClient:
    global _client
    with _client_lock:
        if _client is None:
            _client = GigaChatClient(Settings.from_env())
        return _client
