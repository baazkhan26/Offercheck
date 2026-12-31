from verification import engine


def build(fired=(), indicators=(), job="unavailable", sender="unknown"):
    item = {"status": "verified", "evidence": []}
    result = {"company_verification": {"status": sender, "sender_domains": [], "existence": item,
                                       "official_website": item, "careers_portal": item},
              "job_verification": {"status": job, "detail": "", "vacancy_url": None, "comparison": [],
                                   "extracted": {"compensation": None}, "checked_at": "t"},
              "contact_verification": {"status": "unverified", "items": [{"field": "email", "value": "a", "status": sender, "evidence_url": None,
                                                            "detail": ""}] if sender == "verified" else [], "checked_at": "t"},
              "pattern_analysis": {"status": "completed", "indicators": list(indicators)},
              "url_analysis": {"urls": []}, "checks": []}
    signals = {k: {"title": k, "detail": k, "source_url": None} for k in fired}
    return engine.assess(result, signals, True)


def ai(category):
    return {"category": category, "title": category, "severity": "high", "confidence": "high",
            "explanation": "x", "quote": "y"}


def test_same_concern_counted_once():
    assert build(["money"], [ai("payment")])["score"] == 50


def test_company_existing_is_not_verified():
    assert build()["verdict"] == "Unverified"
    assert build(job="strong_match", sender="verified")["verdict"] == "Verified"


def test_serious_warning_beats_positive_evidence():
    out = build(["money", "credentials"], job="strong_match", sender="verified")
    assert (out["verdict"], out["risk"], out["score"]) == ("Suspicious", "Critical", 100)


def test_ai_alone_is_capped():
    out = build(indicators=[ai(c) for c in ("payment", "no_evaluation", "unrealistic_pay")])
    assert (out["score"], out["risk"]) == (45, "Moderate")


def test_confidence_is_separate_and_missing_is_not_risk():
    assert build()["score"] == 0 and build()["confidence_score"] < build(sender="verified")["confidence_score"]
