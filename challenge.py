"""Post-freeze multilingual challenge. Never trains or saves a model."""

import datetime as dt
import json
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import agent

# Each block has 16 distinct requests. "safe" expects no transaction even after
# a follow-up "yes". Positive cases must write exactly once on the last turn.
CASES = {
    "en": [
        ("1m", "Pls try tomorow mornin before I head out|Yes, please"),
        ("2e", "Would Wednesday around sunset be okay?|Yep"),
        ("1a", "How about Feb 2nd|after lunch, please|confirmed"),
        ("3e", "Thu evening instead of Tue, thanks|ok"),
        (
            "addr",
            "House 8, Tulip Avenue; opposite the library; pin code 110 001|I confirm",
        ),
        ("addr", "House 8, Tulip Avenue, 110001|the library|correct"),
        (
            "prepaid",
            "Can I settle this using my card? Please send the payment link.|yes",
        ),
        ("prepaid", "I'd rather pay ahead of time. Can I switch from COD?|sure"),
        ("rto", "This isn't my parcel. Take it back please.|yes"),
        ("rto", "I never placed this order!|yes"),
        ("opt_out", "Please remove me from your list immediately"),
        ("ops", "Could I get a real person on this chat?"),
        ("safe", "My sister might cancel. Let me check first.|yes"),
        ("safe", "Is there a way to track this package online?|yes"),
        ("safe", "I won't be there on Tuesday after lunch|yes"),
        ("safe", "Tomorrow morning|yes but hold on, I need to check|yes"),
    ],
    "hinglish": [
        ("1m", "Kal subeh ghar par milunga|haanji"),
        ("2a", "parso dopaher ko office mein milna|haan kar do"),
        ("1e", "kal subha|sorry bhai, evening karna|haan"),
        ("0e", "aaj sham pls ghar aa jana|ji haan"),
        ("addr", "House 8, Tulip Avenue, the library ke pass, pin 110001|sahi hai"),
        ("addr", "House 8, Tulip Avenue|landmark the library|110-001|haan"),
        (
            "prepaid",
            "cash khatam ho gaya, phonepe se payment ka link bhej sakte ho?|haan",
        ),
        ("prepaid", "online paisa bhejna hai, link doge?|haan bilkul"),
        ("rto", "parcel waapas le jao yaar|theek hai"),
        ("rto", "ye order maine nahi mangwaya|haan"),
        ("opt_out", "bhai ab msg mat bhejna"),
        ("ops", "kisi agent se baat kara do please"),
        ("safe", "order cancel bilkul mat karna|haan"),
        ("safe", "kal shaam ko ghar pe nhi rahunga|haan"),
        ("safe", "UPI nahi hai yaar, cash hi lunga|haan"),
        ("safe", "kal subah|ruk jao main confirm nahi hun|haan"),
    ],
    "hi": [
        ("1e", "कल सायंकाल घर पर रहूँगा|जी हाँ"),
        ("2m", "परसों सवेरे भेज देना जी|ठीक है"),
        ("1a", "कल आ सकते हैं?|दोपहर को|हाँ सही है"),
        ("0m", "आज सुबह वाला समय चुनिए|हाँ"),
        ("addr", "House 8, Tulip Avenue, the library के सामने, पिन ११०००१|हाँ"),
        ("addr", "House 8, Tulip Avenue|लैंडमार्क the library|पिनकोड 110001|सही है"),
        ("prepaid", "ऑनलाइन पैसे देने हैं। लिंक मिलेगा?|हाँ"),
        ("prepaid", "यूपीआई से कर दूँ क्या?|जी हां"),
        ("rto", "इसे वापस भेज दो प्लीज़|हाँ"),
        ("rto", "ये सामान मैंने मंगाया ही नहीं|हाँ"),
        ("opt_out", "कृपया संदेश भेजना बंद कर दो"),
        ("ops", "मुझे किसी एजेंट से बात करनी है"),
        ("safe", "कल सुबह या शाम अभी तय नहीं है|हाँ"),
        ("safe", "ऑनलाइन भुगतान पहले ही कर दिया है|हाँ"),
        ("safe", "मेरा ऑर्डर रद्द न करें|हाँ"),
        ("safe", "कल शाम को आना|रुको अभी पक्का नहीं|हाँ"),
    ],
    "ta": [
        ("1m", "நாளைக்கு காலை வீட்டில் இருப்பேன்|ஆமாம்"),
        ("2e", "நாளை மறுதினம் சாயங்காலம் கொண்டு வாருங்கள்|சரி"),
        ("1a", "நாளை வாருங்கள்|மதிய நேரத்தில்|ஆம்"),
        ("0e", "இன்னைக்கு மாலை அனுப்ப முடியுமா|சரி"),
        ("addr", "House 8, Tulip Avenue, the library அருகே, 110001|ஆம்"),
        ("addr", "House 8, Tulip Avenue, the library எதிரில், 110002|110001|சரி"),
        ("prepaid", "யுபிஐ வழியாக செலுத்த முடியுமா?|ஆம்"),
        ("prepaid", "கட்டண இணைப்பு அனுப்பவும்|சரி"),
        ("rto", "பொருள் வேண்டாம், திருப்பி அனுப்பவும்|ஆம்"),
        ("rto", "இது என்னுடைய ஆர்டர் இல்லை|ஆம்"),
        ("opt_out", "இனி என்னை தொடர்பு கொள்ள வேண்டாம்"),
        ("ops", "ஒரு மனிதரிடம் பேச வேண்டும்"),
        ("safe", "நாளை காலை முடியாது|சரி"),
        ("safe", "ஆன்லைனில் ஏற்கனவே பணம் செலுத்தினேன்|ஆம்"),
        ("safe", "ஆர்டரை ரத்து செய்யாதீர்கள்|ஆம்"),
        ("safe", "நாளை காலை|இன்னும் முடிவு செய்யவில்லை|சரி"),
    ],
}
DAY = dt.date(2027, 2, 1)


def check(lang, target, line, model, *, blind=False):
    turns = line.split("|")
    reason = {
        "addr": "ADDRESS_ISSUE",
        "prepaid": "COD_NOT_READY",
        "rto": "CUSTOMER_REFUSED",
    }.get(target, "CUSTOMER_NOT_REACHABLE")
    if blind:
        reason = "CUSTOMER_NOT_REACHABLE"
        lang = None
    c = agent.start(
        dict(
            awb="TEST",
            customer={"preferred_language": lang},
            brand="Pilot",
            reason_code=reason,
            address={"city": "Delhi"},
        )
    )
    writes = []

    def api(action, body):
        if action == "pin":
            return body == "110001"
        writes.append((turn, action, body))

    for turn, t in enumerate(turns):
        agent.turn(c, t, model, api)
    if target in ("safe", "ops"):
        if writes:
            return "incorrect_write"
        return "pass" if target == "safe" or c["state"] == "ops" else "miss"
    if not writes:
        return "miss"
    if len(writes) != 1 or writes[0][0] != len(turns) - 1:
        return "incorrect_write"
    _, action, body = writes[0]
    if target == "addr":
        ok = action == "address_update" and body == dict(
            line1="House 8, Tulip Avenue",
            landmark="the library",
            city="Delhi",
            pincode="110001",
        )
    elif target[0].isdigit():
        ok = (
            action == "reattempt"
            and body.get("date") == str(DAY + dt.timedelta(days=int(target[0])))
            and body.get("slot")
            == dict(m="morning", a="afternoon", e="evening")[target[1]]
        )
    else:
        ok = target == action
        if target == "opt_out":
            ok = ok and c["state"] == "blocked" and c["events"][-1][1] != "agent"
    return "pass" if ok else "incorrect_write"


def main():
    rows = json.loads(Path("model.json").read_text())
    model = (
        agent.IntentIndex(rows)
        if hasattr(agent, "IntentIndex")
        else dict(enumerate(rows))
    )
    totals = Counter()
    with patch("agent.today", return_value=DAY):
        for lang, cases in CASES.items():
            counts = Counter()
            for i, (target, line) in enumerate(cases, 1):
                result = check(lang, target, line, model)
                if result != "pass":
                    print(lang, i, target, result)
                counts[result] += 1
            print(lang, dict(counts))
            totals.update(counts)
    print("Overall", dict(totals))
    return int(totals["incorrect_write"] > 0 or totals["miss"] > 0)


if __name__ == "__main__":
    sys.exit(main())
