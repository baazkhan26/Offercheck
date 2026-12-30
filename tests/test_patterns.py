"""Pipeline rules with scripted AI replies. These do not measure the AI's judgement."""
import asyncio
import json

from verification import patterns

TEXT = "We are pleased to confirm your appointment. Kindly remit the refundable equipment deposit of Rs 8,000."


def indicator(category="payment", quote="remit the refundable equipment deposit", severity="high"):
    return {"category": category, "quote": quote, "severity": severity, "confidence": "high", "explanation": "x"}


def run(monkeypatch, items, risk="Low"):
    async def fake(client, text, context):
        return json.dumps({"indicators": items})
    monkeypatch.setattr(patterns, "ask", fake)
    report = asyncio.run(patterns.analyse(None, TEXT, {}))
    result = {"risk": risk}
    patterns.escalate(result, report)
    return report, result["risk"]


def test_professional_scam_is_raised(monkeypatch):
    items = [indicator(), indicator("no_evaluation", "pleased to confirm your appointment")]
    assert run(monkeypatch, items)[1] == "Medium"


def test_one_indicator_or_legitimate_does_not_raise(monkeypatch):
    assert run(monkeypatch, [indicator()])[1] == "Low"
    assert run(monkeypatch, [])[1] == "Low"


def test_invented_quote_is_dropped(monkeypatch):
    report, _ = run(monkeypatch, [indicator(quote="send your bank password")])
    assert not report["indicators"] and report["dropped"] == 1


def test_bad_reply_is_unavailable(monkeypatch):
    async def fake(client, text, context):
        return "not json"
    monkeypatch.setattr(patterns, "ask", fake)
    assert asyncio.run(patterns.analyse(None, TEXT, {}))["status"] == "unavailable"
