import io

import pymupdf
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_SLIDES = 100


def detect_kind(filename: str, data: bytes) -> str | None:
    name = filename.lower()
    if name.endswith(".pdf") and data[:5] == b"%PDF-":
        return "pdf"
    if name.endswith(".pptx") and data[:4] == b"PK\x03\x04":
        return "pptx"
    return None


def parse_pdf(data: bytes) -> list[str]:
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return [page.get_text().strip() for page in doc]


def _shape_text(shape) -> list[str]:
    out: list[str] = []
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        for child in shape.shapes:
            out.extend(_shape_text(child))
    elif getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        out.append(shape.text_frame.text.strip())
    elif getattr(shape, "has_table", False) and shape.has_table:
        for row in shape.table.rows:
            out.append(" | ".join(cell.text.strip() for cell in row.cells))
    return out


def parse_pptx(data: bytes) -> list[str]:
    prs = Presentation(io.BytesIO(data))
    slides: list[str] = []
    for slide in prs.slides:
        parts: list[str] = []
        for shape in slide.shapes:
            parts.extend(_shape_text(shape))
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                parts.append("Notes: " + notes)
        slides.append("\n".join(p for p in parts if p).strip())
    return slides


def parse_slides(kind: str, data: bytes) -> list[str]:
    return parse_pdf(data) if kind == "pdf" else parse_pptx(data)