from fastapi.testclient import TestClient

import extract
import main
import produck
import scoring


def test_levels():
    assert scoring.risk_level(0, True) == "Low"
    assert scoring.risk_level(20, True) == "Medium"
    assert scoring.risk_level(50, False) == "High"
    assert scoring.risk_level(0, False) == "Not enough information"
    assert scoring.risk_level(10, True, message_analysed=False) == "Not enough information"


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
    assert data["risk"] == "High" and data["score"] == 65
    assert any(c["status"] == "could_not_check" for c in data["checks"])
    assert client.post("/api/check", json={"text": "short"}).status_code == 422


def test_page_is_served():
    response = TestClient(main.app).get("/")
    assert response.status_code == 200 and "Check offer" in response.text


def test_bad_input():
    assert scoring.domain_of("http://[abc") == ""
    assert TestClient(main.app).post("/api/check", json={"text": " " * 40}).status_code == 422
