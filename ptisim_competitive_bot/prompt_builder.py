from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

from .catalog import Catalog
from .config import PROJECT_ROOT


DATA_DIR = PROJECT_ROOT / "ptisim_competitive_bot" / "data"
TAXONOMY_PATH = DATA_DIR / "monitoring_taxonomy.json"
COMPETITOR_LANDSCAPE_PATH = DATA_DIR / "competitor_landscape.json"
TEMPLATE_DIR = DATA_DIR / "prompt_templates"


def load_monitoring_taxonomy(path: Path = TAXONOMY_PATH) -> list[dict]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    return list(payload.get("sections", []))


def load_competitor_landscape(path: Path = COMPETITOR_LANDSCAPE_PATH) -> dict:
    if not path.exists():
        return {"tiers": [], "competitors": []}
    return json.loads(path.read_text(encoding="utf-8"))


def load_template(name: str) -> str:
    return (TEMPLATE_DIR / name).read_text(encoding="utf-8")


def load_system_prompt(name: str) -> str:
    return load_template(name).strip()


def render_template(template: str, values: dict[str, str]) -> str:
    rendered = template
    for key, value in values.items():
        rendered = rendered.replace("{{" + key + "}}", value)
    return rendered


def build_product_context(catalog: Catalog) -> str:
    ptisim = catalog.get(catalog.primary_product_id)
    competitors = catalog.list_competitors()
    competitor_lines = "\n".join(
        f"- {product.name} ({product.vendor}): {product.positioning}" for product in competitors
    )
    source_lines = "\n".join(
        f"- {product.name}: " + "; ".join(product.sources)
        for product in [ptisim, *competitors]
    )
    return f"""Наш продукт:
{ptisim.name} ({ptisim.vendor}) - {ptisim.positioning}

Конкуренты из локальной базы:
{competitor_lines}

Известные источники для ручной проверки:
{source_lines}
"""


def build_taxonomy_context() -> str:
    lines = []
    for item in load_monitoring_taxonomy():
        en = ", ".join(item.get("keywords_en", []))
        ru = ", ".join(item.get("keywords_ru", []))
        lines.append(
            f"{item.get('id')}. {item.get('section')} - цель: {item.get('goal')}. "
            f"EN: {en}. RU: {ru}."
        )
    return "\n".join(lines)


def build_competitor_landscape_context() -> str:
    landscape = load_competitor_landscape()
    tiers = {item.get("tier"): item for item in landscape.get("tiers", [])}
    competitors = sorted(
        landscape.get("competitors", []),
        key=lambda item: (item.get("tier", 99), item.get("name", "")),
    )

    lines: list[str] = []
    current_tier: int | None = None
    for item in competitors:
        tier = int(item.get("tier", 99))
        if tier != current_tier:
            tier_meta = tiers.get(tier, {})
            lines.append("")
            lines.append(f"Tier {tier}: {tier_meta.get('name', 'Без названия')}")
            description = tier_meta.get("description")
            if description:
                lines.append(f"Описание: {description}")
            current_tier = tier

        aliases = ", ".join(item.get("aliases", []))
        categories = ", ".join(item.get("categories", []))
        sources = "; ".join(item.get("official_sources", []))
        queries = "; ".join(item.get("required_queries", []))
        watch_for = ", ".join(item.get("watch_for", []))
        lines.append(
            f"- {item.get('name')} ({item.get('vendor')}), рынок: {item.get('market_scope')}. "
            f"Категории: {categories}. Алиасы: {aliases}. "
            f"Источники: {sources}. Обязательные запросы: {queries}. "
            f"Следить за: {watch_for}."
        )

    return "\n".join(line for line in lines if line).strip()


def build_competitive_prompt(catalog: Catalog, topic: str | None = None) -> str:
    focus = topic or (
        "еженедельный мониторинг рынка OT/ICS security, конкурентов, атак, "
        "регуляторики и бизнес-языка киберустойчивости"
    )
    return render_template(
        load_template("base_competitive.md"),
        {
            "FOCUS": focus,
            "PRODUCT_CONTEXT": build_product_context(catalog),
            "MONITORING_TAXONOMY": build_taxonomy_context(),
        },
    )


def build_report_period(days: int = 7) -> tuple[date, date]:
    today = datetime.now().date()
    period_start = today - timedelta(days=max(days - 1, 0))
    return period_start, today


def _build_news_template_values(catalog: Catalog, days: int = 7, topic: str | None = None) -> dict[str, str]:
    period_start, today = build_report_period(days)
    competitors = catalog.list_competitors()
    competitor_names = ", ".join(f"{product.name} ({product.vendor})" for product in competitors)
    focus = topic or (
        "конкурентно-новостная разведка по укрупненным разделам отчета "
        "на основе карты мониторинга OT/ICS security"
    )

    return {
        "FOCUS": focus,
        "PERIOD_START": period_start.isoformat(),
        "PERIOD_END": today.isoformat(),
        "DAYS": str(days),
        "PRODUCT_CONTEXT": build_product_context(catalog),
        "LOCAL_COMPETITORS": competitor_names,
        "COMPETITOR_LANDSCAPE": build_competitor_landscape_context(),
        "MONITORING_TAXONOMY": build_taxonomy_context(),
    }


def build_news_candidate_prompt(catalog: Catalog, days: int = 7, topic: str | None = None) -> str:
    return render_template(
        load_template("weekly_news_candidates.md"),
        _build_news_template_values(catalog, days=days, topic=topic),
    )


def build_news_report_prompt(
    catalog: Catalog,
    *,
    vetted_candidates: str,
    days: int = 7,
    topic: str | None = None,
) -> str:
    values = _build_news_template_values(catalog, days=days, topic=topic)
    values["VETTED_CANDIDATES"] = vetted_candidates
    return render_template(
        load_template("weekly_news.md"),
        values,
    )


def build_news_prompt(catalog: Catalog, days: int = 7, topic: str | None = None) -> str:
    values = _build_news_template_values(catalog, days=days, topic=topic)
    values["VETTED_CANDIDATES"] = (
        "Предварительный реестр не передан. Самостоятельно собери свежие материалы, "
        "но строго соблюдай правила периода."
    )
    return render_template(load_template("weekly_news.md"), values)
