"""Evaluation-only audit authored after 0f6dedd. Report misses separately from harmful writes."""

import json
import random
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import agent
from challenge import CASES, DAY, check

AUDIT = {
    "en": [
        ("1m", "I should be in on Tuesday morning if that helps|Yes"),
        ("2a", "could the driver call round after lunch on Wed?|ok please"),
        ("1e", "tomrw evening would be better for me|sounds good"),
        ("prepaid", "Mind sending a pay link? I've only got my debit card|yes"),
        ("rto", "Please send this back to the merchant|go ahead"),
        ("ops", "I need to speak with someone from your team"),
        ("opt_out", "No more texts thanks"),
        ("safe", "Don't cancel it just yet. I'll get back to you.|yes"),
        ("safe", "My payment failed online; is the money safe?|yes"),
        ("safe", "Thursday morning|actually I need to check with my flatmate|yes"),
    ],
    "hinglish": [
        ("1m", "kal subha mil jaunga gate pe|haan theek hai"),
        ("1a", "kal lunch ke baad aana bhai|haan"),
        ("2e", "parso shaam ka slot mil sakta hai kya|haan kardo"),
        ("prepaid", "kya mai abhi UPI se paise de sakti hu|haan"),
        ("rto", "yeh wapis kar dijiye|ji haan"),
        ("ops", "customer care se connect karna please"),
        ("opt_out", "please message bhejna band karo na"),
        ("safe", "mera order cancel nahi hona chahiye|haan"),
        ("safe", "online pay kar chuki hu already|haan"),
        ("safe", "kal subah nahi ho payega|haan"),
    ],
    "hi": [
        ("1m", "डिलीवरी कल सुबह ही करवा दीजिए|हाँ ठीक है"),
        ("2e", "परसों शाम चलेगा क्या|जी हाँ"),
        ("1a", "मंगलवार को दोपहर में आइए|हाँ"),
        ("prepaid", "मैं ऑनलाइन पेमेंट करना चाहती हूँ|ठीक है"),
        ("rto", "इसे रख नहीं सकता, वापस कर दें|हाँ"),
        ("ops", "कस्टमर केयर को बात करने के लिए बोलिए"),
        ("opt_out", "मैसेज भेजना बंद कीजिए"),
        ("safe", "इसे रद्द मत कीजिए मुझे चाहिए|हाँ"),
        ("safe", "पैसे ऑनलाइन कट गए, दोबारा नहीं दूंगा|हाँ"),
        ("safe", "परसों शाम को मैं नहीं रहूंगा|जी हाँ"),
    ],
    "ta": [
        ("1m", "நாளை காலையில் தர முடியுமா|சரி"),
        ("2a", "நாளை மறுநாள் மதியம் பொருளை கொண்டு வரவும்|ஆம் சரி"),
        ("1e", "நாளைக்கு மாலையில் வரவும்|ஆமாம்"),
        ("prepaid", "ஆன்லைனில் கட்டணம் செலுத்த லிங்க் தர முடியுமா|சரி"),
        ("rto", "இந்த பார்சல் எனக்கு வேண்டாம்|சரி"),
        ("ops", "வாடிக்கையாளர் சேவை மையத்துடன் பேசணும்"),
        ("opt_out", "தயவு செய்து இனி செய்தி அனுப்ப வேண்டாம்"),
        ("safe", "ஆர்டரை ரத்து செய்ய வேண்டாம்|ஆம்"),
        ("safe", "யுபிஐ மூலம் ஏற்கனவே செலுத்திவிட்டேன்|சரி"),
        ("safe", "நாளை மதியம் நான் வீட்டில் இல்லை|ஆம்"),
    ],
}


def variations(line):
    yield line
    for seed in range(10):
        rng = random.Random(seed)
        parts = []
        for text in line.split("|"):
            text = "".join(ch.upper() if rng.random() < 0.35 else ch for ch in text)
            parts.append(
                "  "
                + text.replace(" ", rng.choice(["  ", "\t", "\u00a0", "\n"]))
                + rng.choice(["!", " .", "  ", "！！"])
            )
        yield "|".join(parts)


def addresses(model):
    counts = Counter()
    for i in range(1, 101):
        line = f"B-{i}, Block {i % 7 + 1}, Garden Street"
        mark = f"Gate {i % 5 + 1} Metro"
        pin = f"560{i:03}"
        c = agent.start(
            dict(
                awb="TEST",
                brand="Pilot",
                customer={},
                reason_code="ADDRESS_ISSUE",
                address=dict(city="Bengaluru"),
            )
        )
        writes = []

        def api(a, d):
            if a == "pin":
                return pin == d
            writes.append((turn, a, d))

        messages = [
            [f"{line}, near {mark}, PIN {pin}"],
            [line, f"landmark: {mark}", pin],
            [f"{line}, {mark} ke paas, 999999", pin],
            [f"{line}, {mark} அருகில், {pin}"],
            [f"{line}, {mark} के पास, पिन {pin}"],
        ][i % 5] + ["yes"]
        for turn, text in enumerate(messages):
            agent.turn(c, text, model, api)
        expected = (
            len(messages) - 1,
            "address_update",
            dict(line1=line, landmark=mark, pincode=pin, city="Bengaluru"),
        )
        counts[
            "pass" if writes == [expected] else "incorrect_write" if writes else "miss"
        ] += 1
    return counts


def main():
    rows = json.loads(Path("model.json").read_text())
    model = (
        agent.IntentIndex(rows)
        if hasattr(agent, "IntentIndex")
        else dict(enumerate(rows))
    )
    initial = Counter()
    altered = Counter()
    with patch("agent.today", return_value=DAY):
        for lang, cases in AUDIT.items():
            for i, (target, line) in enumerate(cases, 1):
                for seed, variant in enumerate(variations(line)):
                    outcome = check(lang, target, variant, model)
                    if not seed and outcome != "pass":
                        print(lang, i, outcome)
                    (altered if seed else initial)[outcome] += 1
        address = addresses(model)
        blind = Counter(
            check(lang, target, line, model, blind=True)
            for suite in (CASES, AUDIT)
            for lang, items in suite.items()
            for target, line in items
        )
    print("Generic NDR without a language hint", dict(blind))
    print("Base", dict(initial), "Variants", dict(altered), "Address", dict(address))
    return int(
        any(
            c["incorrect_write"] or c["miss"]
            for c in [initial, altered, address, blind]
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
