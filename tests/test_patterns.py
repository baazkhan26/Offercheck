"""Pipeline rules with scripted AI replies. These do not measure the AI's judgement."""
import asyncio
import json

from verification import patterns

TEXT = "We are pleased to confirm your appointment. Kindly remit the refundable equipment deposit of Rs 8,000."


def indicator(category="payment", quote="remit the refundable equipment deposit", severity="high"):
    return {"category": category, "quote": quote, "severity": severity, "confidence": "high", "explanation": "x"}


def run(monkeypatch, items):
    async def fake(client, text, context):
        return json.dumps({"indicators": items})
    monkeypatch.setattr(patterns, "ask", fake)
    return asyncio.run(patterns.analyse(None, TEXT, {}))


def test_invented_quote_is_dropped(monkeypatch):
    report = run(monkeypatch, [indicator(quote="send your bank password")])
    assert not report["indicators"] and report["dropped"] == 1


def test_bad_reply_is_unavailable(monkeypatch):
    async def fake(client, text, context):
        return "not json"
    monkeypatch.setattr(patterns, "ask", fake)
    assert asyncio.run(patterns.analyse(None, TEXT, {}))["status"] == "unavailable"
