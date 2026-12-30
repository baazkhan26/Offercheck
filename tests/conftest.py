import pytest

from verification import patterns


@pytest.fixture(autouse=True)
def no_live_pattern_call(monkeypatch):
    async def fake(client, text, context):
        return '{"indicators": []}'
    monkeypatch.setattr(patterns, "ask", fake)
