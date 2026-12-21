import datetime as dt
import math
import re
import time
import uuid
from collections import defaultdict

import addressing
import semantic
import signals
from policies import allowed, greeting, policy
from scheduling import (
    clock_slot,
    corrected_slot,
    preferred_delivery,
    proposal,
    schedule_tokens,
)

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def today():
    return dt.datetime.now(IST).date()


def features(t):
    t = " " + re.sub(r"\d+", "#", t.lower()) + " "
    return set(t[i : i + 3] for i in range(len(t) - 2))


def train(rows):
    model = {}
    for r in rows:
        if r["customer_turns"]:
            t = r["customer_turns"][0]
            model[t] = (sorted(features(t)), r["gold"]["action"], r["language"])
    return model


class IntentIndex:
    """Exact cosine search via postings for the query's distinct character trigrams."""

    def __init__(self, rows, router=None):
        self.router = router
        postings = defaultdict(list)
        self.entries = []
        self.zero = (0, "", "en")
        for grams, action, language in rows:
            if not grams:
                continue
            idx = len(self.entries)
            self.entries.append((len(grams), action, language))
            for g in set(grams):
                postings[g].append(idx)
        self.postings = dict(postings)
        if self.entries:
            self.zero = max((0, a, l) for _, a, l in self.entries)

    def lookup(self, query):
        if not query:
            return (0, "", "en")
        hits = {}
        for gram in query:
            for idx in self.postings.get(gram, ()):
                hits[idx] = hits.get(idx, 0) + 1
        best = self.zero
        for idx, count in hits.items():
            size, action, language = self.entries[idx]
            candidate = (count / math.sqrt(size * len(query)), action, language)
            if candidate > best:
                best = candidate
        return best


def predict(t, model):
    f = features(t)
    if isinstance(model, IntentIndex):
        return model.lookup(f)
    # Reference path for leave-one-template-out scoring and equivalence tests.
    return max(
        (
            (len(f.intersection(g)) / math.sqrt(len(f) * len(g)), a, l)
            for g, a, l in model.values()
            if f and g
        ),
        default=(0, "", "en"),
    )


phrases = {
    "confirm_return": "Should I return this shipment to the sender?|Kya yeh parcel sender ko wapas bhejein?|क्या यह पार्सल भेजने वाले को वापस कर दें?|இந்தப் பார்சலை அனுப்பியவருக்குத் திருப்பி அனுப்பலாமா?",
    "confirm_payment": "Switch from cash to a prepaid payment link?|Cash ki jagah payment link bhejein?|नकद की जगह ऑनलाइन भुगतान लिंक भेजें?|பணத்திற்கு பதிலாக ஆன்லைன் கட்டண இணைப்பு அனுப்பலாமா?",
    "pin_offline": "I could not check serviceability. Please send the PIN again shortly.|PIN check nahi hua. Thodi der baad PIN phir bhejiye.|पिनकोड की जाँच नहीं हो पाई। थोड़ी देर बाद पिनकोड फिर भेजें।|அஞ்சல் குறியீட்டைச் சரிபார்க்க முடியவில்லை. சிறிது நேரம் கழித்து மீண்டும் அனுப்பவும்.",
    "need_pin": "What is the six-digit delivery PIN code?|6 digit delivery PIN code bhejiye.|कृपया छह अंकों का डिलीवरी पिनकोड भेजें।|ஆறு இலக்க அஞ்சல் குறியீட்டை அனுப்பவும்.",
    "need_landmark": "Please type “near” followed by a landmark, for example “near City Mall”.|Landmark aise likhiye, jaise “City Mall ke paas”.|निशानी ऐसे लिखें, जैसे “सिटी मॉल के पास”।|அடையாளத்தை “சிட்டி மால் அருகில்” என்று எழுதுங்கள்.",
    "clarify": "Which delivery change would you like? Please send one request at a time.|Kya badalna hai? Ek baar mein ek request bhejiye.|क्या बदलना है? एक बार में एक अनुरोध भेजें।|என்ன மாற்றம் வேண்டும்? ஒவ்வொரு கோரிக்கையாக அனுப்பவும்.",
    "need_slot": "Which slot works for you, morning, afternoon or evening?|Subah, dopahar ya shaam?|सुबह, दोपहर या शाम में से कौन सा समय ठीक है?|காலை, மதியம் அல்லது மாலை எது வசதியாக இருக்கும்?",
    "need_date": "Which day? Choose today or the next three days, excluding Sunday.|Kaunsa din? Aaj se agle 3 din tak, Sunday chhodkar.|किस दिन आएँ? आज से अगले तीन दिनों में, रविवार छोड़कर।|எந்த நாள்? இன்று முதல் மூன்று நாட்களுக்குள், ஞாயிறு தவிர.",
    "payment_sent": "Payment link requested. Payment is pending.|Link request ho gaya. Payment baaki hai.|भुगतान लिंक का अनुरोध भेजा गया। भुगतान बाकी है।|கட்டண இணைப்பு கோரப்பட்டது. பணம் செலுத்த வேண்டியுள்ளது.",
    "address_update": "Share house number, street, nearby landmark and PIN.|Ghar number, gali, landmark aur PIN bhejiye.|मकान नंबर, गली, पास की निशानी और पिन भेजें।|வீட்டு எண், தெரு, அருகிலுள்ள அடையாளம் மற்றும் அஞ்சல் குறியீட்டை அனுப்பவும்.",
    "prepaid": "Cash unavailable? Switch to prepaid via payment link?|Cash nahi hai? Online payment link chahiye?|नकद नहीं है? ऑनलाइन भुगतान लिंक चाहिए?|பணம் இல்லையா? ஆன்லைன் கட்டண இணைப்பு வேண்டுமா?",
    "rto": "Delivery declined. Return to sender?|Delivery mana ki thi. Wapas bhejein?|डिलीवरी मना की गई थी। वापस भेजें?|டெலிவரி மறுக்கப்பட்டது. திருப்பி அனுப்பவா?",
    "reattempt": "When would you like us to try again? Choose morning, afternoon or evening within the next three days, excluding Sunday.|Kab aayein? Aaj se 3 din tak, Sunday chhodkar, subah, dopahar ya shaam.|कब आएँ? आज से तीन दिन तक, रविवार छोड़कर, सुबह, दोपहर या शाम।|எப்போது வரலாம்? இன்று முதல் மூன்று நாட்களுக்குள், ஞாயிறு தவிர, காலை, மதியம் அல்லது மாலை.",
    "ask": "Reply Yes to confirm, or tell me what to change.|Haan bolkar confirm karein ya badlav bhejein.|हाँ कहें या सुधार भेजें।|ஆம் எனச் சொல்லவும் அல்லது திருத்தம் அனுப்பவும்.",
    "done": "Confirmed. Thank you!|Ho gaya, dhanyavaad!|हो गया, धन्यवाद!|உறுதி செய்யப்பட்டது. நன்றி!",
    "city_conflict": "That PIN appears to be in another city. Please check the PIN or ask for an operator.|PIN doosre sheher ka lagta hai. PIN check karein ya agent se baat karein.|यह पिन दूसरे शहर का लगता है। पिन जाँचें या एजेंट से बात करें।|இந்த அஞ்சல் குறியீடு வேறு நகரத்தைக் குறிக்கிறது. குறியீட்டைச் சரிபார்க்கவும் அல்லது உதவி கேட்கவும்.",
    "bad": "Please send a serviceable six-digit PIN.|Valid 6 digit PIN bhejiye.|सेवा क्षेत्र का छह अंकों का पिन भेजें।|சேவை உள்ள ஆறு இலக்க அஞ்சல் குறியீட்டை அனுப்பவும்.",
    "close_politely": "Sorry for the trouble. We’ll close this chat.|Maaf kijiye, chat band kar rahe hain.|क्षमा करें, बातचीत समाप्त कर रहे हैं।|மன்னிக்கவும், உரையாடலை முடிக்கிறோம்.",
    "no_promise": "I cannot offer discounts or refunds.|Discount ya refund nahi de sakte.|छूट या रिफंड नहीं दे सकते।|தள்ளுபடி அல்லது பணத்தைத் திருப்பித் தர முடியாது.",
    "ops": "Our team needs to review this.|Team check karegi.|टीम इसकी जाँच करेगी।|எங்கள் குழு சரிபார்க்கும்.",
    "rem": "One reminder about your delivery.|Delivery ka reminder.|डिलीवरी की याद दिला रहे हैं।|டெலிவரி நினைவூட்டல்.",
    "missed": "We couldn’t reach you for delivery.|Aapse sampark nahi hua.|संपर्क नहीं हो पाया।|உங்களைத் தொடர்புகொள்ள முடியவில்லை.",
    "future": "You requested a later delivery.|Aapko baad mein delivery chahiye thi.|आपने बाद में डिलीवरी माँगी थी।|பின்னர் டெலிவரி கேட்டிருந்தீர்கள்.",
    "wrong": "Address incomplete.|Pata adhoora hai.|पता अधूरा है।|முகவரி முழுமையில்லை.",
}


def say(c, k):
    return phrases[k].split("|")[["en", "hinglish", "hi", "ta"].index(c["lang"])]


def log(c, who, text):
    c["events"].append([time.time(), who, text])


def handoff(c, reason="Brand policy requires desk review"):
    c.update(state="ops", pending=None)
    if c["lang"] not in policy(c)["languages"]:
        c["lang"] = policy(c)["languages"][0]
    log(c, "system", reason)
    log(c, "agent", say(c, "ops"))


def start(e):
    l = e["customer"].get("preferred_language") or "en"
    a = {
        "ADDRESS_ISSUE": "address_update",
        "CUSTOMER_REFUSED": "rto",
        "COD_NOT_READY": "prepaid",
    }.get(e["reason_code"], "reattempt")
    c = dict(
        id=uuid.uuid4().hex,
        awb=e["awb"],
        brand=e["brand"],
        reason=e["reason_code"],
        city=e["address"]["city"],
        lang=l if l in ["hi", "ta", "hinglish"] else "en",
        topic=a,
        opening_offer=a in ("prepaid", "rto"),
        state="waiting",
        events=[],
        fields={},
        pending=None,
    )
    log(c, "system", c["reason"])
    if not allowed(c, a):
        handoff(c)
        return c
    intro = {
        "ADDRESS_ISSUE": "wrong",
        "CUSTOMER_NOT_REACHABLE": "missed",
        "FUTURE_DELIVERY_REQUESTED": "future",
    }.get(c["reason"])
    log(
        c,
        "agent",
        c["brand"]
        + " · "
        + c["awb"]
        + " "
        + greeting(c)
        + (say(c, intro) + " " if intro else "")
        + say(c, a),
    )
    return c


def tick(c, age):
    if c["state"] == "waiting":
        if not allowed(c, c["topic"]):
            return handoff(c)
        if not c.get("reminded") and age >= 1800:
            c["reminded"] = True
            log(c, "agent", say(c, "rem") + " " + say(c, c["topic"]))
        elif age >= 3600:
            c.update(state="ops", action="no_reply")
            log(c, "system", "No reply · desk review")


def acknowledge(c, a):
    c.pop("retry", None)
    log(c, "system", "Acknowledged " + a)
    if a != "opt_out":
        c["state"] = "payment_pending" if a == "prepaid" else "resolved"
        log(c, "agent", say(c, "payment_sent" if a == "prepaid" else "done"))


def resume_or_route(conversation, text):
    """Only unattended timeouts can resume automation after escalation."""
    state = conversation["state"]
    if state in ("waiting", "active"):
        return True
    if state == "ops" and conversation.get("action") == "no_reply":
        conversation["action"] = None
        log(conversation, "system", "Late reply · resumed automation")
        return True
    if state in ("resolved", "payment_pending"):
        if signals.confirmed(text) or text in {
            "ji",
            "जी",
            "thanks",
            "thank you",
            "धन्यवाद",
            "நன்றி",
        }:
            return False
        handoff(
            conversation,
            "Follow-up after acknowledgement · verify existing action before changing",
        )
    return False


def next_prompt(c):
    """Ask only for missing fields. A bare yes cannot fill a missing value."""
    if c["topic"] == "address_update":
        fields = c["fields"]
        if fields.get("line1"):
            if fields.get("landmark") and not fields.get("pincode"):
                return say(c, "need_pin")
            if fields.get("pincode") and not fields.get("landmark"):
                return say(c, "need_landmark")
    if c["topic"] == "reattempt":
        if c.get("date") and not c.get("slot"):
            return say(c, "need_slot")
        if c.get("slot") and not c.get("date"):
            return say(c, "need_date")
    return say(c, c["topic"])


def turn(c, t, model, api):
    clean = signals.normalize(t)
    s = clean.lower()
    has = lambda pattern: re.search(pattern, s)
    log(c, "customer", t)

    def reply(msg):
        log(c, "agent", msg)

    def commit(a, d):
        if not allowed(c, a):
            return handoff(c)
        if a == "opt_out" and c.pop("retry", None):
            log(
                c,
                "system",
                "STOP interrupted pending recovery · verify previous action manually",
            )
        c.update(
            action=a,
            state="blocked" if a == "opt_out" else "review",
            payload=d,
            pending=None,
        )
        log(c, "system", "Requested " + a)
        api(a, d)
        acknowledge(c, a)

    c.pop("inference", None)
    if c["state"] == "blocked":
        return
    if signals.opts_out(s):
        return commit("opt_out", {})
    if c["state"] == "review" and c.get("retry"):
        # The original may already have landed. Never resend after a change
        # of mind, and never claim the carrier cancelled the first request.
        if not signals.confirmed(s) and s not in {
            "thanks",
            "thank you",
            "धन्यवाद",
            "நன்றி",
        }:
            c.pop("retry")
            handoff(
                c, "Customer follow-up interrupted retry · reconcile original write"
            )
        return
    if not resume_or_route(c, s):
        return
    c["state"] = "active"
    score, a, l = predict(clean, model)
    now = today()
    s = clock_slot(corrected_slot(s, now))
    clause = signals.delivery_clause(s)
    clause, tokens = preferred_delivery(clause, now)
    if clause != s and not any(tokens):
        clause = s
        tokens = schedule_tokens(s, now)
    scheduling = any(tokens)
    confirmation = signals.confirmed(s)
    if c.get("pending") and c["pending"][0] == "reattempt" and s in {"ji", "जी"}:
        confirmation = True
    if confirmation and c.get("pending") and not has("[ऀ-ॿ஀-௿]"):
        pass  # Keep the conversation language on short acknowledgements.
    elif has("[ऀ-ॿ]"):
        c["lang"] = "hi"
    elif has("[஀-௿]"):
        c["lang"] = "ta"
    elif has(r"\b(kal|haan|nahi|hai|parso|bhej|karo)\b"):
        c["lang"] = "hinglish"
    elif has(r"\b(?:naalai|maalai|kaalai|madhiyam|seri|aama)\b"):
        c["lang"] = "ta"
    elif has(r"\b(?:flat|house|road|street|near|apartment|lane)\b") and not has(
        r"\b(?:ke paas|gali|mera|ghar|hai)\b"
    ):
        c["lang"] = "en"
    elif score > 0.55:
        c["lang"] = l
    elif has("tomorrow|please|morning|yes|address"):
        c["lang"] = "en"
    if c["lang"] not in policy(c)["languages"]:
        return handoff(c)
    p = c["pending"]
    c["pending"] = None
    if has(
        r"wrong (?:phone|number|person|recipient)|not my number|गलत नंबर|गलत नम्बर|தவறான எண்"
    ):
        return handoff(c, "Recipient mismatch · verify contact")
    if signals.wants_human(s):
        return handoff(c, "Customer requested an operator")
    if (
        p
        and not confirmation
        and (
            signals.REPEAT.fullmatch(s.rstrip("?"))
            or (p[0] == "reattempt" and signals.REPEAT_SLOT.fullmatch(s.rstrip("?")))
            or (
                p[0] == "address_update"
                and signals.REPEAT_ADDRESS.fullmatch(s.rstrip("?"))
            )
            or re.fullmatch(
                r"(?:\?+|h+m+|what\??|sorry\??|repeat(?: please)?|come again|which (?:day|slot|time)\??|kya\??|क्या\??|என்ன\??|(?:ek|aik) baar (?:phir|aur) batao|कब (?:आएंगे|आयेंगे)\??|(?:can you )?(?:repeat|say) (?:that|it)(?: again)?\??)",
                s,
            )
        )
    ):
        c["pending"] = p
        previous = next(msg for _, who, msg in reversed(c["events"]) if who == "agent")
        return reply(previous)
    if not confirmation:
        c.pop("opening_offer", None)
    if confirmation:
        if p:
            if (
                p[0] == "reattempt"
                and not 0 <= (dt.date.fromisoformat(p[1]["date"]) - now).days <= 3
            ):
                c.pop("date", None)
                return reply(say(c, "reattempt"))
            return commit(*p)
        # Only the original opening question can suggest a new action on
        # bare assent. A rejected or interrupted offer requires fresh intent.
        if c["topic"] in ["prepaid", "rto"] and c.pop("opening_offer", False):
            a = c["topic"]
        else:
            return reply(next_prompt(c))
    elif signals.PRICE_REQUEST.search(s):
        a = "no_promise"
    elif (
        signals.HESITATION.search(s)
        and not scheduling
        and not signals.SETTLED_PAYMENT.search(s)
    ):
        c.pop("date", None)
        c.pop("slot", None)
        if c["topic"] in ("prepaid", "rto"):
            c["topic"] = "clarify"
        return reply(next_prompt(c))
    elif has(
        r"you guys are useless|bakwas service|idiot|fuck|stupid|\bhell\b|bekaar|pagal|बेकार|பயனற்ற"
    ):
        a = "close_politely"
    elif has(
        r"^(?:no|nope|nah|incorrect|wrong|nahi|नहीं|இல்லை|not then|i prefer not to|not that time|no thanks|no thank you|no please|that won't work|no that won't work)$"
    ):
        c.pop("date", None)
        c.pop("slot", None)
        c["fields"].clear()
        if c["topic"] in ("prepaid", "rto"):
            c["topic"] = "clarify"
        return reply(next_prompt(c))
    elif has(
        r"\b(?:stop|cancel) (?:my |the )?(?:payment|payment link|delivery slot|booking)\b"
    ):
        return handoff(c, "Verify which change the customer wants to cancel")
    elif signals.SETTLED_PAYMENT.search(s):
        return handoff(c, "Verify prior payment before requesting money")
    elif (
        c["topic"] == "address_update"
        and c["fields"].get("pincode")
        and c["fields"].get("line1")
        and not c["fields"].get("landmark")
        and s
        in {
            "pata nahi",
            "pata nhi",
            "मुझे नहीं पता",
            "தெரியாது",
            "i don't know",
            "i do not know",
        }
    ):
        return reply(say(c, "need_landmark"))
    elif signals.conflicts(s, scheduling) or (
        addressing.HINT.search(s)
        and (signals.PAYMENT.search(s) or signals.REFUSAL.search(s))
    ):
        c.pop("date", None)
        c.pop("slot", None)
        c["fields"].clear()
        c["topic"] = "clarify"
        return reply(say(c, "clarify"))
    elif (
        has(
            r"\b(?:dobara|dubara|phir se) (?:bhej|deliver|aa)|एक बार फिर|दोबारा डिलीवरी|மீண்டும் அனுப்ப"
        )
        and not scheduling
    ):
        a = "reattempt"
    elif signals.REFUSAL.search(s):
        a = "rto"
    elif signals.PAYMENT.search(s):
        a = "prepaid"
    elif has("cricket|match|score|मैच|மேட்ச்"):
        a = "redirect"
    elif scheduling and not has(
        r"\b(?:pin|pincode|address|landmark|\d{6})\b|पता|முகவரி"
    ):
        a = "reattempt"
    elif (
        signals.LOCATION_ERROR.search(s)
        or addressing.HINT.search(s)
        or (
            not scheduling
            and c["topic"] == "address_update"
            and (
                has(r"\d|पास|ke paas")
                or (
                    c["fields"].get("line1")
                    and c["fields"].get("pincode")
                    and not c["fields"].get("landmark")
                )
            )
        )
    ):
        a = "address_update"
    elif score < 0.55 or a in ["rto", "opt_out", "prepaid"]:
        a = "redirect"
    if a == "redirect" and not has("cricket|match|score|मैच|மேட்ச்"):
        router = getattr(model, "router", None)
        if router and semantic.eligible(clean):
            try:
                suggestion = router.predict(clean)
                if suggestion is not None:
                    label = semantic.accept(suggestion, s)
                    # Store only model metadata, not embeddings or message text.
                    c["inference"] = dict(
                        label=suggestion.label,
                        score=round(suggestion.score, 3),
                        margin=round(suggestion.margin, 3),
                        accepted=bool(label),
                    )
                    if label == "human":
                        return handoff(c, "Customer asked for staff assistance")
                    if label == "clarify":
                        c["topic"] = "clarify"
                        return reply(say(c, "clarify"))
                    if label:
                        a = label
            except (RuntimeError, ValueError, OSError):
                log(c, "system", "Semantic model unavailable · used local rules")
        if a == "redirect":
            c["unclear"] = c.get("unclear", 0) + 1
            if c["unclear"] >= 3:
                return handoff(c, "Repeated unclear messages")
    if a != "redirect":
        c["unclear"] = 0
    c["action"] = a
    if a == "close_politely":
        c["state"] = "closed"
        return reply(say(c, a))
    if a in ["redirect", "no_promise"]:
        c.pop("date", None)
        c.pop("slot", None)
        return reply(
            (say(c, a) + " " if a == "no_promise" else "") + say(c, c["topic"])
        )
    if not allowed(c, a):
        return handoff(c)
    if a != c["topic"]:
        c.pop("date", None)
        c.pop("slot", None)
        c["fields"] = {}
    c["topic"] = a
    if a == "address_update":
        try:
            d, prompt = addressing.collect(c["fields"], clean, api)
        except (OSError, RuntimeError):
            # Address collection only reads serviceability. A failed read
            # must never create a write retry or reuse the previous PIN.
            c["fields"].pop("pincode", None)
            log(c, "system", "PIN lookup unavailable")
            c["pin_failures"] = c.get("pin_failures", 0) + 1
            if c["pin_failures"] >= 3:
                return handoff(c, "Repeated PIN lookup failures")
            return reply(say(c, "pin_offline"))
        if "pincode" in c["fields"]:
            c.pop("pin_failures", None)
        if prompt:
            return reply(say(c, prompt))
        if addressing.city_conflict(c["city"], d["pincode"]):
            c["fields"].pop("pincode", None)
            return reply(say(c, "city_conflict"))
        d["city"] = c["city"]
        label = ", ".join(d[k] for k in ("line1", "landmark", "city", "pincode"))
    elif a == "reattempt":
        result = proposal(c, clause, now, tokens)
        if not result:
            if "date" in c and "slot" not in c:
                return reply(say(c, "need_slot"))
            if "slot" in c and "date" not in c:
                return reply(say(c, "need_date"))
            return reply(say(c, a))
        d, label = result
    else:
        d = (
            {"mode": "prepaid"}
            if a == "prepaid"
            else {"reason": "Customer confirmed refusal"}
        )
        label = say(c, "confirm_payment" if a == "prepaid" else "confirm_return")
    c["pending"] = [a, d]
    reply(label + " — " + say(c, "ask"))
