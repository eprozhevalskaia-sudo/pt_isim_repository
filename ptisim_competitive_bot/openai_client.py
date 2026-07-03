from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta

from .catalog import Catalog
from .config import get_env, load_dotenv
from .prompt_builder import build_competitive_prompt


OPENAI_RESPONSES_ENDPOINT = "https://api.openai.com/v1/responses"
DEFAULT_OPENAI_MODEL = "gpt-5.4-mini"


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
        instructions=(
            "Ты аналитик competitive intelligence для B2B cybersecurity и OT/ICS security. "
            "Пиши на русском, кратко, проверяемо, отделяй факты от гипотез и не выдумывай даты."
        ),
    )


def build_news_prompt(catalog: Catalog, days: int = 7, topic: str | None = None) -> str:
    today = datetime.now().date()
    period_start = today - timedelta(days=max(days - 1, 0))
    base_prompt = build_competitive_prompt(catalog, topic=topic)
    competitors = catalog.list_competitors()
    competitor_names = ", ".join(f"{product.name} ({product.vendor})" for product in competitors)

    return f"""{base_prompt}

Дополнительная задача: подготовь полноценный еженедельный competitive intelligence отчет по актуальным новостям из сети.

Период мониторинга:
- с {period_start.isoformat()} по {today.isoformat()} включительно;
- если источник старше периода, используй его только как контекст и явно помечай "контекст, не новость недели";
- не выдавай старые релизы за свежие новости.

Основной объект анализа:
- PT ISIM / Positive Technologies.

Конкурентный периметр:
- международные конкуренты и смежные игроки: Claroty, Dragos, Nozomi Networks, Armis OT, Forescout OT, Tenable OT Security, Microsoft Defender for IoT, TXOne Networks, Fortinet OT Security, Palo Alto OT Security, Cisco Industrial Security;
- российский/локальный периметр: Kaspersky Industrial CyberSecurity, KICS, Ростелеком-Солар АСУ ТП, Код Безопасности АСУ ТП, InfoTeCS АСУ ТП, отечественные СЗИ КИИ;
- конкуренты из локальной базы: {competitor_names}.

Методика поиска:
1. Используй web search.
2. Сначала ищи свежие новости и пресс-релизы по конкурентам.
3. Затем ищи свежие исследования, advisory, threat reports, CVE/ICS vulnerability notes и регуляторные новости.
4. Затем ищи рыночные материалы по CPS, cyber-physical resilience, OT visibility, attack surface, secure operations и production continuity.
5. Приоритет источников: официальные сайты вендоров, security research blogs, CISA/ICS advisories и регуляторы, отраслевые СМИ, аналитические отчеты. Соцсети и пересказы используй только как указатель для ручной проверки.

Что считать полезным сигналом:
- новый релиз продукта, новая функция, AI/automation, cloud/on-prem, secure access, asset inventory, exposure management;
- новое позиционирование или изменение языка вендора;
- партнерство, сделка, M&A, географическая экспансия;
- свежий отчет об угрозах, инцидент, malware/ransomware, OT/ICS vulnerability, атака на техпроцесс или физические последствия;
- новая регуляторика, стандарт, compliance-требование;
- рыночный сдвиг в сторону CPS, resilience, secure operations, critical operations, production continuity.

Требуемый формат отчета:

# Еженедельный конкурентный анализ PT ISIM

## 1. Executive Summary
- 7-10 bullets.
- У каждого пункта должен быть тег: [Высокая важность], [Средняя важность] или [Низкая важность].
- Каждый пункт должен объяснять "что произошло" и "почему это важно для PT ISIM".

## 2. Таблица подтвержденных сигналов
Сделай таблицу:
| Дата | Раздел мониторинга | Игрок/тема | Сигнал | Источник | Уверенность | Влияние на PT ISIM |

Правила для таблицы:
- включай только сигналы с источником;
- если дата не найдена, пиши "дата не подтверждена";
- уверенность: высокая / средняя / низкая;
- влияние: риск / возможность / нейтрально / требуется проверка.

## 3. Анализ конкурентов
Для каждого важного конкурента, по которому есть свежий сигнал:
- что изменилось за неделю;
- как это влияет на позиционирование конкурента;
- какой sales/marketing аргумент может использовать конкурент;
- как PT ISIM может ответить.

Если по конкуренту свежих новостей нет, не придумывай: напиши "свежих подтвержденных сигналов не найдено".

## 4. Анализ по карте мониторинга
Разложи находки по разделам из карты мониторинга.
Обязательно выдели, если есть сигналы по:
- 1. Конкуренты;
- 2. Продуктовые категории;
- 3-6. Атаки, физические последствия, malware, уязвимости;
- 7. Регуляторика и стандарты;
- 9, 17, 19, 20. Resilience, CPS, risk to resilience, secure operations;
- 10-16. IT/OT convergence, air gap, DMZ, Purdue, remote access, visibility, attack surface.

## 5. Риски для PT ISIM
Сделай список 5-8 рисков:
- рыночный риск;
- продуктовый риск;
- messaging/позиционирование;
- sales-риск;
- риск по регуляторике или доверенности источников.

## 6. Возможности для PT ISIM
Сделай список 5-8 возможностей:
- какие формулировки усилить;
- какие сценарии продаж подчеркнуть;
- какие интеграции/функции стоит проверить с продуктовой командой;
- какие темы использовать в контенте и sales enablement.

## 7. Battlecard-выводы
Сделай короткие battlecard bullets:
- "Если конкурент говорит X, отвечать Y";
- "Что спросить у заказчика";
- "Какие доказательства нужны";
- "Какие тезисы нельзя использовать без проверки".

## 8. Что проверить вручную
Список источников, дат, заявлений и гипотез, которые обязательно проверить перед использованием в презентациях, battlecards и внешних материалах.

Критические правила качества:
- Не выдумывай новости, даты, релизы и сделки.
- Не подменяй новости недели старыми материалами.
- Если web search не нашел достаточно свежих материалов, честно напиши это в начале отчета.
- Разделяй: факт / интерпретация / рекомендация.
- Всегда указывай ссылки на источники там, где они есть.
- Пиши на русском, деловым языком, без рекламного тона.
"""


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
        max_output_tokens=8000,
        instructions=(
            "Ты аналитик competitive intelligence для OT/ICS security. "
            "Работай строго по актуальным новостям из сети, пиши на русском, указывай источники, "
            "не выдумывай факты и отделяй подтвержденные факты от интерпретаций и рекомендаций."
        ),
    )
