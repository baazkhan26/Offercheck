"""Regression offers with no external evidence, then the same offers with added details."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import extract
import main
import produck

OFFERS = json.loads((Path(__file__).parent.parent / "evaluation" / "regression.json").read_text())["offers"]


@pytest.fixture
def check(monkeypatch):
    async def down(*args, **kwargs):
        raise produck.ProduckError("offline")

    monkeypatch.setattr(extract, "_generate", down)
    monkeypatch.setattr(produck, "call", down)
    return lambda text: TestClient(main.app).post("/api/check", json={"text": text}).json()["assessment"]


@pytest.mark.parametrize("text", OFFERS)
def test_text_only_is_unverified(check, text):
    out = check(text)
    assert out["verdict"] == "Unverified" and out["authenticity_confidence"] == 0
    assert out["limited_warning"] and "Sender email address" in out["missing_information"]
    assert "VERIFIED" not in [v for k, v in out["states"].items() if k != "Company exists"]


@pytest.mark.parametrize("extra", [" Write to hr@infosys-careers.com", " Contact hr@lnfosys.com",
                                   " Apply at http://192.0.2.5/apply"])
def test_added_inconsistency_is_detected(check, extra):
    out = check(OFFERS[0] + extra)
    assert out["verdict"] == "Suspicious" and "FAILED" in out["states"].values()


def test_details_are_recorded_but_not_trusted(check):
    out = check(OFFERS[0] + " I am Asha Rao. Job ID: INF-20931. Email asha@gmail.com")
    assert out["available"]["Job reference number"] and not out["limited_warning"]
    assert out["authenticity_confidence"] == 0
