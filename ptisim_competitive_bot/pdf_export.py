from __future__ import annotations

import html
import os
import re
import subprocess
import sys
from pathlib import Path


def _ensure_reportlab() -> None:
    try:
        import reportlab  # noqa: F401

        return
    except ModuleNotFoundError:
        bundled = (
            Path.home()
            / ".cache"
            / "codex-runtimes"
            / "codex-primary-runtime"
            / "dependencies"
            / "python"
            / "Lib"
            / "site-packages"
        )
        if bundled.exists():
            sys.path.append(str(bundled))
        import reportlab  # noqa: F401


def _clean_inline(text: str) -> str:
    links: list[tuple[str, str]] = []

    def keep_link(match: re.Match[str]) -> str:
        label = html.escape(match.group(1), quote=False)
        url = html.escape(match.group(2), quote=True)
        token = f"__PTISIM_LINK_{len(links)}__"
        links.append((token, f'<a href="{url}">{label}</a>'))
        return token

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", keep_link, text)
    text = html.escape(text)
    for token, link_html in links:
        text = text.replace(html.escape(token), link_html)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`([^`]+)`", r"<font name='Courier'>\1</font>", text)
    return text


def _split_table_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _is_separator_row(line: str) -> bool:
    cells = _split_table_row(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in cells)


def _register_font() -> str:
    _ensure_reportlab()
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    candidates = [
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/calibri.ttf"),
        Path("C:/Windows/Fonts/tahoma.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/freefont/FreeSans.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            font_name = candidate.stem.replace(" ", "")
            if font_name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(font_name, str(candidate)))
            return font_name
    return "Helvetica"


def _render_with_bundled_python(markdown_path: Path, pdf_path: Path, title: str | None) -> Path:
    bundled_python = (
        Path.home()
        / ".cache"
        / "codex-runtimes"
        / "codex-primary-runtime"
        / "dependencies"
        / "python"
        / "python.exe"
    )
    if not bundled_python.exists():
        raise RuntimeError(
            "PDF dependencies are missing. Install reportlab or run with the bundled Codex Python runtime."
        )

    code = (
        "import sys; "
        "from pathlib import Path; "
        "from ptisim_competitive_bot.pdf_export import markdown_to_pdf; "
        "markdown_to_pdf(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] or None)"
    )
    env = dict(os.environ)
    env["PTISIM_PDF_BUNDLED"] = "1"
    subprocess.run(
        [str(bundled_python), "-c", code, str(markdown_path), str(pdf_path), title or ""],
        cwd=str(Path(__file__).resolve().parent.parent),
        env=env,
        check=True,
    )
    return pdf_path


def markdown_to_pdf(markdown_path: Path, pdf_path: Path | None = None, title: str | None = None) -> Path:
    markdown_path = Path(markdown_path)
    pdf_path = Path(pdf_path) if pdf_path else markdown_path.with_suffix(".pdf")
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        _ensure_reportlab()
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            ListFlowable,
            ListItem,
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )
    except Exception:
        if os.environ.get("PTISIM_PDF_BUNDLED") != "1":
            return _render_with_bundled_python(markdown_path, pdf_path, title)
        raise

    font_name = _register_font()
    styles = getSampleStyleSheet()
    normal = ParagraphStyle(
        "PTNormal",
        parent=styles["BodyText"],
        fontName=font_name,
        fontSize=9,
        leading=12,
        spaceAfter=5,
    )
    h1 = ParagraphStyle(
        "PTH1",
        parent=styles["Heading1"],
        fontName=font_name,
        fontSize=17,
        leading=21,
        spaceBefore=6,
        spaceAfter=10,
    )
    h2 = ParagraphStyle(
        "PTH2",
        parent=styles["Heading2"],
        fontName=font_name,
        fontSize=13,
        leading=16,
        spaceBefore=8,
        spaceAfter=6,
    )
    h3 = ParagraphStyle(
        "PTH3",
        parent=styles["Heading3"],
        fontName=font_name,
        fontSize=10.5,
        leading=13,
        spaceBefore=6,
        spaceAfter=4,
    )
    footer_style = ParagraphStyle(
        "PTFooter",
        parent=normal,
        fontSize=7,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#666666"),
    )

    def make_paragraph(text: str, style: ParagraphStyle = normal) -> Paragraph:
        return Paragraph(_clean_inline(text), style)

    def page_footer(canvas, doc) -> None:
        canvas.saveState()
        footer = Paragraph(f"{title or markdown_path.stem} - page {doc.page}", footer_style)
        _, height = footer.wrap(doc.width, 10 * mm)
        footer.drawOn(canvas, doc.leftMargin, 8 * mm)
        canvas.restoreState()

    lines = markdown_path.read_text(encoding="utf-8").splitlines()
    story = []
    index = 0

    while index < len(lines):
        line = lines[index].rstrip()
        stripped = line.strip()

        if not stripped:
            story.append(Spacer(1, 3))
            index += 1
            continue

        if stripped == "---":
            story.append(Spacer(1, 2))
            index += 1
            continue

        if stripped.startswith("|") and index + 1 < len(lines) and _is_separator_row(lines[index + 1]):
            header = _split_table_row(stripped)
            rows = [header]
            index += 2
            while index < len(lines) and lines[index].strip().startswith("|"):
                rows.append(_split_table_row(lines[index]))
                index += 1
            max_cols = max(len(row) for row in rows)
            normalized = [row + [""] * (max_cols - len(row)) for row in rows]
            table_data = [
                [Paragraph(_clean_inline(cell), normal) for cell in row]
                for row in normalized
            ]
            table = Table(table_data, repeatRows=1, hAlign="LEFT")
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDEFF3")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#111827")),
                        ("FONTNAME", (0, 0), (-1, -1), font_name),
                        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C8CDD6")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 4),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                        ("TOPPADDING", (0, 0), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ]
                )
            )
            story.append(table)
            story.append(Spacer(1, 6))
            continue

        if stripped.startswith("- "):
            items = []
            while index < len(lines) and lines[index].strip().startswith("- "):
                item_text = lines[index].strip()[2:]
                items.append(ListItem(make_paragraph(item_text), leftIndent=10))
                index += 1
            story.append(ListFlowable(items, bulletType="bullet", start="circle", leftIndent=14))
            story.append(Spacer(1, 4))
            continue

        if stripped.startswith("# "):
            story.append(make_paragraph(stripped[2:], h1))
        elif stripped.startswith("## "):
            story.append(make_paragraph(stripped[3:], h2))
        elif stripped.startswith("### "):
            story.append(make_paragraph(stripped[4:], h3))
        else:
            story.append(make_paragraph(stripped))
        index += 1

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        rightMargin=14 * mm,
        leftMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=18 * mm,
        title=title or markdown_path.stem,
        author="PT ISIM Competitive Bot",
    )
    doc.build(story, onFirstPage=page_footer, onLaterPages=page_footer)
    return pdf_path
