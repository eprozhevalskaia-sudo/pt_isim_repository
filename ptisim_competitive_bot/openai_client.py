from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime

from .catalog import Catalog
from .config import get_env, load_dotenv
from .prompt_builder import (
    build_competitive_prompt,
    build_news_candidate_prompt,
    build_news_prompt,
    build_news_report_prompt,
    build_report_period,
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


def _extract_json_object(text: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("No JSON object found in OpenAI response.")
    return json.loads(cleaned[start : end + 1])


def _parse_iso_date(value: object) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    match = re.search(r"\d{4}-\d{2}-\d{2}", value)
    if not match:
        return None
    try:
        return datetime.strptime(match.group(0), "%Y-%m-%d").date()
    except ValueError:
        return None


def _candidate_has_period_date(candidate: dict, period_start: date, period_end: date) -> bool:
    publication_date = _parse_iso_date(candidate.get("publication_date"))
    event_date = _parse_iso_date(candidate.get("event_date"))
    dates = [item for item in (publication_date, event_date) if item is not None]
    return any(period_start <= item <= period_end for item in dates)


def _filter_candidate_inventory(text: str, *, days: int) -> dict:
    period_start, period_end = build_report_period(days)
    parsed = _extract_json_object(text)
    raw_candidates = parsed.get("candidates", [])
    if not isinstance(raw_candidates, list):
        raw_candidates = []

    accepted: list[dict] = []
    rejected: list[dict] = []
    for candidate in raw_candidates:
        if not isinstance(candidate, dict):
            continue
        include_requested = bool(candidate.get("include_in_report"))
        is_in_period = _candidate_has_period_date(candidate, period_start, period_end)
        has_url = bool(candidate.get("source_url"))
        is_context = candidate.get("period_relevance") == "context_only"

        if include_requested and is_in_period and has_url and not is_context:
            candidate["period_relevance"] = "in_period"
            accepted.append(candidate)
        else:
            reason_parts = []
            if not include_requested:
                reason_parts.append("include_in_report=false")
            if not is_in_period:
                reason_parts.append("no date inside report period")
            if not has_url:
                reason_parts.append("missing source_url")
            if is_context:
                reason_parts.append("context_only")
            rejected.append(
                {
                    "title": candidate.get("title", ""),
                    "publication_date": candidate.get("publication_date"),
                    "event_date": candidate.get("event_date"),
                    "source_url": candidate.get("source_url", ""),
                    "reason": "; ".join(reason_parts) or "failed validation",
                }
            )

    return {
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "candidates": accepted,
        "tier1_checked_without_fresh_signals": parsed.get("tier1_checked_without_fresh_signals", []),
        "validation": {
            "raw_candidate_count": len(raw_candidates),
            "accepted_count": len(accepted),
            "rejected_count": len(rejected),
            "rejected_candidates": rejected[:20],
        },
    }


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
    candidate_response = openai_generate(
        build_news_candidate_prompt(catalog, days=days, topic=topic),
        model=resolved_model,
        use_web_search=True,
        require_web_search=True,
        search_context_size="high",
        temperature=0.2,
        max_output_tokens=12000,
        instructions=load_system_prompt("weekly_news_system.md"),
    )

    try:
        vetted_inventory = _filter_candidate_inventory(candidate_response.text, days=days)
    except Exception as exc:
        vetted_inventory = {
            "period_start": build_report_period(days)[0].isoformat(),
            "period_end": build_report_period(days)[1].isoformat(),
            "candidates": [],
            "tier1_checked_without_fresh_signals": [],
            "validation": {
                "raw_candidate_count": 0,
                "accepted_count": 0,
                "rejected_count": 0,
                "error": f"Не удалось разобрать предварительный реестр кандидатов: {exc}",
                "raw_text_preview": candidate_response.text[:2000],
            },
        }

    vetted_candidates = json.dumps(vetted_inventory, ensure_ascii=False, indent=2)
    report_response = openai_generate(
        build_news_report_prompt(
            catalog,
            days=days,
            topic=topic,
            vetted_candidates=vetted_candidates,
        ),
        model=resolved_model,
        use_web_search=False,
        temperature=0.2,
        max_output_tokens=16000,
        instructions=load_system_prompt("weekly_news_system.md"),
    )
    return OpenAIResponse(
        text=report_response.text,
        raw={
            "candidate_response": candidate_response.raw,
            "vetted_inventory": vetted_inventory,
            "report_response": report_response.raw,
        },
    )
