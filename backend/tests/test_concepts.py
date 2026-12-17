from fastapi.testclient import TestClient

from app.concepts import RawConcept, build_slide_text, clean_concepts
from app.main import app

client = TestClient(app)
FAKE_ID = "00000000-0000-0000-0000-000000000000"


def rc(name, prereqs=None):
    return RawConcept(name=name, summary="s", prerequisites=prereqs or [])


def test_dedupes_and_trims_names():
    out = clean_concepts([rc(" Joins "), rc("joins"), rc("Keys")])
    assert [c["name"] for c in out] == ["Joins", "Keys"]


def test_drops_self_and_unknown_prerequisites():
    out = clean_concepts([rc("A", ["A", "Nope"]), rc("B", ["a"])])
    assert out[0]["prereq_idx"] == []
    assert out[1]["prereq_idx"] == [0]


def test_breaks_prerequisite_loops():
    out = clean_concepts([rc("A", ["B"]), rc("B", ["A"])])
    assert sum(len(c["prereq_idx"]) for c in out) == 1


def test_caps_number_of_concepts():
    out = clean_concepts([rc(f"C{i}") for i in range(30)], max_concepts=12)
    assert len(out) == 12


def test_slide_text_skips_empty_slides():
    text = build_slide_text(["Intro", "", "Keys"])
    assert "[Slide 1]" in text and "[Slide 3]" in text and "[Slide 2]" not in text


def test_concept_endpoints_need_login():
    assert client.post(f"/decks/{FAKE_ID}/extract").status_code == 401
    assert client.get(f"/decks/{FAKE_ID}/concepts").status_code == 401