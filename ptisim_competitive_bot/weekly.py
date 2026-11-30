from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path

from .analysis import write_report
from .catalog import Catalog
from .config import get_env
from .docx_export import markdown_to_docx
from .openai_client import openai_news_brief
from .pdf_export import markdown_to_pdf
from .sources import scan_catalog, write_snapshots
from .storage import save_report_run_if_configured
from .telegram_bot import send_telegram_document, send_telegram_message


def _compact_report_text(text: str) -> str:
    text = re.sub(r"(?m)^\s*---+\s*$", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def run_weekly_analysis(
    catalog: Catalog,
    out_dir: Path,
    scan_sources: bool = False,
    send_telegram: bool = False,
    include_openai_brief: bool = False,
    include_news_brief: bool = False,
    news_days: int = 7,
    export_pdf: bool = False,
    export_docx: bool = False,
    max_chars: int = 4000,
) -> Path:
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    period_end = datetime.now().date()
    period_start = period_end - timedelta(days=max(news_days - 1, 0))
    report_path = out_dir / f"ot_ics_weekly_news_report_{stamp}.md"

    content = (
        "# Еженедельный обзор OT/ICS security\n\n"
        f"Сформировано: {generated_at}\n\n"
    )

    openai_text = ""
    if include_openai_brief:
        openai_text = (
            "Параметр --openai-brief отключен для weekly-отчета, "
            "используйте --news-brief для новостного обзора.\n"
        )
        content += openai_text

    news_text = ""
    if include_news_brief:
        try:
            news_response = openai_news_brief(catalog, days=news_days)
            news_text = _compact_report_text(news_response.text)
        except Exception as exc:
            news_text = f"Новостной обзор не сформирован: {exc}"
        content += news_text

    if not include_news_brief and not include_openai_brief:
        content += (
            "Новостной обзор не запускался. Для формирования отчета используйте "
            "параметр --news-brief.\n"
        )

    content = _compact_report_text(content)
    write_report(report_path, content)
    pdf_path = markdown_to_pdf(report_path) if export_pdf else None
    docx_path = markdown_to_docx(
        report_path,
        title="Еженедельный обзор OT/ICS security",
    ) if export_docx else None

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
            "Еженедельный обзор OT/ICS security готов.\n\n"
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
                caption="PDF-версия еженедельного обзора OT/ICS security",
            )
        if docx_path:
            send_telegram_document(
                token,
                int(chat_id),
                docx_path,
                caption="Word-версия еженедельного обзора OT/ICS security",
            )

    try:
        stored_report = save_report_run_if_configured(
            markdown_path=report_path,
            period_start=period_start,
            period_end=period_end,
            report_title="Еженедельный обзор OT/ICS security",
            docx_path=docx_path,
            pdf_path=pdf_path,
            telegram_sent=send_telegram,
        )
        if stored_report:
            print(
                "Saved report to cloud database: "
                f"report_run_id={stored_report.report_run_id}, sources={stored_report.source_count}"
            )
    except Exception as exc:
        # Cloud storage is supplementary: an unavailable database must not mark delivery as failed.
        print(f"Warning: report was generated, but cloud database saving failed: {exc}")

    return report_path
