"""LLM soyut katmanı.

Uygulamanın geri kalanı yalnızca `LLMClient` arayüzünü tanır. Sağlayıcı
değişirse (başka bir model ya da yerel LLM) yeni bir sınıf yazıp `get_llm`
içinde onu döndürmek yeterlidir.
"""

from contextvars import ContextVar
from typing import Protocol

from openai import OpenAI, OpenAIError

from app.config import get_settings


class LLMError(Exception):
    """LLM çağrısı başarısız oldu ya da yanıt kullanılamaz."""


class LLMCallError(LLMError):
    """OpenAI çağrısı yanıt alınamadan başarısız oldu (bağlantı, zaman aşımı, 429, 5xx, 4xx).

    Ana deney protokolüne göre bağlantı, zaman aşımı, 429 ve 5xx teknik hatadır; video-koşul
    isteği betik düzeyinde yeniden denenebilir (experiment/ana_deney.py).
    """


class LLMContentError(LLMError):
    """Model yanıt döndürdü ama içerik kullanılamıyor (boş metin, JSON değil, beklenen liste yok).

    Konu tabanlı soru üretiminde yalnızca o konu "invalid" sayılır (ana deney protokolü,
    "Yeniden üretim kuralı"); diğer yollarda LLMError gibi davranır.
    """


class LLMNotConfigured(LLMError):
    """LLM için gerekli ayar (örneğin API anahtarı) tanımlı değil."""


class LLMTruncated(LLMError):
    """Yanıt `max_tokens` sınırına takılıp kesildi (finish_reason = "length")."""


# Son model çağrısının token bilgisi (Aşama 14). İstemcide değil, isteğin
# bağlamında tutulur: istemci istekler arasında paylaşılsa bile aynı anda gelen
# iki istek birbirinin bilgisini görmez. Okuyan: services/metrics.py
TOKEN_FIELDS = ("prompt_tokens", "completion_tokens", "total_tokens")
_last_usage: ContextVar[dict | None] = ContextVar("last_llm_usage", default=None)


# Son yanıtın bildirdiği model sürümü (response.model, ör. "gpt-4o-mini-2024-07-18") ve sunucu
# yapılandırmasının parmak izi. İstenen model adı takma addır; hangi sürümün yanıt verdiğini bunlar gösterir.
RESPONSE_FIELDS = ("response_model", "system_fingerprint")
_last_response: ContextVar[dict | None] = ContextVar("last_llm_response", default=None)


def reset_usage() -> None:
    """Token ve model sürümü bilgisini siler: bir çağrının değeri sonrakine sızmasın."""
    _last_usage.set(None)
    _last_response.set(None)


def last_response_info() -> dict:
    """Bu bağlamdaki son yanıtın model sürümü ve parmak izi; yanıt gelmediyse ya da bildirilmediyse None."""
    return _last_response.get() or dict.fromkeys(RESPONSE_FIELDS)


def _record_response(response) -> None:
    values = (getattr(response, "model", None), getattr(response, "system_fingerprint", None))
    _last_response.set({k: v if isinstance(v, str) else None for k, v in zip(RESPONSE_FIELDS, values)})


def last_usage() -> dict | None:
    """Bu bağlamdaki son çağrının token sayıları; yanıtta `usage` yoksa None."""
    return _last_usage.get()


def _record_usage(usage) -> None:
    if usage is None:
        return _last_usage.set(None)
    details = getattr(usage, "completion_tokens_details", None)
    # Akıl yürütme tokenları completion_tokens'ın içindedir ve çıktı fiyatından ücretlenir
    reasoning = getattr(details, "reasoning_tokens", None)
    _last_usage.set({k: getattr(usage, k, None) for k in TOKEN_FIELDS} | {"reasoning_tokens": reasoning})


class LLMClient(Protocol):
    model: str

    def complete(self, system: str, user: str, json_mode: bool = False, max_tokens: int | None = None) -> str:
        """Sistem ve kullanıcı mesajını gönderir, modelin metin yanıtını döndürür.

        `max_tokens` verilirse yanıt bu sınırda kesilir ve LLMTruncated fırlatılır.
        """
        ...


class OpenAIClient:
    """`LLMClient` arayüzünün OpenAI uygulaması (varsayılan: GPT-4o-mini).

    `reasoning_effort` verilmezse istek gövdesi eskisiyle bayt bayt aynıdır (ana deney bunu kullanır). Verilirse yeni
    modellerin kuralları geçerlidir: `max_tokens` yerine `max_completion_tokens` gider, `temperature` yalnızca
    "none" iken gönderilir. "none" değerini her model kabul etmez (ör. gpt-6.2-sol reddeder).
    """

    def __init__(self, api_key: str, model: str, temperature: float = 0.2, client=None, reasoning_effort: str | None = None):
        self.model = model
        self.temperature = temperature
        self.reasoning_effort = reasoning_effort
        self._api_key = api_key
        # Testlerde sahte istemci verilir; gerçek istemci ilk çağrıda kurulur
        self._client = client

    def _get_client(self):
        if self._client is None:
            if not self._api_key:
                raise LLMNotConfigured("OPENAI_API_KEY tanımlı değil (.env dosyasını kontrol et).")
            self._client = OpenAI(api_key=self._api_key)
        return self._client

    def complete(self, system: str, user: str, json_mode: bool = False, max_tokens: int | None = None) -> str:
        client = self._get_client()
        _last_response.set(None)  # yanıt gelmezse önceki çağrının sürümü kalmasın
        kwargs = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        if max_tokens is not None:
            kwargs["max_completion_tokens" if self.reasoning_effort else "max_tokens"] = max_tokens
        if self.reasoning_effort:
            kwargs["reasoning_effort"] = self.reasoning_effort
        if self.reasoning_effort in (None, "none"):
            kwargs["temperature"] = self.temperature
        try:
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                **kwargs,
            )
        except OpenAIError as exc:
            raise LLMCallError(f"OpenAI çağrısı başarısız: {exc}") from exc

        # Token sayıları ve model sürümü yalnızca ölçüm için saklanır; dönüş değeri yine metindir. İçerik
        # denetiminden önce yazılır: boş ya da kesilen yanıtın sürümü de kayda girer
        _record_response(response)
        _record_usage(getattr(response, "usage", None))
        # Sınır isteyen çağrılar kesilmeyi ayırt eder; diğer çağrıların davranışı değişmez
        if max_tokens is not None and getattr(response.choices[0], "finish_reason", None) == "length":
            raise LLMTruncated(f"LLM yanıtı {max_tokens} token sınırında kesildi.")
        content = response.choices[0].message.content
        if not content:
            raise LLMContentError("LLM boş yanıt döndürdü.")
        return content


def get_llm() -> LLMClient:
    """Ayarlara göre LLM istemcisini döndürür (FastAPI bağımlılığı olarak kullanılır)."""
    settings = get_settings()
    return OpenAIClient(api_key=settings.openai_api_key, model=settings.openai_model)


def get_summary_llm() -> LLMClient:
    """Yalnızca ayrıntılı özetin istemcisi (/api/videos); modeli ve akıl yürütme düzeyi ayrı ayarlardan gelir."""
    settings = get_settings()
    return OpenAIClient(
        api_key=settings.openai_api_key, model=settings.summary_model, reasoning_effort=settings.summary_reasoning_effort or None
    )
