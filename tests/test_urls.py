"""Reserved or harmless addresses only; redirects and threat results are simulated."""
import asyncio

import pytest

from verification import urls

REF = {"verified": True, "domains": {"infosys.com"}}


def check(url, lookalikes=None):
    return asyncio.run(urls.analyse(None, f"Apply here: {url} today", REF, lookalikes or {}))["urls"][0]


@pytest.mark.parametrize("url,verdict", [
    ("https://www.infosys.com/careers", "safe_indicator"),
    ("https://fictional-employer.example/apply", "unknown"),   # HTTPS proves nothing
    ("https://bit.ly/abc123", "suspicious"),
    ("http://192.168.0.1/login", "suspicious"),
    ("https://infosys.com@evil.example/x", "suspicious"),
    ("https://files.example/offer.apk", "suspicious"),
    ("javascript:alert(1)", "suspicious"),
])
def test_verdicts(url, verdict):
    assert check(url)["verdict"] == verdict


def test_lookalike():
    host = "infosys-careers.example"
    assert check(f"https://{host}", {host: "imitates infosys.com"})["verdict"] == "suspicious"


@pytest.mark.parametrize("url", ["http://127.0.0.1", "http://2130706433", "http://localhost/a",
                                 "http://[::1]/", "http://x.internal", "http://example.com:8080"])
def test_non_public_addresses(url):
    assert urls.parse(url)[2] is False


def test_nothing_opened_by_default_and_redirect_checked(monkeypatch):
    opened = []

    async def follow(client, url):
        opened.append(url)
        return "http://169.254.169.254/latest"

    monkeypatch.setattr(urls, "follow", follow)
    monkeypatch.delenv("URL_FOLLOW_REDIRECTS", raising=False)
    check("https://bit.ly/abc")
    assert not opened
    monkeypatch.setenv("URL_FOLLOW_REDIRECTS", "1")
    for unsafe in ("http://10.0.0.1/", "https://a.example/x.exe", "https://a.example/?token=1"):
        check(unsafe)
    assert not opened
    assert "Redirects to a private or unusual address." in check("https://bit.ly/abc")["findings"]


def test_malicious_only_from_threat_source(monkeypatch):
    async def listed(url):
        return {"status": "malicious", "detail": "simulated"}

    monkeypatch.setattr(urls, "threat_lookup", listed)
    assert check("https://malware.example")["verdict"] == "malicious"
