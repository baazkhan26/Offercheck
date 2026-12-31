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
