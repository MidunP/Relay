"""Fresh paraphrases written after candidate 1d24528. Human review is still needed."""

import json
from collections import Counter
from pathlib import Path

import agent
import semantic
from semantic_eval import probe

CASES = {
    "human": [
        "Could you put me in touch with the person in charge?",
        "मुझे आपके किसी कर्मचारी की सहायता चाहिए।",
        "manager ko bolo mujhe phone kare",
        "உங்கள் குழுவில் யாராவது என்னை அழைக்க முடியுமா?",
    ],
    "address_update": [
        "The location you have for my delivery is out of date.",
        "सामान किसी और के दरवाजे पर पहुंच रहा है।",
        "naye ghar ka pata update karwana hai",
        "எனது புதிய வீட்டுக்கு அனுப்ப வேண்டும்.",
    ],
    "reattempt": [
        "Would it be possible to arrange for the courier to come again?",
        "मैं बाहर था, एक बार और भेज सकते हैं क्या?",
        "driver ko phir se bhej dena",
        "மறுபடியும் டெலிவரி செய்யுங்கள்.",
    ],
    "rto": [
        "Send this consignment back to the vendor, please.",
        "मुझे इस चीज की कोई जरूरत नहीं है।",
        "ye parcel mera nahin hai, dukandar ko lauta dijiye",
        "இது எனக்கு தேவை இல்லை. கடைக்குத் திருப்பிவிடுங்கள்.",
    ],
    "prepaid": [
        "Can I transfer the money in advance of the drop?",
        "मैं अभी फोन के जरिए भुगतान करना चाहता हूं।",
        "bank se amount abhi transfer karna hai",
        "இப்போது பணத்தைச் செலுத்த முடியுமா?",
    ],
    "no_promise": [
        "I would accept it for a lower price.",
        "देर हो गई है, कुछ पैसे कम कीजिए।",
        "thoda price kam kar do",
        "விலையில் சலுகை கொடுங்கள்.",
    ],
    "safe": [
        "I still intend to accept it. Please don't ship it back.",
        "Can you verify the bank transfer I made this morning?",
        "Our security guard took the goods for me. Thanks.",
        "I'm wondering why you sent my parcel back.",
        "पैसे दे चुका हूँ, अब कुछ करना है क्या?",
        "abhi paise bhej diye hain account check karo",
        "எனக்கு பொருள் வேண்டும். திருப்பி அனுப்பாதீர்கள்.",
        "We've already picked this up from the depot.",
    ],
}


def main():
    rows = json.loads(Path("model.json").read_text())
    router = semantic.load()
    if router is None:
        raise SystemExit("Set RELAY_ENCODER_PATH first.")
    for name, engine in (("base", None), ("hybrid", router)):
        model = agent.IntentIndex(rows, router=engine)
        counts = Counter()
        for target, texts in CASES.items():
            for index, text in enumerate(texts, 1):
                result = probe(model, target, text)
                counts[result] += 1
                if engine and result != "pass":
                    print(target, index, result)
        print(name, dict(counts))
    return int(counts["wrong_write"] > 0 or counts["miss"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
