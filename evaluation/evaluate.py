"""Score the integrated system on labelled cases. Default is offline: Gemini and Produck unavailable.
`--live` uses the real services (credits) and records time per step and failed checks."""
import asyncio
import collections
import json
import logging
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent.parent))
import extract  # noqa: E402
import main  # noqa: E402
import produck  # noqa: E402

LIVE = "--live" in sys.argv
TIMES = collections.defaultdict(list)


def timed(owner, name):
    original = getattr(owner, name)

    async def wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            return await original(*args, **kwargs)
        finally:
            TIMES[owner.__name__.split(".")[-1]].append(time.perf_counter() - start)
    setattr(owner, name, wrapper)


async def down(*args, **kwargs):
    raise produck.ProduckError("offline evaluation")


async def run():
    if not LIVE:
        logging.disable(logging.CRITICAL)
        extract._generate, produck.call = down, down
    for owner, name in ((main.company, "verify"), (main.vacancy, "verify"), (main.contacts, "verify"),
                        (main.patterns, "analyse"), (main.urls, "analyse")):
        timed(owner, name)
    cases = json.loads(Path(__file__).with_name("dataset.json").read_text())
    counts, wrong, failed = collections.Counter(), [], collections.Counter()
    async with httpx.AsyncClient(timeout=30) as client:
        for case in cases:
            start = time.perf_counter()
            out = await main.analyse(client, case["text"])
            TIMES["whole check"].append(time.perf_counter() - start)
            said = out["assessment"]["verdict"] == "Suspicious"
            real = case["label"] == "scam"
            counts[(real, said)] += 1
            failed.update(c["name"] for c in out["checks"] if c["status"] == "could_not_check")
            if real != said:
                wrong.append(f"- {'MISSED' if real else 'FALSE ALARM'} [{case['category']}] score {out['score']}: {case['text']}")
    tp, fn, fp, tn = counts[True, True], counts[True, False], counts[False, True], counts[False, False]
    ratio = lambda a, b: a / b if b else 0.0
    p, r = ratio(tp, tp + fp), ratio(tp, tp + fn)
    print(f"Mode: {'live' if LIVE else 'offline (no AI, no web)'}; {len(cases)} cases ({tp + fn} scam, {fp + tn} genuine)\n")
    print(f"| | Flagged | Not flagged |\n|---|---|---|\n| Scam | {tp} | {fn} |\n| Genuine | {fp} | {tn} |\n")
    for label, value in (("Accuracy", ratio(tp + tn, len(cases))), ("Precision", p), ("Recall", r),
                         ("F1", ratio(2 * p * r, p + r)), ("False positive rate", ratio(fp, fp + tn)),
                         ("False negative rate", ratio(fn, fn + tp))):
        print(f"- {label}: {value:.1%}")
    print("\n" + "\n".join(wrong) + "\n\nSeconds (mean / max):")
    for name, values in TIMES.items():
        print(f"- {name}: {sum(values) / len(values):.3f} / {max(values):.3f}")
    print("\nChecks that could not run:", dict(failed))


asyncio.run(run())
