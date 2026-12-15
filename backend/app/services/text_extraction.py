import io

import docx
from pypdf import PdfReader

from app.core.exceptions import ValidationAppError


def extract_text(content: bytes, filename: str) -> str:
    """PDF/DOC/DOCX -> plain text, for handing to the AI extraction prompt.
    Legacy .doc is out of scope for pure-Python parsing; callers should
    reject it at upload time with a clear message (see api/v1/resumes.py)."""
    lower = filename.lower()
    if lower.endswith(".pdf"):
        return _extract_pdf(content)
    if lower.endswith(".docx"):
        return _extract_docx(content)
    raise ValidationAppError(f"Unsupported resume format for text extraction: {filename}")


def _extract_pdf(content: bytes) -> str:
    reader = PdfReader(io.BytesIO(content))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages).strip()


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _paragraph_text(p) -> str:
    """The text of one w:p (tabs become spaces, line breaks stay), leaving out anything inside a text box -
    those paragraphs are read on their own by _walk."""
    parts: list[str] = []

    def rec(el) -> None:
        for ch in el:
            if ch.tag == _W + "txbxContent":
                continue
            if ch.tag == _W + "t" and ch.text:
                parts.append(ch.text)
            elif ch.tag == _W + "tab":
                parts.append("  ")
            elif ch.tag in (_W + "br", _W + "cr"):
                parts.append("\n")
            rec(ch)

    rec(p)
    return "".join(parts)


def _walk(container, lines: list[str]) -> None:
    """Every block of text in reading order: body paragraphs, table cells (a table row becomes one line, its cells
    joined by ' | '), content controls and text boxes. Resumes often keep Education or Skills in a table or a box,
    which reading only the body paragraphs would miss."""
    for child in container:
        tag = child.tag
        if tag == _W + "p":
            own = _paragraph_text(child).strip()
            if own:
                lines.append(own)
            for box in child.iter(_W + "txbxContent"):
                _walk(box, lines)
        elif tag == _W + "tbl":
            for row in child.iter(_W + "tr"):
                cells = []
                for cell in row.findall(_W + "tc"):
                    sub: list[str] = []
                    _walk(cell, sub)
                    text = " ".join(x for x in sub if x).strip()
                    if text:
                        cells.append(text)
                if cells:
                    lines.append(" | ".join(cells))
        elif tag in (_W + "sdt", _W + "sdtContent", _W + "customXml", _W + "smartTag"):
            _walk(child, lines)


def _extract_docx(content: bytes) -> str:
    document = docx.Document(io.BytesIO(content))
    lines: list[str] = []
    # headers first (some templates put the name and contact line there), then the body, then footers
    for section in document.sections:
        _walk(section.header._element, lines)
    _walk(document.element.body, lines)
    for section in document.sections:
        _walk(section.footer._element, lines)

    # Word stores some content twice (a text box and its fallback); drop immediate repeats and blank lines.
    out: list[str] = []
    for line in lines:
        if line.strip() and (not out or out[-1] != line):
            out.append(line)
    return "\n".join(out).strip()
