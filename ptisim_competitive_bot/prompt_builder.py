from __future__ import annotations

import json
from pathlib import Path

from .catalog import Catalog
from .config import PROJECT_ROOT


TAXONOMY_PATH = PROJECT_ROOT / "ptisim_competitive_bot" / "data" / "monitoring_taxonomy.json"


def load_monitoring_taxonomy(path: Path = TAXONOMY_PATH) -> list[dict]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    return list(payload.get("sections", []))


def build_competitive_prompt(catalog: Catalog, topic: str | None = None) -> str:
    ptisim = catalog.get(catalog.primary_product_id)
    competitors = catalog.list_competitors()
    competitor_lines = "\n".join(
        f"- {product.name} ({product.vendor}): {product.positioning}" for product in competitors
    )
    source_lines = "\n".join(
        f"- {product.name}: " + "; ".join(product.sources)
        for product in [ptisim, *competitors]
    )
    focus = topic or (
        "еженедельный мониторинг рынка OT/ICS security, конкурентов, атак, "
        "регуляторики и бизнес-языка киберустойчивости"
    )
    taxonomy_lines = []
    for item in load_monitoring_taxonomy():
        en = ", ".join(item.get("keywords_en", [])[:8])
        ru = ", ".join(item.get("keywords_ru", [])[:6])
        taxonomy_lines.append(
            f"{item.get('id')}. {item.get('section')} - цель: {item.get('goal')}. "
            f"EN: {en}. RU: {ru}."
        )
    taxonomy = "\n".join(taxonomy_lines)

    return f"""Подготовь краткий конкурентный аналитический бриф на русском языке.

Фокус: {focus}

Наш продукт:
{ptisim.name} ({ptisim.vendor}) - {ptisim.positioning}

Конкуренты:
{competitor_lines}

Известные источники для проверки:
{source_lines}

Карта мониторинга:
{taxonomy}

Структура ответа:
1. Executive summary: 5-7 пунктов для руководителя.
2. Сигналы по разделам мониторинга: указывай номер и название раздела, например "1. Конкуренты" или "17. Cyber-Physical Systems (CPS)".
3. Отдельно выдели конкурентные движения: релизы, позиционирование, сделки, M&A, новые категории.
4. Отдельно выдели технико-исследовательские сигналы: атаки на техпроцесс, физические последствия, malware, уязвимости, знаковые OT-атаки.
5. Отдельно выдели рыночный и бизнес-язык: resilience, secure operations, CPS, critical operations, production continuity.
6. Риски для PT ISIM.
7. Возможности для позиционирования PT ISIM.
8. Что проверить вручную перед использованием в sales/marketing: источники, даты, вендорские заявления, релевантность для РФ/КИИ.

Правила:
- Не выдумывай факты и даты.
- Если свежих подтверждений нет, явно пиши "требуется ручная проверка".
- Разделяй факт, гипотезу и рекомендацию.
- Не превращай ответ в длинную энциклопедию: выбирай сигналы, которые влияют на PT ISIM, продуктовый маркетинг, продажи и стратегию.
"""
