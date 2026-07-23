from __future__ import annotations

import re
from pathlib import Path


DEFAULT_TEMPLATE_PATH = Path(__file__).parent / "data" / "templates" / "report_template.docx"

PT_RED = "E30613"
PT_DARK_RED = "B00000"
BODY_COLOR = "1F2328"
MUTED_COLOR = "6B7280"

LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
INLINE_RE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")


def _clear_document_body(document) -> None:
    body = document._element.body
    for child in list(body):
        if child.tag.endswith("sectPr"):
            continue
        body.remove(child)


def _style_name(document, preferred: str, fallback: str | None = None) -> str | None:
    names = {style.name for style in document.styles}
    if preferred in names:
        return preferred
    if fallback and fallback in names:
        return fallback
    return None


def _remove_style_element(style, tag: str) -> None:
    from docx.oxml.ns import qn

    for parent_name in ("w:pPr", "w:rPr"):
        parent = style.element.find(qn(parent_name))
        if parent is None:
            continue
        for child in list(parent):
            if child.tag == qn(tag):
                parent.remove(child)


def _set_style_color(style, color_hex: str) -> None:
    if style is None or not hasattr(style, "font"):
        return
    from docx.shared import RGBColor

    style.font.color.rgb = RGBColor.from_string(color_hex)


def _set_paragraph_border(paragraph, color_hex: str = PT_RED, size: str = "8") -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    paragraph_properties = paragraph._p.get_or_add_pPr()
    borders = paragraph_properties.find(qn("w:pBdr"))
    if borders is None:
        borders = OxmlElement("w:pBdr")
        paragraph_properties.append(borders)
    bottom = borders.find(qn("w:bottom"))
    if bottom is None:
        bottom = OxmlElement("w:bottom")
        borders.append(bottom)
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), size)
    bottom.set(qn("w:space"), "8")
    bottom.set(qn("w:color"), color_hex)


def _set_cell_fill(cell, color_hex: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    properties = cell._tc.get_or_add_tcPr()
    shading = properties.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        properties.append(shading)
    shading.set(qn("w:fill"), color_hex)


def _set_table_borders_none(table) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    table_properties = table._tbl.tblPr
    borders = table_properties.find(qn("w:tblBorders"))
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        table_properties.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = borders.find(qn(f"w:{edge}"))
        if element is None:
            element = OxmlElement(f"w:{edge}")
            borders.append(element)
        element.set(qn("w:val"), "nil")


def _configure_report_styles(document) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt

    def force_white_background(background_element) -> None:
        background_element.set(qn("w:color"), "FFFFFF")
        for attr in ("w:themeColor", "w:themeTint", "w:themeShade"):
            background_element.attrib.pop(qn(attr), None)

    section = document.sections[0]
    section.top_margin = Inches(0.55)
    section.right_margin = Inches(0.65)
    section.bottom_margin = Inches(0.55)
    section.left_margin = Inches(0.65)

    for style_name in ("Normal", "List Bullet"):
        if style_name not in document.styles:
            continue
        style = document.styles[style_name]
        _set_style_color(style, BODY_COLOR)
        style.font.name = "Arial"
        style.font.size = Pt(10.5)
        style.paragraph_format.space_after = Pt(5)
        style.paragraph_format.line_spacing = 1.08

    heading_specs = {
        "Title": (PT_DARK_RED, 30, 0, 14),
        "Heading 1": (PT_DARK_RED, 20, 16, 8),
        "Heading 2": (PT_DARK_RED, 14, 10, 5),
        "Heading 3": (PT_DARK_RED, 11.5, 8, 4),
    }
    for style_name, (color_hex, size, before, after) in heading_specs.items():
        if style_name not in document.styles:
            continue
        style = document.styles[style_name]
        _set_style_color(style, color_hex)
        style.font.name = "Arial"
        style.font.size = Pt(size)
        style.font.bold = True
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        _remove_style_element(style, "w:shd")
        _remove_style_element(style, "w:pBdr")

    document_background = document._element.find(qn("w:background"))
    if document_background is None:
        document_background = OxmlElement("w:background")
        document._element.insert(0, document_background)
    force_white_background(document_background)


def _add_brand_block(document) -> None:
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches, Pt, RGBColor

    table = document.add_table(rows=1, cols=2)
    table.autofit = False
    _set_table_borders_none(table)
    table.columns[0].width = Inches(0.62)
    table.columns[1].width = Inches(5.85)

    logo_cell, text_cell = table.rows[0].cells
    logo_cell.width = Inches(0.62)
    text_cell.width = Inches(5.85)
    _set_cell_fill(logo_cell, PT_RED)

    logo_paragraph = logo_cell.paragraphs[0]
    logo_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    logo_paragraph.paragraph_format.space_before = Pt(1)
    logo_paragraph.paragraph_format.space_after = Pt(1)
    logo_run = logo_paragraph.add_run("pt")
    logo_run.bold = True
    logo_run.font.name = "Arial"
    logo_run.font.size = Pt(20)
    logo_run.font.color.rgb = RGBColor.from_string("FFFFFF")

    text_paragraph = text_cell.paragraphs[0]
    text_paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    text_paragraph.paragraph_format.space_after = Pt(0)
    top = text_paragraph.add_run("Market Intelligence Team")
    top.bold = True
    top.font.name = "Arial"
    top.font.size = Pt(9)
    top.font.color.rgb = RGBColor.from_string(BODY_COLOR)
    text_paragraph.add_run("\n")
    bottom = text_paragraph.add_run("OT/ICS security weekly report")
    bottom.font.name = "Arial"
    bottom.font.size = Pt(8)
    bottom.font.color.rgb = RGBColor.from_string(MUTED_COLOR)

    spacer = document.add_paragraph()
    spacer.paragraph_format.space_after = Pt(10)


def _add_inline_markdown(paragraph, text: str) -> None:
    position = 0
    for match in INLINE_RE.finditer(text):
        if match.start() > position:
            paragraph.add_run(text[position : match.start()])

        token = match.group(0)
        link_match = LINK_RE.fullmatch(token)
        if link_match:
            _add_hyperlink(paragraph, link_match.group(1), link_match.group(2))
        elif token.startswith("**") and token.endswith("**"):
            run = paragraph.add_run(token[2:-2])
            run.bold = True
        elif token.startswith("`") and token.endswith("`"):
            run = paragraph.add_run(token[1:-1])
            run.font.name = "Courier New"
        else:
            paragraph.add_run(token)
        position = match.end()

    if position < len(text):
        paragraph.add_run(text[position:])


def _add_hyperlink(paragraph, text: str, url: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.opc.constants import RELATIONSHIP_TYPE as RT

    relationship_id = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship_id)

    run = OxmlElement("w:r")
    run_properties = OxmlElement("w:rPr")

    color = OxmlElement("w:color")
    color.set(qn("w:val"), PT_DARK_RED)
    run_properties.append(color)

    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    run_properties.append(underline)

    run.append(run_properties)
    text_element = OxmlElement("w:t")
    text_element.text = text
    run.append(text_element)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def _add_paragraph(document, text: str, style: str | None = None) -> None:
    paragraph = document.add_paragraph(style=style)
    _add_inline_markdown(paragraph, text)
    if style == _style_name(document, "Title"):
        _set_paragraph_border(paragraph, PT_RED, "10")


def _add_bullet(document, text: str) -> None:
    style = _style_name(document, "List Bullet")
    paragraph = document.add_paragraph(style=style)
    _add_inline_markdown(paragraph, text)


def markdown_to_docx(
    markdown_path: Path,
    docx_path: Path | None = None,
    template_path: Path | None = None,
    title: str | None = None,
) -> Path:
    try:
        from docx import Document
    except ModuleNotFoundError as exc:
        raise RuntimeError("Install python-docx to export Word reports: python -m pip install python-docx") from exc

    markdown_path = Path(markdown_path)
    docx_path = Path(docx_path) if docx_path else markdown_path.with_suffix(".docx")
    template_path = Path(template_path) if template_path else DEFAULT_TEMPLATE_PATH
    docx_path.parent.mkdir(parents=True, exist_ok=True)

    document = Document(str(template_path)) if template_path.exists() else Document()
    _clear_document_body(document)
    _configure_report_styles(document)
    _add_brand_block(document)

    if title:
        document.core_properties.title = title

    lines = markdown_path.read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].rstrip()
        stripped = line.strip()

        if not stripped:
            index += 1
            continue

        if stripped.startswith("- "):
            while index < len(lines) and lines[index].strip().startswith("- "):
                _add_bullet(document, lines[index].strip()[2:])
                index += 1
            continue

        if stripped.startswith("# "):
            _add_paragraph(document, stripped[2:], _style_name(document, "Title"))
        elif stripped.startswith("## "):
            _add_paragraph(document, stripped[3:], _style_name(document, "Heading 1"))
        elif stripped.startswith("### "):
            _add_paragraph(document, stripped[4:], _style_name(document, "Heading 2"))
        elif stripped.startswith("#### "):
            _add_paragraph(document, stripped[5:], _style_name(document, "Heading 3"))
        else:
            _add_paragraph(document, stripped, _style_name(document, "Normal"))
        index += 1

    document.save(str(docx_path))
    return docx_path
