import pytest
from fastapi.testclient import TestClient

import extract
import main
import produck
import rules
import scoring


def test_levels():
    assert [scoring.risk_level(n) for n in (0, 20, 50)] == ["Low", "Medium", "High"]
    assert scoring.confidence(False, True, 0) == "Limited"


def test_matching():
    assert scoring.is_official("Infosys Technologies Ltd", "https://www.infosys.com/careers")
    assert not scoring.is_official("Infosys", "https://infosys-careers.com")
    assert scoring.domain_of("hr@mail.acme.co.in") == "acme.co.in"
    assert not scoring.is_scam_report("Acme", "Common job scams", "Acme")


def test_contacts():
    emails, links = extract.find_contacts("Mail hr.team@gmail.com or visit bit.ly/x1.")
    assert emails == ["hr.team@gmail.com"] and links == ["bit.ly/x1"]


def test_failed_services_do_not_crash(monkeypatch):
    async def facts(client, text):
        return extract.Facts(company_name="Nimbus Kite Labs", money_requested="pay Rs 999")

    async def broken(*args, **kwargs):
        raise produck.ProduckError("HTTP 500")

    monkeypatch.setattr(extract, "extract_facts", facts)
    monkeypatch.setattr(extract, "summarise", broken)
    monkeypatch.setattr(produck, "call", broken)
    client = TestClient(main.app)
    data = client.post("/api/check", json={"text": "Nimbus Kite Labs: pay Rs 999 to hr@gmail.com"}).json()
    assert data["risk"] == "High" and data["score"] == 65 and data["confidence"] == "Limited"
    assert any(c["status"] == "could_not_check" for c in data["checks"])
    assert client.post("/api/check", json={"text": "short"}).status_code == 422


def test_page_is_served():
    response = TestClient(main.app).get("/")
    assert response.status_code == 200 and "Check offer" in response.text


def test_bad_input():
    assert scoring.domain_of("http://[abc") == ""
    assert TestClient(main.app).post("/api/check", json={"text": " " * 40}).status_code == 422


SCENARIOS = [
    ("We pay a stipend of Rs 15,000 per month to all interns.", set()),
    ("The company will pay you Rs 20,000 and cover travel charges.", set()),
    ("To continue, you have to pay Rs 999 before joining.", {"money"}),
    ("Pay a registration fee of Rs 500 to confirm your internship seat.", {"money"}),
    ("Kindly share the OTP you received so we can verify your application.", {"credentials"}),
    ("Earn Rs 3000 per day. Just like YouTube videos. Message us on Telegram.", {"task_scam", "chat_app"}),
    ("You are directly selected. Confirm within 2 hours at bit.ly/abc123.", {"no_interview", "urgency", "short_link"}),
    ("We never ask for any fee or deposit. Your interview is on Monday.", set()),
    ("No registration fee is required. Please do not share your password with anyone.", set()),
    ("Thank you for applying. We would like to schedule an interview next week.", set()),
]


@pytest.mark.parametrize("text,expected", SCENARIOS)
def test_scenarios(text, expected):
    assert set(rules.scan(text)) == expected
