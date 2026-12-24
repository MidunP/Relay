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


_HINGLISH_WORDS = re.compile(
    r"\b(?:kal|haan|nahi|nhi|hai|parso|bhej|karo|bhai|yaar|mera|pata|subah|shaam|dopahar|paisa|paise|kya|wapas|vapas|chahiye|karna|dunga)\b"
)
_ENGLISH_WORDS = re.compile(
    r"\b(?:tomorrow|please|morning|afternoon|evening|today|yes|address|discount|refund|shipping|delivery|deliver|parcel|order|cancel|return|payment|link|change|instructions|wrong|driver|courier|agent|support|human)\b"
)
_REPEAT_SHORT = re.compile(
    r"(?:\?+|h+m+|what\??|sorry\??|repeat(?: please)?|come again|which (?:day|slot|time)\??|"
    r"kya\??|क्या\??|என்ன\??|(?:ek|aik) baar (?:phir|aur) batao|कब (?:आएंगे|आयेंगे)\??|"
    r"(?:can you )?(?:repeat|say) (?:that|it)(?: again)?\??)"
)
_ABUSE = re.compile(
    r"you guys are useless|bakwas service|ghatiya|gatiya|bakwaas|faltu|worst service|pathetic|idiot|fuck|stupid|\bhell\b|bekaar|pagal|बेकार|பயனற்ற"
)
_REJECT_PROPOSAL = re.compile(
    r"^(?:no|nope|nah|incorrect|wrong|nahi|नहीं|இல்லை|not then|i prefer not to|not that time|"
    r"no thanks|no thank you|no please|that won't work|no that won't work)$"
)
_OFF_TOPIC = re.compile(r"cricket|match|score|मैच|மேட்ச்")


def _detect_language(conversation, text, score, model_lang, is_confirmation):
    """Update conversation language from explicit script and lexical cues."""
    if is_confirmation and conversation.get("pending") and not re.search("[ऀ-ॿ஀-௿]", text):
        return  # Keep existing language on short Latin confirmations.
    if re.search("[ऀ-ॿ]", text):
        conversation["lang"] = "hi"
    elif re.search("[஀-௿]", text):
        conversation["lang"] = "ta"
    elif re.search(r"\b(kal|haan|nahi|hai|parso|bhej|karo)\b", text):
        conversation["lang"] = "hinglish"
    elif re.search(r"\b(?:naalai|maalai|kaalai|madhiyam|seri|aama)\b", text):
        conversation["lang"] = "ta"
    elif re.search(r"\b(?:flat|house|road|street|near|apartment|lane)\b", text) and not re.search(
        r"\b(?:ke paas|gali|mera|ghar|hai)\b", text
    ):
        conversation["lang"] = "en"
    elif score > 0.55:
        conversation["lang"] = model_lang
    elif _ENGLISH_WORDS.search(text) and not _HINGLISH_WORDS.search(text):
        conversation["lang"] = "en"


def _wants_repeat(pending, text):
    stripped = text.rstrip("?")
    return bool(
        signals.REPEAT.fullmatch(stripped)
        or (pending[0] == "reattempt" and signals.REPEAT_SLOT.fullmatch(stripped))
        or (pending[0] == "address_update" and signals.REPEAT_ADDRESS.fullmatch(stripped))
        or _REPEAT_SHORT.fullmatch(text)
    )


def _semantic_fallback(conversation, clean, text, model):
    """Consult optional offline multilingual encoder only on redirected messages."""
    router = getattr(model, "router", None)
    if not (router and semantic.eligible(clean)):
        return None
    try:
        suggestion = router.predict(clean)
    except (RuntimeError, ValueError, OSError):
        log(conversation, "system", "Semantic model unavailable · used local rules")
        return None
    if suggestion is None:
        return None
    label = semantic.accept(suggestion, text)
    # Store only model metadata, never embeddings or raw customer text.
    conversation["inference"] = dict(
        label=suggestion.label,
        score=round(suggestion.score, 3),
        margin=round(suggestion.margin, 3),
        accepted=bool(label),
    )
    return label


def _classify_intent(conversation, clean, text, score, model_action, scheduling, model):
    """Map a non-confirmation turn to an action or direct response/handoff."""
    if signals.PRICE_REQUEST.search(text):
        return ("action", "no_promise")
    if (
        signals.HESITATION.search(text)
        and not scheduling
        and not signals.SETTLED_PAYMENT.search(text)
    ):
        conversation.pop("date", None)
        conversation.pop("slot", None)
        if conversation["topic"] in ("prepaid", "rto"):
            conversation["topic"] = "clarify"
        return ("reply", next_prompt(conversation))
    if _ABUSE.search(text):
        return ("action", "close_politely")
    if _REJECT_PROPOSAL.search(text):
        conversation.pop("date", None)
        conversation.pop("slot", None)
        conversation["fields"].clear()
        if conversation["topic"] in ("prepaid", "rto"):
            conversation["topic"] = "clarify"
        return ("reply", next_prompt(conversation))
    if re.search(
        r"\b(?:stop|cancel) (?:my |the )?(?:payment|payment link|delivery slot|booking)\b",
        text,
    ):
        return ("handoff", "Verify which change the customer wants to cancel")
    if signals.SETTLED_PAYMENT.search(text):
        return ("handoff", "Verify prior payment before requesting money")
    if (
        conversation["topic"] == "address_update"
        and conversation["fields"].get("pincode")
        and conversation["fields"].get("line1")
        and not conversation["fields"].get("landmark")
        and text
        in {
            "pata nahi",
            "pata nhi",
            "मुझे नहीं पता",
            "தெரியாது",
            "i don't know",
            "i do not know",
        }
    ):
        return ("reply", say(conversation, "need_landmark"))
    if signals.conflicts(text, scheduling) or (
        addressing.HINT.search(text)
        and (signals.PAYMENT.search(text) or signals.REFUSAL.search(text))
    ):
        conversation.pop("date", None)
        conversation.pop("slot", None)
        conversation["fields"].clear()
        conversation["topic"] = "clarify"
        return ("reply", say(conversation, "clarify"))

    action = model_action
    if (
        re.search(
            r"\b(?:dobara|dubara|phir se) (?:bhej|deliver|aa)|एक बार फिर|दोबारा डिलीवरी|மீண்டும் அனுப்ப",
            text,
        )
        and not scheduling
    ):
        action = "reattempt"
    elif signals.REFUSAL.search(text):
        action = "rto"
    elif signals.PAYMENT.search(text):
        action = "prepaid"
    elif _OFF_TOPIC.search(text):
        action = "redirect"
    elif scheduling and not re.search(
        r"\b(?:pin|pincode|address|landmark|\d{6})\b|पता|முகவரி", text
    ):
        action = "reattempt"
    elif (
        signals.LOCATION_ERROR.search(text)
        or addressing.HINT.search(text)
        or (
            not scheduling
            and conversation["topic"] == "address_update"
            and (
                re.search(r"\d|पास|ke paas", text)
                or (
                    conversation["fields"].get("line1")
                    and conversation["fields"].get("pincode")
                    and not conversation["fields"].get("landmark")
                )
            )
        )
    ):
        action = "address_update"
    elif score < 0.55 or action in ("rto", "opt_out", "prepaid"):
        action = "redirect"

    if action == "redirect" and not _OFF_TOPIC.search(text):
        label = _semantic_fallback(conversation, clean, text, model)
        if label == "human":
            return ("handoff", "Customer asked for staff assistance")
        if label == "clarify":
            conversation["topic"] = "clarify"
            return ("reply", say(conversation, "clarify"))
        if label:
            action = label
        else:
            conversation["unclear"] = conversation.get("unclear", 0) + 1
            if conversation["unclear"] >= 3:
                return ("handoff", "Repeated unclear messages")
    if action != "redirect":
        conversation["unclear"] = 0
    return ("action", action)


def _build_proposal(conversation, action, clean, clause, now, tokens, api):
    """Collect structured parameters for an action before asking for consent."""
    if action == "address_update":
        try:
            payload, prompt = addressing.collect(conversation["fields"], clean, api)
        except (OSError, RuntimeError):
            # Address collection only reads serviceability. A failed read
            # must never create a write retry or reuse the previous PIN.
            conversation["fields"].pop("pincode", None)
            log(conversation, "system", "PIN lookup unavailable")
            conversation["pin_failures"] = conversation.get("pin_failures", 0) + 1
            if conversation["pin_failures"] >= 3:
                return ("handoff", "Repeated PIN lookup failures")
            return ("reply", say(conversation, "pin_offline"))
        if "pincode" in conversation["fields"]:
            conversation.pop("pin_failures", None)
        if prompt:
            return ("reply", say(conversation, prompt))
        if addressing.city_conflict(conversation["city"], payload["pincode"]):
            conversation["fields"].pop("pincode", None)
            return ("reply", say(conversation, "city_conflict"))
        payload["city"] = conversation["city"]
        label = ", ".join(payload[k] for k in ("line1", "landmark", "city", "pincode"))
        return ("propose", (payload, label))
    if action == "reattempt":
        result = proposal(conversation, clause, now, tokens)
        if not result:
            if "date" in conversation and "slot" not in conversation:
                return ("reply", say(conversation, "need_slot"))
            if "slot" in conversation and "date" not in conversation:
                return ("reply", say(conversation, "need_date"))
            return ("reply", say(conversation, action))
        return ("propose", result)
    payload = (
        {"mode": "prepaid"}
        if action == "prepaid"
        else {"reason": "Customer confirmed refusal"}
    )
    label = say(conversation, "confirm_payment" if action == "prepaid" else "confirm_return")
    return ("propose", (payload, label))


def turn(c, t, model, api):
    clean = signals.normalize(t)
    s = clean.lower()
    log(c, "customer", t)

    def reply(msg):
        log(c, "agent", msg)

    def commit(action, payload):
        if not allowed(c, action):
            return handoff(c)
        if action == "opt_out" and c.pop("retry", None):
            log(
                c,
                "system",
                "STOP interrupted pending recovery · verify previous action manually",
            )
        c.update(
            action=action,
            state="blocked" if action == "opt_out" else "review",
            payload=payload,
            pending=None,
        )
        log(c, "system", "Requested " + action)
        api(action, payload)
        acknowledge(c, action)

    # Stage 1: Safety, opt-out, retry interruption, and lifecycle guard.
    c.pop("inference", None)
    if c["state"] == "blocked":
        return
    if signals.opts_out(s):
        return commit("opt_out", {})
    if c["state"] == "review" and c.get("retry"):
        if not signals.confirmed(s) and s not in {"thanks", "thank you", "धन्यवाद", "நன்றி"}:
            c.pop("retry")
            handoff(c, "Customer follow-up interrupted retry · reconcile original write")
        return
    if not resume_or_route(c, s):
        return
    c["state"] = "active"

    # Stage 2: Normalize schedule expressions, detect language, and enforce policy.
    score, model_action, model_lang = predict(clean, model)
    now = today()
    s = clock_slot(corrected_slot(s, now))
    clause = signals.delivery_clause(s)
    clause, tokens = preferred_delivery(clause, now)
    if clause != s and not any(tokens):
        clause = s
        tokens = schedule_tokens(s, now)
    scheduling = any(tokens)
    confirmation = signals.confirmed(s) or bool(
        c.get("pending") and c["pending"][0] == "reattempt" and s in {"ji", "जी"}
    )
    _detect_language(c, s, score, model_lang, confirmation)
    if c["lang"] not in policy(c)["languages"]:
        return handoff(c)

    # Stage 3: Escalation cues, repeat requests, and explicit confirmation.
    pending = c["pending"]
    c["pending"] = None
    if re.search(
        r"wrong (?:phone|number|person|recipient)|not my number|गलत नंबर|गलत नम्बर|தவறான எண்",
        s,
    ):
        return handoff(c, "Recipient mismatch · verify contact")
    if signals.wants_human(s):
        return handoff(c, "Customer requested an operator")
    if pending and not confirmation and _wants_repeat(pending, s):
        c["pending"] = pending
        previous = next(msg for _, who, msg in reversed(c["events"]) if who == "agent")
        return reply(previous)
    if not confirmation:
        c.pop("opening_offer", None)
    if confirmation:
        if pending:
            if (
                pending[0] == "reattempt"
                and not 0 <= (dt.date.fromisoformat(pending[1]["date"]) - now).days <= 3
            ):
                c.pop("date", None)
                return reply(say(c, "reattempt"))
            return commit(*pending)
        if c["topic"] in ("prepaid", "rto") and c.pop("opening_offer", False):
            action = c["topic"]
        else:
            return reply(next_prompt(c))
    else:
        # Stage 4: Classify intent (rules + trigrams + optional semantic fallback).
        kind, value = _classify_intent(c, clean, s, score, model_action, scheduling, model)
        if kind == "handoff":
            return handoff(c, value)
        if kind == "reply":
            return reply(value)
        action = value

    # Stage 5: Apply terminal actions or build a proposal for customer confirmation.
    c["action"] = action
    if action == "close_politely":
        c["state"] = "closed"
        return reply(say(c, action))
    if action in ("redirect", "no_promise"):
        c.pop("date", None)
        c.pop("slot", None)
        return reply((say(c, action) + " " if action == "no_promise" else "") + say(c, c["topic"]))
    if not allowed(c, action):
        return handoff(c)
    if action != c["topic"]:
        c.pop("date", None)
        c.pop("slot", None)
        c["fields"] = {}
    c["topic"] = action
    outcome, detail = _build_proposal(c, action, clean, clause, now, tokens, api)
    if outcome == "handoff":
        return handoff(c, detail)
    if outcome == "reply":
        return reply(detail)
    payload, label = detail
    c["pending"] = [action, payload]
    reply(label + " — " + say(c, "ask"))
