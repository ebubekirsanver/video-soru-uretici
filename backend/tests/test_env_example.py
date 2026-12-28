"""Depoya giren .env.example gerçek anahtar taşımamalı. Hata iletileri dosyanın içeriğini göstermez."""

import re

import pytest

from app.config import BACKEND_DIR

EXAMPLE = BACKEND_DIR.parent / ".env.example"
PLACEHOLDER = re.compile(r"<.*>|\.{3}|x{3,}|your|buraya|yaz[ıi]n|de[ğg]i[şs]tir|change|api[-_ ]?key|anahtar", re.IGNORECASE)
KEY_ANYWHERE = re.compile(r"sk-[A-Za-z0-9_-]{20,}")


def key_problem(text: str) -> str | None:
    """Sorunun adı; değerin kendisi hiçbir zaman döndürülmez."""
    values = [v.strip().strip("\"'") for v in re.findall(r"^\s*(?:export\s+)?OPENAI_API_KEY[ \t]*=(.*)$", text, re.MULTILINE)]
    if not values:
        return "OPENAI_API_KEY satırı yok"
    if any(v.lower().startswith("sk-") for v in values) or KEY_ANYWHERE.search(text):
        return "sk- ile başlayan değer var"
    if any(v and not v.startswith("#") and not PLACEHOLDER.search(v) for v in values):
        return "değer boş ya da açık bir yer tutucu değil"
    return None


def test_env_example_has_no_real_key():
    problem = key_problem(EXAMPLE.read_text(encoding="utf-8"))
    if problem:
        pytest.fail(f".env.example: {problem}", pytrace=False)


@pytest.mark.parametrize("text, ok", [
    ("OPENAI_API_KEY=", True), ("OPENAI_API_KEY=\r\nX=1", True), ('OPENAI_API_KEY="buraya-yazin"', True), ("OPENAI_API_KEY=<anahtar>", True),
    ("OPENAI_API_KEY=sk-abc", False), ("OPENAI_API_KEY='sk-proj-x'", False), ("OPENAI_API_KEY=a8f3k29d", False), ("X=1", False),
    ("OPENAI_API_KEY=\n# sk-" + "a" * 24, False), ("OPENAI_API_KEY=\nOPENAI_API_KEY=a8f3k29d", False),
])
def test_key_check(text, ok):
    assert (key_problem(text) is None) is ok
