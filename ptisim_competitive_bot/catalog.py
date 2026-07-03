from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


DATA_PATH = Path(__file__).parent / "data" / "products.json"


@dataclass(frozen=True)
class Product:
    id: str
    name: str
    vendor: str
    category: str
    positioning: str
    strengths: list[str]
    watch_points: list[str]
    sources: list[str]
    signals: list[str]


class Catalog:
    def __init__(self, products: dict[str, Product], primary_product_id: str):
        self.products = products
        self.primary_product_id = primary_product_id

    @classmethod
    def load(cls, path: Path = DATA_PATH) -> "Catalog":
        raw = json.loads(path.read_text(encoding="utf-8"))
        products = {
            item["id"]: Product(
                id=item["id"],
                name=item["name"],
                vendor=item["vendor"],
                category=item["category"],
                positioning=item["positioning"],
                strengths=list(item.get("strengths", [])),
                watch_points=list(item.get("watch_points", [])),
                sources=list(item.get("sources", [])),
                signals=list(item.get("signals", [])),
            )
            for item in raw["products"]
        }
        return cls(products=products, primary_product_id=raw["primary_product_id"])

    def get(self, product_id: str) -> Product:
        try:
            return self.products[product_id]
        except KeyError as exc:
            available = ", ".join(sorted(self.products))
            raise KeyError(f"Unknown product id '{product_id}'. Available: {available}") from exc

    def competitor_ids(self) -> list[str]:
        return [product_id for product_id in self.products if product_id != self.primary_product_id]

    def list_competitors(self) -> list[Product]:
        return [self.products[product_id] for product_id in self.competitor_ids()]
