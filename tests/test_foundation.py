"""Module isolation, odd provider replies and private logging."""
import logging

import pytest
from fastapi.testclient import TestClient

import extract
import main
import produck
from verification import links, recruiter

SECRET = "PRIVATE-WORDS"
TEXT = f"Acme is hiring interns, pay a registration fee of Rs 500. {SECRET}"


@pytest.fixture
def client(monkeypatch):
    async def facts(http, message):
        return extract.Facts(company_name="Acme")

    async def summary(http, findings):
        return "ok"

    async def empty(http, route_id, **parts):
        return {}

    monkeypatch.setattr(extract, "extract_facts", facts)
    monkeypatch.setattr(extract, "summarise", summary)
    monkeypatch.setattr(produck, "call", empty)
    return TestClient(main.app)


@pytest.mark.parametrize("reply", [
    {"results": [{"url": "https://acme.com"}], "data": [1]},
    {"results": [{"url": "https://x.com", "title": 7, "highlights": [None]}]},
    {"results": 5},
    {"results": [{"url": 5}]},
])
def test_odd_replies_do_not_crash(monkeypatch, client, reply):
    async def fake(http, route_id, **parts):
        return reply

    monkeypatch.setattr(produck, "call", fake)
    response = client.post("/api/check", json={"text": TEXT})
    assert response.status_code == 200 and response.json()["score"] == 50


@pytest.mark.parametrize("module,name", [(links, "Email and link domains"), (recruiter, "Recruiter check")])
def test_one_broken_module_leaves_the_rest(monkeypatch, client, module, name):
    def broken(*args):
        raise RuntimeError(SECRET)

    monkeypatch.setattr(module, "verify", broken)
    data = client.post("/api/check", json={"text": TEXT}).json()
    assert data["risk"] == "High"
    assert {"name": name, "status": "could_not_check",
            "detail": "This check failed unexpectedly: RuntimeError."} in data["checks"]


def test_logs_never_contain_the_message(monkeypatch, client, caplog):
    async def broken(*args, **kwargs):
        raise ValueError(TEXT)

    monkeypatch.setattr(extract, "extract_facts", broken)
    monkeypatch.setattr(extract, "summarise", broken)
    monkeypatch.setattr(produck, "call", broken)
    logger = logging.getLogger("offercheck")
    logger.addHandler(caplog.handler)
    try:
        assert client.post("/api/check", json={"text": "Mail hr@acme.com. " + TEXT}).status_code == 200
    finally:
        logger.removeHandler(caplog.handler)
    assert "ValueError" in caplog.text and SECRET not in caplog.text
