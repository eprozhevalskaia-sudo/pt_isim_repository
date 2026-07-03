from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .analysis import render_report, write_report
from .catalog import Catalog
from .config import get_env
from .openai_client import openai_competitive_brief, openai_news_brief
from .pdf_export import markdown_to_pdf
from .sources import scan_catalog, write_snapshots
from .telegram_bot import send_telegram_document, send_telegram_message


def run_weekly_analysis(
    catalog: Catalog,
    out_dir: Path,
    scan_sources: bool = False,
    send_telegram: bool = False,
    include_openai_brief: bool = False,
    include_news_brief: bool = False,
    news_days: int = 7,
    export_pdf: bool = False,
    max_chars: int = 4000,
) -> Path:
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    report_path = out_dir / f"ptisim_weekly_competitive_report_{stamp}.md"
    content = render_report(catalog)

    openai_text = ""
    if include_openai_brief:
        try:
            openai_response = openai_competitive_brief(catalog)
            openai_text = openai_response.text
        except Exception as exc:
            openai_text = f"OpenAI brief не сформирован: {exc}"
        content = content + "\n\n## OpenAI AI Brief\n\n" + openai_text.strip() + "\n"

    news_text = ""
    if include_news_brief:
        try:
            news_response = openai_news_brief(catalog, days=news_days)
            news_text = news_response.text
        except Exception as exc:
            news_text = f"OpenAI news brief не сформирован: {exc}"
        content = content + f"\n\n## OpenAI News Brief: последние {news_days} дней\n\n" + news_text.strip() + "\n"

    write_report(report_path, content)
    pdf_path = markdown_to_pdf(report_path) if export_pdf else None

    scan_line = "Сканирование источников: не запускалось."
    if scan_sources:
        snapshot_path = out_dir / f"source_snapshot_{stamp}.json"
        snapshots = scan_catalog(catalog, max_chars=max_chars)
        write_snapshots(snapshot_path, snapshots)
        ok_count = sum(1 for snapshot in snapshots if snapshot.status == "ok")
        scan_line = f"Сканирование источников: {ok_count}/{len(snapshots)} успешно. Файл: {snapshot_path}"

    if send_telegram:
        token = get_env("TELEGRAM_BOT_TOKEN")
        chat_id = get_env("TELEGRAM_CHAT_ID")
        if not token or not chat_id:
            raise RuntimeError("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env to send weekly reports.")
        message = (
            "Еженедельный конкурентный анализ PT ISIM готов.\n\n"
            f"Отчет: {report_path}\n"
            f"{scan_line}\n\n"
            "Краткая версия:\n"
            f"{(news_text or openai_text or content)[:12000]}"
        )
        send_telegram_message(token, int(chat_id), message)
        if pdf_path:
            send_telegram_document(
                token,
                int(chat_id),
                pdf_path,
                caption="PDF-версия еженедельного конкурентного отчета PT ISIM",
            )

    return report_path
