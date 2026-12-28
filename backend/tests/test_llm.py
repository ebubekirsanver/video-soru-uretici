import json
from types import SimpleNamespace

import httpx
import pytest
from openai import OpenAI, OpenAIError

from app.services.llm import LLMError, LLMNotConfigured, LLMTruncated, OpenAIClient, last_usage, reset_usage


class FakeCompletions:
    """OpenAI `chat.completions` taklidi; gerçek ağ çağrısı yapmaz."""

    def __init__(self, content="yanıt", error=None, finish_reason="stop", usage=None):
        self.content, self.error, self.calls = content, error, []
        self.finish_reason, self.usage = finish_reason, usage

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        message = SimpleNamespace(content=self.content)
        choice = SimpleNamespace(message=message, finish_reason=self.finish_reason)
        return SimpleNamespace(choices=[choice], usage=self.usage)


def make_client(completions):
    return SimpleNamespace(chat=SimpleNamespace(completions=completions))


def test_complete_sends_model_and_messages():
    completions = FakeCompletions(content="merhaba")
    llm = OpenAIClient(api_key="test", model="gpt-4o-mini", client=make_client(completions))

    assert llm.complete("sistem", "kullanıcı") == "merhaba"
    call = completions.calls[0]
    assert call["model"] == "gpt-4o-mini"
    assert call["messages"] == [
        {"role": "system", "content": "sistem"},
        {"role": "user", "content": "kullanıcı"},
    ]
    assert "response_format" not in call


def test_complete_json_mode():
    completions = FakeCompletions(content="{}")
    llm = OpenAIClient(api_key="test", model="m", client=make_client(completions))
    llm.complete("s", "u", json_mode=True)
    assert completions.calls[0]["response_format"] == {"type": "json_object"}


def test_missing_api_key_raises():
    llm = OpenAIClient(api_key="", model="m")
    with pytest.raises(LLMNotConfigured):
        llm.complete("s", "u")


def test_api_error_wrapped():
    completions = FakeCompletions(error=OpenAIError("bağlantı hatası"))
    llm = OpenAIClient(api_key="test", model="m", client=make_client(completions))
    with pytest.raises(LLMError, match="bağlantı hatası"):
        llm.complete("s", "u")


def test_empty_response_raises():
    completions = FakeCompletions(content=None)
    llm = OpenAIClient(api_key="test", model="m", client=make_client(completions))
    with pytest.raises(LLMError):
        llm.complete("s", "u")


def test_max_tokens_sent_only_when_given():
    completions = FakeCompletions()
    llm = OpenAIClient(api_key="test", model="m", client=make_client(completions))
    llm.complete("s", "u")
    llm.complete("s", "u", max_tokens=1000)
    assert "max_tokens" not in completions.calls[0]
    assert completions.calls[1]["max_tokens"] == 1000


def test_length_finish_with_limit_raises_truncated_and_keeps_usage():
    usage = SimpleNamespace(prompt_tokens=10, completion_tokens=1000, total_tokens=1010)
    completions = FakeCompletions(content='{"questions": [', finish_reason="length", usage=usage)
    llm = OpenAIClient(api_key="test", model="m", client=make_client(completions))
    reset_usage()
    with pytest.raises(LLMTruncated):
        llm.complete("s", "u", json_mode=True, max_tokens=1000)
    assert last_usage()["completion_tokens"] == 1000  # kesilen yanıtın maliyeti de ölçülür


def test_length_finish_without_limit_keeps_old_behavior():
    completions = FakeCompletions(content="kesik", finish_reason="length")
    llm = OpenAIClient(api_key="test", model="m", client=make_client(completions))
    assert llm.complete("s", "u") == "kesik"


# --- İstek gövdesi (gerçek OpenAI istemcisi, sahte taşıma katmanı) --------------------------


def sent_body(*, json_mode=True, max_tokens=1000, **options) -> bytes:
    bodies = []

    def handler(request):
        bodies.append(request.content)
        message = {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "{}"}}
        return httpx.Response(200, json={"id": "x", "object": "chat.completion", "created": 1, "model": "m", "choices": [message]})

    client = OpenAI(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    OpenAIClient(api_key="test", client=client, **options).complete("sıs", "kul", json_mode=json_mode, max_tokens=max_tokens)
    (body,) = bodies
    return body


def test_gpt_4o_mini_request_is_byte_for_byte_unchanged():
    """Beklenen baytlar, özetin ayrı modeli eklenmeden önceki kodla alındı (ana deney bu isteği kullanır)."""
    start = '{"model":"gpt-4o-mini","messages":[{"role":"system","content":"sıs"},{"role":"user","content":"kul"}],'
    assert sent_body(model="gpt-4o-mini") == (start + '"max_tokens":1000,"response_format":{"type":"json_object"},"temperature":0.2}').encode()
    assert sent_body(model="gpt-4o-mini", json_mode=False, max_tokens=None) == (start + '"temperature":0.2}').encode()


@pytest.mark.parametrize("effort, temperature", [("none", {"temperature": 0.2}), ("low", {}), ("medium", {}), ("max", {})])
def test_reasoning_model_request(effort, temperature):
    body = json.loads(sent_body(model="gpt-6-luna", reasoning_effort=effort))
    messages = body.pop("messages")
    assert len(messages) == 2 and body == {
        "model": "gpt-6-luna", "reasoning_effort": effort, "max_completion_tokens": 1000, "response_format": {"type": "json_object"}} | temperature


def test_reasoning_tokens_are_recorded_even_when_truncated():
    usage = SimpleNamespace(prompt_tokens=10, completion_tokens=900, total_tokens=910, completion_tokens_details=SimpleNamespace(reasoning_tokens=900))
    completions = FakeCompletions(content="", finish_reason="length", usage=usage)  # sınırın tamamı akıl yürütmeye gitti
    llm = OpenAIClient(api_key="test", model="gpt-6-luna", client=make_client(completions), reasoning_effort="medium")
    with pytest.raises(LLMTruncated):
        llm.complete("s", "u", max_tokens=900)
    assert last_usage()["reasoning_tokens"] == 900
