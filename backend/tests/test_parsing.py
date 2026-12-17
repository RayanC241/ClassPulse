import io

import pymupdf
from pptx import Presentation

from app.parsing import detect_kind, parse_pdf, parse_pptx


def make_pptx(texts: list[str]) -> bytes:
    prs = Presentation()
    for t in texts:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = t
        slide.placeholders[1].text = "Body of " + t
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def make_pdf(texts: list[str]) -> bytes:
    doc = pymupdf.open()
    for t in texts:
        page = doc.new_page()
        if t:
            page.insert_text((72, 72), t)
    data = doc.tobytes()
    doc.close()
    return data


def test_detect_kind():
    assert detect_kind("a.pdf", make_pdf(["x"])) == "pdf"
    assert detect_kind("a.pptx", make_pptx(["x"])) == "pptx"
    assert detect_kind("a.docx", b"PK\x03\x04") is None
    assert detect_kind("fake.pdf", b"not really a pdf") is None


def test_parse_pptx():
    slides = parse_pptx(make_pptx(["Normalization", "Joins"]))
    assert len(slides) == 2
    assert "Normalization" in slides[0]
    assert "Body of Joins" in slides[1]


def test_parse_pdf():
    slides = parse_pdf(make_pdf(["Indexing", "Keys"]))
    assert len(slides) == 2
    assert "Indexing" in slides[0]


def test_blank_pdf_page_is_empty_string():
    slides = parse_pdf(make_pdf(["Hello", ""]))
    assert slides[0] != ""
    assert slides[1] == ""