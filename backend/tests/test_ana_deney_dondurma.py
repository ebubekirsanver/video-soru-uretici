# Ana deney istemi ve ayarları 2026-11-10'da donduruldu (Pilot 2 kararı, Hafta-3 geri bildirimi). Bu test kırılırsa istemi değiştirmeden önce danışmanla konuş; değişiklik yeni bir sürümle yapılır, bu dosyalar değiştirilmez.
"""Ana deney istemlerinin ve ayarlarının dondurulduğunu denetler (git etiketi istem-v3-ana-deney).

Özetler satır sonları LF'ye çevrilerek hesaplanır: Windows'ta git dosyaları CRLF
ile çıkarabiliyor; istem dosyaları da Python'da satır sonları çevrilerek okunuyor.
Böylece özet, depodaki içerikle (c0c68cd) aynıdır ve bilgisayardan bilgisayara değişmez.
"""

import inspect

import pytest

from app.config import Settings
# Dondurulmuş özetler ve ayarlar tek yerde (app/frozen.py); experiment/ana_deney.py de aynı sabiti kullanır
from app.frozen import FROZEN_PROMPT_SHA256 as FROZEN_SHA256
from app.frozen import normalized_sha256
from app.schemas import QuestionsRequest
from app.services.chunking import CHUNKING_VERSION
from app.services.llm import OpenAIClient, get_llm
from app.services.similarity import SIMILARITY_THRESHOLD
from app.services.topic_questions import PROMPT_FILES, PROMPT_VERSION_V3, generate_topic_questions
from app.services.topics import PROMPT_VERSION as TOPICS_PROMPT_VERSION


@pytest.mark.parametrize("name", sorted(FROZEN_SHA256))
def test_frozen_prompt_files_unchanged(name):
    assert normalized_sha256(name) == FROZEN_SHA256[name]


def test_frozen_prompt_versions():
    assert PROMPT_FILES[PROMPT_VERSION_V3] == ("questions_v3_system.txt", "questions_v3_user.txt")
    assert TOPICS_PROMPT_VERSION == "topics-v1"


def test_default_prompt_version_is_v3():
    assert QuestionsRequest.model_fields["prompt_version"].default == "questions-v3"
    assert inspect.signature(generate_topic_questions).parameters["prompt_version"].default == "questions-v3"


def test_model_and_temperature():
    # Varsayılan değer kodda; .env ile değiştirilebildiği için ortamdan değil alanın kendisinden okunur
    assert Settings.model_fields["openai_model"].default == "gpt-4o-mini"
    assert inspect.signature(OpenAIClient.__init__).parameters["temperature"].default == 0.2
    assert get_llm().temperature == 0.2  # get_llm sıcaklığı değiştirmiyor


def test_retrieval_settings():
    assert QuestionsRequest.model_fields["k"].default == 5
    assert inspect.signature(generate_topic_questions).parameters["k"].default == 5
    assert CHUNKING_VERSION == "fixed-150-30"
    assert Settings.model_fields["embedding_model"].default == "BAAI/bge-m3"


def test_output_limit_and_similarity_threshold():
    assert Settings.model_fields["question_max_tokens"].default == 1000
    assert SIMILARITY_THRESHOLD == 0.80
