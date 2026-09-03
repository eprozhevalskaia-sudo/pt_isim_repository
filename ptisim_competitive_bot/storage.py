from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from .config import get_env, load_dotenv


LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+[^)]*)\)")


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS report_runs (
    id BIGSERIAL PRIMARY KEY,
    run_key TEXT UNIQUE NOT NULL,
    period_start DATE,
    period_end DATE,
    generated_at TIMESTAMPTZ NOT NULL,
    report_title TEXT NOT NULL,
    markdown_path TEXT,
    docx_path TEXT,
    pdf_path TEXT,
    telegram_sent BOOLEAN NOT NULL DEFAULT FALSE,
    content_sha256 TEXT NOT NULL,
    markdown_content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS report_sources (
    id BIGSERIAL PRIMARY KEY,
    report_run_id BIGINT NOT NULL REFERENCES report_runs(id) ON DELETE CASCADE,
    label TEXT NOT NULL,
    url TEXT NOT NULL,
    domain TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (report_run_id, url)
);

CREATE TABLE IF NOT EXISTS source_registry (
    url TEXT PRIMARY KEY,
    label TEXT,
    domain TEXT,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    seen_count INTEGER NOT NULL DEFAULT 1
);
"""


@dataclass(frozen=True)
class StoredReport:
    report_run_id: int
    source_count: int


def get_database_url() -> str | None:
    load_dotenv()
    return get_env("DATABASE_URL")


def _connect(database_url: str):
    try:
        import psycopg
    except ModuleNotFoundError as exc:
        raise RuntimeError("Install PostgreSQL support first: python -m pip install 'psycopg[binary]'") from exc

    return psycopg.connect(database_url, connect_timeout=15)


def init_database(database_url: str | None = None) -> None:
    resolved_url = database_url or get_database_url()
    if not resolved_url:
        raise RuntimeError("Set DATABASE_URL in .env or GitHub Secrets first.")

    with _connect(resolved_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(SCHEMA_SQL)


def extract_markdown_links(markdown_text: str) -> list[dict[str, str]]:
    links: dict[str, dict[str, str]] = {}
    for match in LINK_RE.finditer(markdown_text):
        label = re.sub(r"\s+", " ", match.group(1)).strip()
        url = match.group(2).strip().rstrip(".,;")
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        if url not in links:
            links[url] = {"label": label or domain or url, "url": url, "domain": domain}
    return list(links.values())


def save_report_run(
    *,
    markdown_path: Path,
    period_start: date,
    period_end: date,
    report_title: str,
    docx_path: Path | None = None,
    pdf_path: Path | None = None,
    telegram_sent: bool = False,
    database_url: str | None = None,
) -> StoredReport:
    resolved_url = database_url or get_database_url()
    if not resolved_url:
        raise RuntimeError("Set DATABASE_URL in .env or GitHub Secrets first.")

    markdown_path = Path(markdown_path)
    markdown_content = markdown_path.read_text(encoding="utf-8")
    content_sha256 = hashlib.sha256(markdown_content.encode("utf-8")).hexdigest()
    run_key = f"{markdown_path.stem}:{content_sha256[:12]}"
    generated_at = datetime.now(timezone.utc)
    links = extract_markdown_links(markdown_content)

    with _connect(resolved_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(SCHEMA_SQL)
            cursor.execute(
                """
                INSERT INTO report_runs (
                    run_key,
                    period_start,
                    period_end,
                    generated_at,
                    report_title,
                    markdown_path,
                    docx_path,
                    pdf_path,
                    telegram_sent,
                    content_sha256,
                    markdown_content
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (run_key) DO UPDATE SET
                    period_start = EXCLUDED.period_start,
                    period_end = EXCLUDED.period_end,
                    generated_at = EXCLUDED.generated_at,
                    report_title = EXCLUDED.report_title,
                    markdown_path = EXCLUDED.markdown_path,
                    docx_path = EXCLUDED.docx_path,
                    pdf_path = EXCLUDED.pdf_path,
                    telegram_sent = EXCLUDED.telegram_sent,
                    content_sha256 = EXCLUDED.content_sha256,
                    markdown_content = EXCLUDED.markdown_content
                RETURNING id
                """,
                (
                    run_key,
                    period_start,
                    period_end,
                    generated_at,
                    report_title,
                    str(markdown_path),
                    str(docx_path) if docx_path else None,
                    str(pdf_path) if pdf_path else None,
                    telegram_sent,
                    content_sha256,
                    markdown_content,
                ),
            )
            report_run_id = int(cursor.fetchone()[0])

            for link in links:
                cursor.execute(
                    """
                    INSERT INTO report_sources (report_run_id, label, url, domain)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (report_run_id, url) DO NOTHING
                    """,
                    (report_run_id, link["label"], link["url"], link["domain"]),
                )
                cursor.execute(
                    """
                    INSERT INTO source_registry (url, label, domain)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (url) DO UPDATE SET
                        label = COALESCE(EXCLUDED.label, source_registry.label),
                        domain = COALESCE(EXCLUDED.domain, source_registry.domain),
                        last_seen_at = NOW(),
                        seen_count = source_registry.seen_count + 1
                    """,
                    (link["url"], link["label"], link["domain"]),
                )

    return StoredReport(report_run_id=report_run_id, source_count=len(links))


def save_report_run_if_configured(**kwargs) -> StoredReport | None:
    if not get_database_url():
        return None
    return save_report_run(**kwargs)


def database_status(database_url: str | None = None, limit: int = 5) -> dict:
    resolved_url = database_url or get_database_url()
    if not resolved_url:
        raise RuntimeError("Set DATABASE_URL in .env or GitHub Secrets first.")

    with _connect(resolved_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(SCHEMA_SQL)
            cursor.execute("SELECT COUNT(*) FROM report_runs")
            report_count = int(cursor.fetchone()[0])
            cursor.execute("SELECT COUNT(*) FROM source_registry")
            source_count = int(cursor.fetchone()[0])
            cursor.execute(
                """
                SELECT id, period_start, period_end, generated_at, report_title, telegram_sent
                FROM report_runs
                ORDER BY generated_at DESC
                LIMIT %s
                """,
                (limit,),
            )
            recent_runs = [
                {
                    "id": row[0],
                    "period_start": row[1],
                    "period_end": row[2],
                    "generated_at": row[3],
                    "report_title": row[4],
                    "telegram_sent": row[5],
                }
                for row in cursor.fetchall()
            ]

    return {"report_count": report_count, "source_count": source_count, "recent_runs": recent_runs}
