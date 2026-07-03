from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

from .catalog import Catalog


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.title_parts: list[str] = []
        self._skip_depth = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript"}:
            self._skip_depth += 1
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self._skip_depth:
            self._skip_depth -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        text = data.strip()
        if not text or self._skip_depth:
            return
        if self._in_title:
            self.title_parts.append(text)
        self.parts.append(text)

    @property
    def text(self) -> str:
        return normalize_text(" ".join(self.parts))

    @property
    def title(self) -> str:
        return normalize_text(" ".join(self.title_parts))


@dataclass(frozen=True)
class SourceSnapshot:
    product_id: str
    product_name: str
    url: str
    fetched_at: str
    status: str
    title: str = ""
    excerpt: str = ""
    error: str = ""


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def fetch_source(product_id: str, product_name: str, url: str, max_chars: int = 4000) -> SourceSnapshot:
    fetched_at = datetime.now().isoformat(timespec="seconds")
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "PTISIMCompetitiveBot/0.1 (+competitive-analysis)",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            raw = response.read(max_chars * 8)
            encoding = response.headers.get_content_charset() or "utf-8"
            html = raw.decode(encoding, errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return SourceSnapshot(
            product_id=product_id,
            product_name=product_name,
            url=url,
            fetched_at=fetched_at,
            status="error",
            error=str(exc),
        )

    parser = TextExtractor()
    parser.feed(html)
    return SourceSnapshot(
        product_id=product_id,
        product_name=product_name,
        url=url,
        fetched_at=fetched_at,
        status="ok",
        title=parser.title,
        excerpt=parser.text[:max_chars],
    )


def scan_catalog(catalog: Catalog, max_chars: int = 4000) -> list[SourceSnapshot]:
    snapshots: list[SourceSnapshot] = []
    for product in catalog.products.values():
        for url in product.sources:
            snapshots.append(fetch_source(product.id, product.name, url, max_chars=max_chars))
    return snapshots


def write_snapshots(path: Path, snapshots: list[SourceSnapshot]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [asdict(snapshot) for snapshot in snapshots]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
