"""Existing, expired, fictional and unavailable vacancies, with fake services."""
import asyncio

import pytest

import produck
from verification import vacancy

PORTAL = "https://careers.example.com"
JOB = PORTAL + "/job/1"
OPEN = "Location: Pune\nEmployment type: Full-time\n"


def run(monkeypatch, title="Data Analyst", page=OPEN, found="Data Analyst", down=False, portal=True, location="Pune"):
    async def fake(client, route_id, body=None, query=None):
        if down:
            raise produck.ProduckError("HTTP 500")
        if route_id.startswith("exa"):
            return {"results": [{"url": JOB, "title": found}] if found else []}
        return {"data": {"markdown": page}}

    monkeypatch.setattr(produck, "call", fake)
    offer = {"title": title, "company": "Example", "location": location, "department": None,
             "employment_type": "full-time", "compensation": None}
    careers = {"status": "verified", "url": PORTAL} if portal else {"status": "unknown", "url": None}
    return asyncio.run(vacancy.verify(None, offer, careers))


@pytest.mark.parametrize("kwargs,status", [
    ({}, "strong_match"),
    ({"location": "Delhi"}, "partial_match"),
    ({"page": OPEN + "This job has expired."}, "closed"),
    ({"page": OPEN + "Apply by: 1 March 2020"}, "closed"),
    ({"title": "Chief Moon Officer"}, "not_found"),
    ({"found": None}, "unavailable"),
    ({"down": True}, "unavailable"),
    ({"portal": False}, "unavailable"),
])
def test_status(monkeypatch, kwargs, status):
    result = run(monkeypatch, **kwargs)
    assert result["status"] == status
    assert result["searched"] or not result["vacancy_url"]
