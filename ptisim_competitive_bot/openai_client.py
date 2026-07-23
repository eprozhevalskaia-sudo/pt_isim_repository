from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from .catalog import Catalog
from .config import get_env, load_dotenv
from .prompt_builder import (
    build_competitive_prompt,
    build_news_prompt,
    load_system_prompt,
)


OPENAI_RESPONSES_ENDPOINT = "https://api.openai.com/v1/responses"
DEFAULT_OPENAI_MODEL = "gpt-5.4-mini"
MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\((?:https?://|www\.)[^)\s]+[^)]*\)")
BARE_URL_RE = re.compile(r"(?:https?://|www\.)\S+")
WEB_CITATION_RE = re.compile(r"【[^】]*(?:source|cite|search|turn)[^】]*】", re.IGNORECASE)


@dataclass(frozen=True)
class OpenAIResponse:
    text: str
    raw: dict


def _read_openai_config(model: str | None = None) -> tuple[str, str]:
    load_dotenv()
    api_key = get_env("OPENAI_API_KEY")
    resolved_model = model or get_env("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL
    if not api_key:
        raise RuntimeError("Set OPENAI_API_KEY in .env first.")
    return api_key, resolved_model


def _extract_text(payload: dict) -> str:
    output_text = payload.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text.strip()

    text_blocks: list[str] = []
    for item in payload.get("output", []):
        for content in item.get("content", []):
            if content.get("type") in {"output_text", "text"} and isinstance(content.get("text"), str):
                text_blocks.append(content["text"])
    return "\n".join(block.strip() for block in text_blocks if block.strip()).strip()


def _remove_urls(text: str) -> str:
    text = MARKDOWN_LINK_RE.sub(r"\1", text)
    text = WEB_CITATION_RE.sub("", text)
    text = BARE_URL_RE.sub("", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return text.strip()


def openai_generate(
    prompt: str,
    *,
    model: str | None = None,
    instructions: str | None = None,
    use_web_search: bool = False,
    require_web_search: bool = False,
    search_context_size: str = "low",
    temperature: float = 0.2,
    max_output_tokens: int = 2500,
    remove_urls: bool = False,
) -> OpenAIResponse:
    api_key, resolved_model = _read_openai_config(model)
    payload: dict = {
        "model": resolved_model,
        "input": prompt,
        "temperature": temperature,
        "max_output_tokens": max_output_tokens,
    }
    if instructions:
        payload["instructions"] = instructions
    if use_web_search:
        payload["tools"] = [{"type": "web_search", "search_context_size": search_context_size}]
        if require_web_search:
            payload["tool_choice"] = "required"

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        OPENAI_RESPONSES_ENDPOINT,
        data=data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "PTISIMCompetitiveBot/0.1 (+openai)",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            response_payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"OpenAI API error {exc.code}: {body}") from exc

    text = _extract_text(response_payload)
    if not text:
        text = json.dumps(response_payload, ensure_ascii=False, indent=2)[:3000]
    if remove_urls:
        text = _remove_urls(text)
    return OpenAIResponse(text=text, raw=response_payload)


def openai_competitive_brief(
    catalog: Catalog,
    *,
    topic: str | None = None,
    model: str | None = None,
) -> OpenAIResponse:
    return openai_generate(
        build_competitive_prompt(catalog, topic=topic),
        model=model,
        temperature=0.2,
        max_output_tokens=3000,
        instructions=load_system_prompt("competitive_system.md"),
    )


def openai_news_brief(
    catalog: Catalog,
    *,
    days: int = 7,
    topic: str | None = None,
    model: str | None = None,
) -> OpenAIResponse:
    load_dotenv()
    resolved_model = model or get_env("OPENAI_WEB_MODEL") or get_env("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL
    return openai_generate(
        build_news_prompt(catalog, days=days, topic=topic),
        model=resolved_model,
        use_web_search=True,
        require_web_search=True,
        search_context_size="medium",
        temperature=0.2,
        max_output_tokens=16000,
        instructions=load_system_prompt("weekly_news_system.md"),
    )
