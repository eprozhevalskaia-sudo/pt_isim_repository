from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from .catalog import Catalog
from .config import PROJECT_ROOT


DATA_DIR = PROJECT_ROOT / "ptisim_competitive_bot" / "data"
TAXONOMY_PATH = DATA_DIR / "monitoring_taxonomy.json"
TEMPLATE_DIR = DATA_DIR / "prompt_templates"


def load_monitoring_taxonomy(path: Path = TAXONOMY_PATH) -> list[dict]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    return list(payload.get("sections", []))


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


def build_news_prompt(catalog: Catalog, days: int = 7, topic: str | None = None) -> str:
    today = datetime.now().date()
    period_start = today - timedelta(days=max(days - 1, 0))
    competitors = catalog.list_competitors()
    competitor_names = ", ".join(f"{product.name} ({product.vendor})" for product in competitors)
    focus = topic or (
        "конкурентно-новостная разведка по укрупненным разделам отчета "
        "на основе карты мониторинга OT/ICS security"
    )

    return render_template(
        load_template("weekly_news.md"),
        {
            "FOCUS": focus,
            "PERIOD_START": period_start.isoformat(),
            "PERIOD_END": today.isoformat(),
            "DAYS": str(days),
            "PRODUCT_CONTEXT": build_product_context(catalog),
            "LOCAL_COMPETITORS": competitor_names,
            "MONITORING_TAXONOMY": build_taxonomy_context(),
        },
    )
