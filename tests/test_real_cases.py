"""Genuine promotion that must not be flagged, and the same brand used by a scam."""
import pytest
from fastapi.testclient import TestClient

import extract
import main
import produck

PROMO = """From: Team Unstop <noreply@unstop.news>
2.5L Cash Prize + Internship Opportunities with Tata Group! Participate in the Tata Crucible Campus Quiz.
Top 4 finalists get a chance to intern. Taj vouchers worth up to Rs 50,000. T&C apply.
[PARTICIPATE NOW](https://api-03.moengage.com/v1/emailclick?q=abc)"""
SCAM = "From: unstop.hr@gmail.com You are selected by Unstop. Pay a registration fee of Rs 999 today."


@pytest.mark.parametrize("text,risk", [(PROMO, "Low"), (SCAM, "Critical")])
def test_case(monkeypatch, text, risk):
    async def facts(client, message):
        return extract.Facts(company_name="Unstop")

    async def fake(client, route_id, **parts):
        if route_id.startswith("exa"):
            return {"results": [{"url": "https://unstop.com", "title": "Unstop job scam warning"}]}
        return {"data": []}

    async def summary(client, findings):
        return "ok"

    monkeypatch.setattr(extract, "extract_facts", facts)
    monkeypatch.setattr(extract, "summarise", summary)
    monkeypatch.setattr(produck, "call", fake)
    assert TestClient(main.app).post("/api/check", json={"text": text}).json()["risk"] == risk
