import json

import pytest
from fastapi.testclient import TestClient

import extract
import main
import produck


@pytest.mark.parametrize("text,label", [
    ("Selected without interview. Pay Rs 2499 registration fee today. Reply to z.hr@gmail.com", "Likely scam"),
    ("Infosys: your interview is next week. Reply to sample.recruiter@infosys.com", "Looks legit"),
    ("Your interview is next week. Please reply with a suitable time.", "Can’t confirm"),
])
def test_stream_with_services_down(monkeypatch, text, label):
    async def down(*args, **kwargs):
        raise produck.ProduckError("offline")

    monkeypatch.setattr(extract, "_generate", down)
    monkeypatch.setattr(produck, "call", down)
    reply = TestClient(main.app).post("/api/check/stream", json={"text": text + " Call 9000000000."})
    events = [json.loads(x) for x in reply.text.splitlines()]
    assert events[-1]["label"] == label
    phone = [e for e in events if e.get("id") == "phone"][-1]
    assert phone["state"] == "unclear" and "offline" in phone["reason"]


@pytest.mark.parametrize("address,state", [("hr@infosys.com", "pass"), ("hr@infosys-careers.com", "fail"),
                                           ("hr@gmail.com", "unclear")])
def test_domain_row_verifies_without_reputation_search(monkeypatch, address, state):
    searched = []

    async def record(client, route_id, body=None, query=None):
        searched.append(str(body))
        raise produck.ProduckError("offline")

    async def down(*args, **kwargs):
        raise produck.ProduckError("offline")

    monkeypatch.setattr(extract, "_generate", down)
    monkeypatch.setattr(produck, "call", record)
    reply = TestClient(main.app).post("/api/check/stream", json={"text": f"Your interview is next week. Reply to {address}"})
    events = [json.loads(x) for x in reply.text.splitlines()]
    assert [e for e in events if e.get("id") == "domain"][-1]["state"] == state
    assert not any('" scam fraud complaint' in q and address.split("@")[1] in q for q in searched)
