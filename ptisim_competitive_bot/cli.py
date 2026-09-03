from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .analysis import compare_products, render_comparison, render_report, write_report
from .catalog import Catalog
from .config import get_env, load_dotenv
from .openai_client import openai_competitive_brief, openai_generate, openai_news_brief
from .pdf_export import markdown_to_pdf
from .prompt_builder import load_competitor_landscape
from .sources import scan_catalog, write_snapshots
from .storage import database_status, init_database
from .telegram_bot import get_recent_chats, run_telegram_bot, send_configured_test_message
from .weekly import run_weekly_analysis


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ptisim-competitive-bot",
        description="Competitive analysis assistant for PT ISIM.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    report = subparsers.add_parser("report", help="Generate a full competitive report.")
    report.add_argument("--out", type=Path, help="Optional Markdown output path.")

    compare = subparsers.add_parser("compare", help="Compare PT ISIM with one competitor.")
    compare.add_argument("competitor_id", help="Competitor id from the catalog.")

    subparsers.add_parser("competitors", help="List available competitors.")
    subparsers.add_parser("competitor-landscape", help="List competitor landscape tiers.")
    subparsers.add_parser("sources", help="List configured source URLs.")

    scan = subparsers.add_parser("scan", help="Fetch configured source pages into a JSON snapshot.")
    scan.add_argument("--out", type=Path, default=Path("data") / "snapshots" / "latest.json")
    scan.add_argument("--max-chars", type=int, default=4000)

    weekly = subparsers.add_parser("weekly", help="Generate the weekly competitive analysis package.")
    weekly.add_argument("--out-dir", type=Path, default=Path("reports") / "weekly")
    weekly.add_argument("--scan", action="store_true", help="Fetch configured sources before finishing.")
    weekly.add_argument("--send-telegram", action="store_true", help="Send a short weekly report to Telegram.")
    weekly.add_argument("--openai-brief", action="store_true", help="Add an OpenAI-generated competitive brief.")
    weekly.add_argument("--news-brief", action="store_true", help="Add an OpenAI web-search news brief.")
    weekly.add_argument("--news-days", type=int, default=7, help="Fresh-news period for --news-brief.")
    weekly.add_argument("--pdf", action="store_true", help="Export the weekly Markdown report to PDF.")
    weekly.add_argument("--docx", action="store_true", help="Export the weekly Markdown report to Word DOCX.")
    weekly.add_argument("--max-chars", type=int, default=4000)

    pdf = subparsers.add_parser("pdf", help="Convert a Markdown report to PDF.")
    pdf.add_argument("markdown_path", type=Path, help="Markdown report path.")
    pdf.add_argument("--out", type=Path, help="Optional PDF output path.")

    subparsers.add_parser("telegram", help="Run Telegram long-polling bot.")

    subparsers.add_parser("telegram-chats", help="Show recent Telegram chats for TELEGRAM_CHAT_ID setup.")

    telegram_test = subparsers.add_parser("telegram-test", help="Send a test message to TELEGRAM_CHAT_ID.")
    telegram_test.add_argument(
        "--text",
        default="Тестовая рассылка PT ISIM Competitive Bot: связь с Telegram работает.",
        help="Message text to send.",
    )

    openai = subparsers.add_parser("openai-brief", help="Generate an AI competitive brief with OpenAI.")
    openai.add_argument("--topic", default=None, help="Optional focus topic for the brief.")
    openai.add_argument("--model", default=None, help="Optional OpenAI model override.")

    openai_test = subparsers.add_parser("openai-test", help="Send a simple OpenAI test prompt.")
    openai_test.add_argument("prompt", nargs="?", default="Ответь одной короткой фразой: OpenAI API работает?")
    openai_test.add_argument("--model", default=None, help="Optional OpenAI model override.")

    news = subparsers.add_parser("openai-news-brief", help="Generate a current-news competitive brief with OpenAI web search.")
    news.add_argument("--topic", default=None, help="Optional focus topic for the news brief.")
    news.add_argument("--days", type=int, default=7, help="Fresh-news period in days.")
    news.add_argument("--model", default=None, help="Optional OpenAI web model override.")

    subparsers.add_parser("db-init", help="Create cloud database tables from DATABASE_URL.")
    subparsers.add_parser("db-status", help="Show saved report/source counts from DATABASE_URL.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    catalog = Catalog.load()

    try:
        if args.command == "report":
            content = render_report(catalog)
            if args.out:
                path = write_report(args.out, content)
                print(f"Report written to {path}")
            else:
                print(content)
            return 0

        if args.command == "compare":
            comparison = compare_products(catalog, args.competitor_id)
            print(render_comparison(comparison))
            return 0

        if args.command == "competitors":
            for product in catalog.list_competitors():
                print(f"{product.id}: {product.name} ({product.vendor})")
            return 0

        if args.command == "competitor-landscape":
            landscape = load_competitor_landscape()
            tiers = {item.get("tier"): item for item in landscape.get("tiers", [])}
            for competitor in sorted(
                landscape.get("competitors", []),
                key=lambda item: (item.get("tier", 99), item.get("name", "")),
            ):
                tier = competitor.get("tier")
                tier_name = tiers.get(tier, {}).get("name", "Без названия")
                aliases = ", ".join(competitor.get("aliases", [])[:4])
                print(f"Tier {tier} ({tier_name}): {competitor.get('name')} - {aliases}")
            return 0

        if args.command == "sources":
            for product in catalog.products.values():
                print(f"{product.name}:")
                for source in product.sources:
                    print(f"  - {source}")
            return 0

        if args.command == "scan":
            snapshots = scan_catalog(catalog, max_chars=args.max_chars)
            path = write_snapshots(args.out, snapshots)
            ok_count = sum(1 for snapshot in snapshots if snapshot.status == "ok")
            print(f"Saved {len(snapshots)} snapshots to {path} ({ok_count} ok, {len(snapshots) - ok_count} errors)")
            return 0

        if args.command == "weekly":
            path = run_weekly_analysis(
                catalog,
                out_dir=args.out_dir,
                scan_sources=args.scan,
                send_telegram=args.send_telegram,
                include_openai_brief=args.openai_brief,
                include_news_brief=args.news_brief,
                news_days=args.news_days,
                export_pdf=args.pdf,
                export_docx=args.docx,
                max_chars=args.max_chars,
            )
            print(f"Weekly report written to {path}")
            return 0

        if args.command == "pdf":
            path = markdown_to_pdf(args.markdown_path, args.out)
            print(f"PDF written to {path}")
            return 0

        if args.command == "telegram":
            run_telegram_bot(catalog)
            return 0

        if args.command == "telegram-chats":
            load_dotenv()
            token = get_env("TELEGRAM_BOT_TOKEN")
            if not token:
                raise RuntimeError("Set TELEGRAM_BOT_TOKEN in .env first.")
            chats = get_recent_chats(token)
            if not chats:
                print("No recent chats found. Send /start or /chat_id to your bot in Telegram, then run this command again.")
                return 0
            for chat in chats:
                username = f" @{chat['username']}" if chat.get("username") else ""
                title = f" {chat['title']}" if chat.get("title") else ""
                print(f"{chat['id']}: {chat['type']}{title}{username}")
            return 0

        if args.command == "telegram-test":
            send_configured_test_message(args.text)
            print("Telegram test message sent.")
            return 0

        if args.command == "openai-brief":
            response = openai_competitive_brief(catalog, topic=args.topic, model=args.model)
            print(response.text)
            return 0

        if args.command == "openai-test":
            response = openai_generate(args.prompt, model=args.model)
            print(response.text)
            return 0

        if args.command == "openai-news-brief":
            response = openai_news_brief(catalog, days=args.days, topic=args.topic, model=args.model)
            print(response.text)
            return 0

        if args.command == "db-init":
            init_database()
            print("Cloud database tables are ready.")
            return 0

        if args.command == "db-status":
            print(json.dumps(database_status(), ensure_ascii=False, indent=2, default=str))
            return 0

    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    parser.print_help()
    return 2
