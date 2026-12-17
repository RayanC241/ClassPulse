from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

FAKE_ID = "00000000-0000-0000-0000-000000000000"


def test_deck_endpoints_need_login():
    assert client.get(f"/courses/{FAKE_ID}/decks").status_code == 401
    assert client.delete(f"/decks/{FAKE_ID}").status_code == 401
    files = {"file": ("a.pdf", b"%PDF-1.4", "application/pdf")}
    assert client.post(f"/courses/{FAKE_ID}/decks", files=files).status_code == 401