"""Fictional recruiters, third-party agencies and impersonation, with a fake search."""
import asyncio

import pytest

import produck
from verification import contacts

EMPLOYER = "Infosys"


def run(monkeypatch, email, row, name=None, affiliation=EMPLOYER, page="", down=False):
    async def fake(client, route_id, body=None, query=None):
        if down:
            raise produck.ProduckError("HTTP 500")
        return {"results": [{"url": "https://www.infosys.com/p", "highlights": [page]}] if page else []}

    monkeypatch.setattr(produck, "call", fake)
    text = f"I am {name}, from {affiliation}, hiring for {EMPLOYER}. Write to {email}"
    facts = {"name": name, "affiliation": affiliation, "designation": "Invented Title"}
    reference = {"primary": "infosys.com", "verified": True}
    rows = [{"domain": email.split("@")[1], "status": row, "reason": "r"}] if email else []
    result = asyncio.run(contacts.verify(None, text, facts, [email] if email else [], EMPLOYER, reference, rows))
    return result, {i["field"]: i["status"] for i in result["items"]}


@pytest.mark.parametrize("kwargs,overall", [
    ({"email": "asha@infosys.com", "row": "verified"}, "verified"),
    ({"email": "asha@gmail.com", "row": "mismatched"}, "unverified"),          # fictional recruiter
    ({"email": "a@brightstaff.com", "row": "mismatched", "affiliation": "Brightstaff"}, "unverified"),
    ({"email": "a@infosys-hr.com", "row": "mismatched"}, "mismatched"),        # impersonation
    ({"email": "", "row": ""}, "missing"),
    ({"email": "a@brightstaff.com", "row": "mismatched", "affiliation": "Brightstaff", "down": True}, "unavailable"),
])
def test_overall(monkeypatch, kwargs, overall):
    result, fields = run(monkeypatch, **kwargs)
    assert result["status"] == overall
    assert fields["designation"] == "missing"  # not in the message, so not accepted


def test_agency_listed_and_warned(monkeypatch):
    args = dict(email="a@brightstaff.com", row="mismatched", affiliation="Brightstaff")
    assert run(monkeypatch, page="Brightstaff is our authorised vendor.", **args)[1]["company affiliation"] == "verified"
    assert run(monkeypatch, page="Brightstaff is not an authorised vendor.", **args)[1]["company affiliation"] == "unverified"


def test_real_name_from_free_address(monkeypatch):
    result, fields = run(monkeypatch, "x@gmail.com", "mismatched", name="Asha Rao", page="Asha Rao leads hiring.")
    assert fields["recruiter name"] == "verified" and result["status"] != "verified"
    assert result["inconsistencies"]
