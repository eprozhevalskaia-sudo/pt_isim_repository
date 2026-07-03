from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .catalog import Catalog, Product


DIMENSIONS = [
    ("ot_focus", "OT/ICS-фокус"),
    ("detection", "Обнаружение и мониторинг"),
    ("incident_response", "Инциденты и реагирование"),
    ("integrations", "Интеграции"),
    ("market_fit", "Рыночная применимость"),
]


@dataclass(frozen=True)
class Comparison:
    competitor: Product
    ptisim: Product
    scores: dict[str, tuple[int, int]]
    notes: list[str]


def _score(product: Product, dimension: str) -> int:
    text = " ".join(
        [
            product.name,
            product.vendor,
            product.category,
            product.positioning,
            " ".join(product.strengths),
            " ".join(product.watch_points),
            " ".join(product.signals),
        ]
    ).lower()

    dimension_terms = {
        "ot_focus": ["ot", "ics", "industrial", "scada", "асу тп", "кии", "технолог"],
        "detection": ["detection", "detect", "monitor", "монитор", "обнаруж", "traffic", "network"],
        "incident_response": ["incident", "response", "workflow", "playbook", "реагирован", "инцидент"],
        "integrations": ["siem", "soar", "api", "integration", "интеграц", "connector", "syslog"],
        "market_fit": ["enterprise", "platform", "managed", "global", "локал", "регулятор", "compliance"],
    }
    hits = sum(1 for term in dimension_terms[dimension] if term in text)
    return min(5, 2 + hits)


def compare_products(catalog: Catalog, competitor_id: str) -> Comparison:
    ptisim = catalog.get(catalog.primary_product_id)
    competitor = catalog.get(competitor_id)
    scores = {key: (_score(ptisim, key), _score(competitor, key)) for key, _ in DIMENSIONS}

    notes = []
    if "отечественный" in ptisim.positioning.lower() or "россий" in ptisim.positioning.lower():
        notes.append("Для российских заказчиков отдельно проверяйте импортозамещение, регуляторные требования и локальную поддержку.")
    if competitor.vendor.lower() not in ptisim.vendor.lower():
        notes.append(f"Сравнение с {competitor.vendor} стоит вести через сценарии заказчика, а не только через список функций.")
    if competitor.watch_points:
        notes.append(f"Зоны проверки по конкуренту: {', '.join(competitor.watch_points[:3])}.")

    return Comparison(competitor=competitor, ptisim=ptisim, scores=scores, notes=notes)


def render_comparison(comparison: Comparison) -> str:
    lines = [
        f"## PT ISIM vs {comparison.competitor.name}",
        "",
        f"**PT ISIM:** {comparison.ptisim.positioning}",
        "",
        f"**{comparison.competitor.name}:** {comparison.competitor.positioning}",
        "",
        "| Критерий | PT ISIM | Конкурент |",
        "| --- | ---: | ---: |",
    ]
    for key, label in DIMENSIONS:
        pt_score, competitor_score = comparison.scores[key]
        lines.append(f"| {label} | {pt_score}/5 | {competitor_score}/5 |")

    lines.extend(["", "### Практический вывод", ""])
    lines.extend(f"- {note}" for note in comparison.notes)
    lines.extend(["", "### Что проверить вручную", ""])
    checks = [
        "наличие свежих внедрений и отраслевых кейсов;",
        "поддержку нужных протоколов, сенсоров и сетевых сегментов;",
        "трудоемкость пилота и требования к инфраструктуре;",
        "интеграции с SIEM/SOAR/SOC-процессами заказчика;",
        "лицензирование, локальную поддержку и условия сопровождения.",
    ]
    lines.extend(f"- {check}" for check in checks)
    return "\n".join(lines)


def render_report(catalog: Catalog, competitor_ids: Iterable[str] | None = None) -> str:
    ptisim = catalog.get(catalog.primary_product_id)
    competitors = list(competitor_ids or catalog.competitor_ids())
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = [
        "# Конкурентный бриф: PT ISIM",
        "",
        f"Сформировано: {generated_at}",
        "",
        "## Базовое позиционирование",
        "",
        f"**{ptisim.name} ({ptisim.vendor})** - {ptisim.positioning}",
        "",
        "### Сильные стороны PT ISIM",
        "",
    ]
    lines.extend(f"- {item}" for item in ptisim.strengths)
    lines.extend(["", "### Ключевые конкуренты в стартовой базе", ""])
    for product_id in competitors:
        product = catalog.get(product_id)
        lines.append(f"- **{product.name}** ({product.vendor}) - {product.category}")

    lines.extend(["", "## Сравнения", ""])
    for competitor_id in competitors:
        lines.append(render_comparison(compare_products(catalog, competitor_id)))
        lines.append("")

    lines.extend(["## Источники для мониторинга", ""])
    for product in [ptisim, *[catalog.get(pid) for pid in competitors]]:
        lines.append(f"### {product.name}")
        for source in product.sources:
            lines.append(f"- {source}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def write_report(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path
