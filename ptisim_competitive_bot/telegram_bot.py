from __future__ import annotations

import json
import mimetypes
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .analysis import compare_products, render_comparison, render_report
from .catalog import Catalog
from .config import get_env, load_dotenv


HELP = """Команды:
/report - общий конкурентный бриф
/compare <id> - сравнить PT ISIM с конкурентом
/competitors - список конкурентов
/sources - источники мониторинга
/chat_id - показать id текущего чата
/help - помощь
"""


def _api_url(token: str, method: str) -> str:
    return f"https://api.telegram.org/bot{token}/{method}"


def _post(token: str, method: str, payload: dict) -> dict:
    data = urllib.parse.urlencode(payload).encode("utf-8")
    request = urllib.request.Request(_api_url(token, method), data=data)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Telegram API error {exc.code}: {body}") from exc


def _post_multipart(token: str, method: str, fields: dict[str, str], files: dict[str, Path]) -> dict:
    boundary = f"----PTISIMCompetitiveBot{int(time.time() * 1000)}"
    body = bytearray()

    for name, value in fields.items():
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
        body.extend(str(value).encode("utf-8"))
        body.extend(b"\r\n")

    for name, path in files.items():
        filename = path.name
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(
            f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'.encode("utf-8")
        )
        body.extend(f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"))
        body.extend(path.read_bytes())
        body.extend(b"\r\n")

    body.extend(f"--{boundary}--\r\n".encode("utf-8"))
    request = urllib.request.Request(
        _api_url(token, method),
        data=bytes(body),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Telegram API error {exc.code}: {body_text}") from exc


def _get_updates(token: str, offset: int | None, timeout: int = 30) -> dict:
    params = {"timeout": str(timeout)}
    if offset is not None:
        params["offset"] = str(offset)
    url = _api_url(token, "getUpdates") + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=45) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Telegram API error {exc.code}: {body}") from exc


def _send_message(token: str, chat_id: int, text: str) -> None:
    max_size = 3900
    chunks = [text[i : i + max_size] for i in range(0, len(text), max_size)] or [text]
    for chunk in chunks:
        _post(token, "sendMessage", {"chat_id": chat_id, "text": chunk})


def send_telegram_message(token: str, chat_id: int, text: str) -> None:
    _send_message(token, chat_id, text)


def send_telegram_document(token: str, chat_id: int, path: Path, caption: str = "") -> None:
    _post_multipart(
        token,
        "sendDocument",
        {"chat_id": str(chat_id), "caption": caption},
        {"document": Path(path)},
    )


def get_recent_chats(token: str) -> list[dict]:
    updates = _get_updates(token, None, timeout=3)
    chats: dict[int, dict] = {}
    for update in updates.get("result", []):
        message = update.get("message") or {}
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        if chat_id is None:
            continue
        title = chat.get("title") or " ".join(
            part for part in [chat.get("first_name"), chat.get("last_name")] if part
        )
        chats[int(chat_id)] = {
            "id": int(chat_id),
            "type": chat.get("type", ""),
            "title": title or chat.get("username", ""),
            "username": chat.get("username", ""),
        }
    return list(chats.values())


def send_configured_test_message(text: str) -> None:
    load_dotenv()
    token = get_env("TELEGRAM_BOT_TOKEN")
    chat_id = get_env("TELEGRAM_CHAT_ID")
    if not token:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN in .env first.")
    if not chat_id:
        raise RuntimeError("Set TELEGRAM_CHAT_ID in .env first.")
    send_telegram_message(token, int(chat_id), text)


def _handle_message(catalog: Catalog, text: str, chat_id: int | None = None) -> str:
    command, _, rest = text.strip().partition(" ")
    if command == "/help":
        return HELP
    if command == "/report":
        return render_report(catalog)
    if command == "/competitors":
        return "\n".join(f"{p.id}: {p.name} ({p.vendor})" for p in catalog.list_competitors())
    if command == "/sources":
        lines = []
        for product in catalog.products.values():
            lines.append(product.name)
            lines.extend(f"- {source}" for source in product.sources)
            lines.append("")
        return "\n".join(lines).strip()
    if command == "/chat_id":
        if chat_id is None:
            return "chat_id не найден."
        return f"chat_id: {chat_id}"
    if command == "/compare":
        competitor_id = rest.strip()
        if not competitor_id:
            return "Укажите id конкурента, например: /compare nozomi_guardian"
        return render_comparison(compare_products(catalog, competitor_id))
    return HELP


def run_telegram_bot(catalog: Catalog) -> None:
    load_dotenv()
    token = get_env("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN environment variable first.")

    print("Telegram bot is running. Press Ctrl+C to stop.")
    offset = None
    while True:
        try:
            updates = _get_updates(token, offset)
            for update in updates.get("result", []):
                offset = update["update_id"] + 1
                message = update.get("message") or {}
                chat = message.get("chat") or {}
                text = message.get("text") or ""
                chat_id = chat.get("id")
                if chat_id and text:
                    try:
                        reply = _handle_message(catalog, text, chat_id=chat_id)
                    except Exception as exc:
                        reply = f"Не смог обработать запрос: {exc}"
                    _send_message(token, chat_id, reply)
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            print(f"Telegram polling error: {exc}")
            time.sleep(5)
