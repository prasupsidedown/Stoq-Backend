"""Pilihan provider LLM. Groq dan DeepSeek sama-sama memakai format API OpenAI."""

from typing import Any

from app.core.config import get_settings
from app.core.errors import AppError

PROVIDERS: dict[str, dict[str, Any]] = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "model": "openai/gpt-oss-120b",
    },
    "deepseek": {
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-flash",
        # ChatOpenAI tidak mengirim balik reasoning_content, jadi mode thinking dimatikan.
        "extra_body": {"thinking": {"type": "disabled"}},
    },
}


def get_llm():
    # Diimpor di sini supaya API tetap cepat menyala saat agent tidak dipakai.
    from langchain_openai import ChatOpenAI

    settings = get_settings()
    provider = PROVIDERS[settings.llm_provider]
    key = {"groq": settings.groq_api_key, "deepseek": settings.deepseek_api_key}
    if not key[settings.llm_provider]:
        raise AppError(503, "LLM_NOT_CONFIGURED", "API key LLM belum diisi di server.")
    return ChatOpenAI(
        model=settings.llm_model or provider["model"],
        base_url=provider["base_url"],
        api_key=key[settings.llm_provider],
        extra_body=provider.get("extra_body"),
        temperature=0,
        timeout=30,
        max_retries=3,
    )
