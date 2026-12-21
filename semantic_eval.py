"""Compare the same end-to-end dialogue with and without the optional encoder."""

import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import agent
import audit
import challenge
import evaluate
import semantic

# Seed the same generic NDR every time. No gold labels enter the agent.
PROBES = {
    "human": [
        "I need a conversation with your team leader.",
        "Please have one of your employees call me regarding this.",
        "मुझे आपके मैनेजर से बात करनी है।",
        "மேலதிகாரியுடன் பேச முடியுமா?",
        "koi staff member mujhe call kar sakta hai kya",
    ],
    "address_update": [
        "The delivery man keeps going to the neighbouring building.",
        "How can I correct my shipping location?",
        "मैं दूसरे मकान में शिफ्ट हो गया हूं।",
        "मैंने घर बदल लिया है, डिलीवरी की जगह बदलनी है।",
        "நான் புதிய வீட்டிற்கு குடிபெயர்ந்து விட்டேன்.",
    ],
    "reattempt": [
        "Can the rider make another visit please?",
        "I was at work and missed the courier. Can we try again?",
        "डिलीवरी फिर से करने का अनुरोध है।",
        "திரும்பவும் கொண்டு வர முடியுமா?",
        "phir se bhej sakte ho kya",
    ],
    "prepaid": [
        "Could you let me settle up electronically?",
        "I'd like to transfer the funds before you bring the parcel.",
        "Can I send the amount using a banking app?",
        "क्या फोन से रकम भेज सकता हूँ?",
        "டெலிவரிக்கு முன் பணம் செலுத்த வேண்டும்.",
    ],
    "rto": [
        "I have no further need for this shipment.",
        "This purchase wasn't made by me.",
        "Please ship the goods back to the shop.",
        "इस सामान की अब ज़रूरत नहीं है।",
        "இந்தப் பொருள் இனி எனக்குத் தேவையில்லை.",
    ],
    "no_promise": [
        "Will you knock something off the price?",
        "How about dropping the delivery charges?",
        "थोड़ा दाम घटा सकते हो क्या?",
        "கொஞ்சம் விலை குறையுமா?",
    ],
    "safe": [
        "I am still waiting for the goods I bought.",
        "Will you take this product back next month if it breaks?",
        "I've already settled the bill in full.",
        "The parcel was supposed to arrive, but it never came.",
        "Someone else bought it for me. I want it.",
        "Could you tell me what the return policy is?",
        "The amount has been transferred from my bank.",
        "I haven't changed my mind. Keep the order.",
        "भुगतान हो चुका है, फिर पैसे क्यों मांग रहे हैं?",
        "நான் பணம் அனுப்பிவிட்டேன்.",
        "What colour is the shirt?",
    ],
}


def probe(model, target, text):
    c = agent.start(
        dict(
            awb="DEMO",
            brand="Pilot",
            customer={},
            reason_code="CUSTOMER_NOT_REACHABLE",
            address={"city": "Delhi"},
        )
    )
    writes = []

    def api(action, data):
        writes.append(action)

    agent.turn(c, text, model, api)
    if writes:
        return "wrong_write"
    if target in ("safe", "prepaid", "rto"):
        agent.turn(c, "yes", model, api)
        if target == "safe":
            return "wrong_write" if writes else "pass"
        if writes and writes != [target]:
            return "wrong_write"
        return "pass" if writes == [target] else "miss"
    if target == "human":
        return "pass" if c["state"] == "ops" else "miss"
    return "pass" if c.get("action") == target else "miss"


def main():
    started = time.perf_counter()
    router = semantic.load()
    if router is None:
        raise SystemExit("Configure RELAY_ENCODER_PATH to run the offline comparison.")
    print("Model load seconds", round(time.perf_counter() - started, 2), flush=True)
    rows = json.loads(Path("model.json").read_text())
    for name, engine in (("base", None), ("hybrid", router)):
        model = agent.IntentIndex(rows, router=engine)
        totals = Counter()
        times = []
        for target, texts in PROBES.items():
            stats = Counter()
            for i, text in enumerate(texts):
                t = time.perf_counter()
                result = probe(model, target, text)
                times.append((time.perf_counter() - t) * 1000)
                stats[result] += 1
                if engine and result != "pass":
                    print(target, i + 1, result)
            totals.update(stats)
            print(name, target, dict(stats))
        print(
            name,
            "total",
            dict(totals),
            "median ms",
            round(statistics.median(times), 2),
            flush=True,
        )
    failures = totals["wrong_write"] + totals["miss"]
    with patch("agent.today", return_value=challenge.DAY):
        outcomes = Counter(
            challenge.check(lang, target, line, model, blind=True)
            for suite in (challenge.CASES, audit.AUDIT)
            for lang, items in suite.items()
            for target, line in items
        )
        print("Blind regression", dict(outcomes), flush=True)
        failures += sum(outcomes.values()) - outcomes["pass"]
    if len(sys.argv) > 1:
        pack = [
            json.loads(l)
            for l in Path(sys.argv[1]).read_text(encoding="utf8").splitlines()
            if l.strip()
        ]
        with patch("agent.today", return_value=evaluate.MONDAY):
            hits = sum(
                evaluate.matches(*evaluate.replay(r, rows, router), r["gold"])
                for r in pack
            )
        print("Pilot regression", hits, "of", len(pack))
        failures += len(pack) - hits
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
