"""Large answers are sent gzipped, small ones as they are (SPEC.md §5.38)."""
import pandas as pd
from fastapi.testclient import TestClient

from api.main import GZIP_MINIMUM_BYTES, app
from api.routers import explorer

LARGE = "/api/explorer/data?page_size=60000"


def _large_selection(monkeypatch):
    df = pd.DataFrame({"country": ["Kenya"] * 5_000, "year": range(5_000), "co2": [1.5] * 5_000})
    monkeypatch.setattr(explorer, "_filter", lambda *args: (None, df))


def test_a_large_response_is_compressed_and_decodes_to_the_same_body(monkeypatch):
    _large_selection(monkeypatch)
    client = TestClient(app)
    packed = client.get(LARGE, headers={"Accept-Encoding": "gzip"})
    assert packed.status_code == 200
    assert packed.headers["content-encoding"] == "gzip"
    assert "accept-encoding" in packed.headers["vary"].lower()
    # The test client decodes the body; the length sent is the compressed one.
    assert int(packed.headers["content-length"]) < len(packed.content) / 4

    plain = client.get(LARGE, headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers
    assert int(plain.headers["content-length"]) == len(plain.content)
    assert packed.content == plain.content
    assert len(packed.json()["rows"]) == 5_000


def test_a_small_response_is_sent_as_it_is():
    resp = TestClient(app).get("/api/health", headers={"Accept-Encoding": "gzip"})
    assert resp.status_code == 200
    assert len(resp.content) < GZIP_MINIMUM_BYTES
    assert "content-encoding" not in resp.headers
