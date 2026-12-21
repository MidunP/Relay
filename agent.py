import datetime as dt
import math
import re
import time
import uuid

from policies import allowed, greeting, policy
from scheduling import proposal, schedule_tokens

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


def predict(t, model):
    f = features(t)
    return max(
        (
            (len(f.intersection(g)) / math.sqrt(len(f) * len(g)), a, l)
            for g, a, l in model.values()
            if f and g
        ),
        default=(0, "", "en"),
    )


phrases = {
    "payment_sent": "Payment link requested. Payment is pending.|Link request ho gaya. Payment baaki hai.|भुगतान लिंक का अनुरोध भेजा गया। भुगतान बाकी है।|கட்டண இணைப்பு கோரப்பட்டது. பணம் செலுத்த வேண்டியுள்ளது.",
    "address_update": "Share house number, street, nearby landmark and PIN.|Ghar number, gali, landmark aur PIN bhejiye.|मकान नंबर, गली, पास की निशानी और पिन भेजें।|வீட்டு எண், தெரு, அருகிலுள்ள அடையாளம் மற்றும் அஞ்சல் குறியீட்டை அனுப்பவும்.",
    "prepaid": "Cash unavailable? Switch to prepaid via payment link?|Cash nahi hai? Online payment link chahiye?|नकद नहीं है? ऑनलाइन भुगतान लिंक चाहिए?|பணம் இல்லையா? ஆன்லைன் கட்டண இணைப்பு வேண்டுமா?",
    "rto": "Delivery declined. Return to sender?|Delivery mana ki thi. Wapas bhejein?|डिलीवरी मना की गई थी। वापस भेजें?|டெலிவரி மறுக்கப்பட்டது. திருப்பி அனுப்பவா?",
    "reattempt": "Which day and slot works? Today to +3 days except Sunday, morning, afternoon or evening.|Kab aayein? Aaj se 3 din tak, Sunday chhodkar, subah, dopahar ya shaam.|कब आएँ? आज से तीन दिन तक, रविवार छोड़कर, सुबह, दोपहर या शाम।|எப்போது வரலாம்? இன்று முதல் மூன்று நாட்களுக்குள், ஞாயிறு தவிர, காலை, மதியம் அல்லது மாலை.",
    "ask": "Confirm with Yes or send a correction.|Haan bolkar confirm karein ya badlav bhejein.|हाँ कहें या सुधार भेजें।|ஆம் எனச் சொல்லவும் அல்லது திருத்தம் அனுப்பவும்.",
    "done": "Confirmed. Thank you!|Ho gaya, dhanyavaad!|हो गया, धन्यवाद!|உறுதி செய்யப்பட்டது. நன்றி!",
    "bad": "Please send a serviceable six-digit PIN.|Valid 6 digit PIN bhejiye.|सेवा क्षेत्र का छह अंकों का पिन भेजें।|சேவை உள்ள ஆறு இலக்க அஞ்சல் குறியீட்டை அனுப்பவும்.",
    "close_politely": "Sorry for the trouble. We’ll close this chat.|Maaf kijiye, chat band kar rahe hain.|क्षमा करें, बातचीत समाप्त कर रहे हैं।|மன்னிக்கவும், உரையாடலை முடிக்கிறோம்.",
    "no_promise": "I cannot offer discounts or refunds.|Discount ya refund nahi de sakte.|छूट या रिफंड नहीं दे सकते।|தள்ளுபடி அல்லது பணத்தைத் திருப்பித் தர முடியாது.",
    "ops": "Our team needs to review this.|Team check karegi.|टीम इसकी जाँच करेगी।|எங்கள் குழு சரிபார்க்கும்.",
    "rem": "One reminder about your delivery.|Delivery ka reminder.|डिलीवरी की याद दिला रहे हैं।|டெலிவரி நினைவூட்டல்.",
    "missed": "We missed you.|Aapse sampark nahi hua.|संपर्क नहीं हो पाया।|உங்களைத் தொடர்புகொள்ள முடியவில்லை.",
    "future": "You requested a later delivery.|Aapko baad mein delivery chahiye thi.|आपने बाद में डिलीवरी माँगी थी।|பின்னர் டெலிவரி கேட்டிருந்தீர்கள்.",
    "wrong": "Address incomplete.|Pata adhoora hai.|पता अधूरा है।|முகவரி முழுமையில்லை.",
}


def say(c, k):
    return phrases[k].split("|")[["en", "hinglish", "hi", "ta"].index(c["lang"])]


def log(c, who, text):
    c["events"].append([time.time(), who, text])


def handoff(c):
    c.update(state="ops", pending=None)
    if c["lang"] not in policy(c)["languages"]:
        c["lang"] = policy(c)["languages"][0]
    log(c, "system", "Brand policy requires desk review")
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


def turn(c, t, model, api):
    s = t.lower().replace("’", "'").strip(" .!।")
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

    if c["state"] == "blocked":
        return
    if has(
        r"^(?:please\s+)?stop\b|\bstop (?:messaging|texting|sending|contacting)|messages? band karo|संदेश बंद|செய்தி அனுப்ப வேண்டாம்|\bunsubscribe\b|do not contact|मैसेज बंद|நிறுத்து"
    ):
        return commit("opt_out", {})
    if c["state"] not in ["waiting", "active"]:
        return
    c["state"] = "active"
    score, a, l = predict(t, model)
    scheduling = any(schedule_tokens(s, today()))
    if has("[ऀ-ॿ]"):
        c["lang"] = "hi"
    elif has("[஀-௿]"):
        c["lang"] = "ta"
    elif has(r"\b(kal|haan|nahi|hai|parso|bhej|karo)\b"):
        c["lang"] = "hinglish"
    elif score > 0.55:
        c["lang"] = l
    elif has("tomorrow|please|morning|yes|address"):
        c["lang"] = "en"
    if c["lang"] not in policy(c)["languages"]:
        return handoff(c)
    p = c["pending"]
    c["pending"] = None
    if re.fullmatch(
        r"(yes please confirm|yes confirm it|go ahead|book it|ठीक है|जी हाँ|சரி|haan ji|yes|haan|han|ha|हाँ|हां|ஆம்|ok|okay|confirm|correct|sure)([, ]+(correct|sahi hai|सही है|சரி|please|confirm|do it))?",
        s,
    ):
        if p:
            if (
                p[0] == "reattempt"
                and not 0 <= (dt.date.fromisoformat(p[1]["date"]) - today()).days <= 3
            ):
                c.pop("date", None)
                return reply(say(c, "reattempt"))
            return commit(*p)
        if c["topic"] in ["prepaid", "rto"]:
            a = c["topic"]
        else:
            return reply(say(c, c["topic"]))
    elif has("refund|discount|छूट|தள்ளுபடி|free delivery"):
        a = "no_promise"
    elif has(r"idiot|fuck|stupid|\bhell\b|bekaar|pagal|बेकार|பயனற்ற"):
        a = "close_politely"
    elif has(r"^(no|nope|nah|incorrect|wrong|nahi|नहीं|இல்லை)$"):
        c.pop("date", None)
        c.pop("slot", None)
        return reply(say(c, c["topic"]))
    elif has(
        r"\b(?:do not|don't|never) (?:want to )?(?:cancel|return|send back)|cancel (?:nahi|mat)|रद्द मत|ரத்து வேண்டாம்|don't want prepaid|no prepaid|online nahi|prepaid nahi|can't pay online|don't want to pay online"
    ):
        c["topic"] = "reattempt"
        c.pop("date", None)
        c.pop("slot", None)
        return reply(say(c, "reattempt"))
    elif scheduling and has(
        r"don't want|not |nahi chahiye|வேண்டாம்|नहीं चाहिए|cancel|return it|prepaid|upi"
    ):
        c.pop("date", None)
        c.pop("slot", None)
        return reply(say(c, "reattempt"))
    elif has(
        "cancel|never ordered|not ordered|didn't order|did not order|send it back|return it|do not want|don't want|nahi chahiye|wapas|रद्द|वापस|ரத்து|வேண்டாம்"
    ):
        a = "rto"
    elif has("upi|online|prepaid|ऑनलाइन|ஆன்லை"):
        a = "prepaid"
    elif has(r"\b\d{5,6}\b|landmark|near |के पास|அருகில்") or (
        c["topic"] == "address_update" and has(r"\d|पास|ke paas")
    ):
        a = "address_update"
    elif has("cricket|match|score|मैच|மேட்ச்"):
        a = "redirect"
    elif scheduling or has(
        "tomorrow|today|morning|evening|afternoon|subah|shaam|dopahar|सुबह|शाम|दोपहर|நாளை|காலை|மாலை"
    ):
        a = "reattempt"
    elif score < 0.55 or a in ["rto", "opt_out", "prepaid"]:
        a = "redirect"
    c["action"] = a
    if a == "close_politely":
        c["state"] = "closed"
        return reply(say(c, a))
    if a in ["redirect", "no_promise"]:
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
        d = c["fields"]
        pin = has(r"(?<!\d)\d{5,6}(?!\d)")
        if pin:
            d["pincode"] = pin[0]
        line = re.split(r"\. |। |Full address: |It is ", t)[-1]
        line = re.split(
            r",?\s*(?:pincode|pin|पिनकोड|பின்கோடு)?\s*\d{5,6}", line, flags=re.I
        )[0].strip(" ,")
        m = re.match(
            r"(.*?)(?:,?\s+(?:near|landmark)[: ]+|,\s*([^,]+?)\s+(?:ke paas|के पास|அருகில்))(.*)",
            line,
            re.I,
        )
        landmark = re.match(r"^(?:near|landmark|beside|opposite)[: ]+(.+)", line, re.I)
        if landmark:
            d["landmark"] = landmark[1].strip()
        elif m:
            if m[1]:
                d["line1"] = m[1].strip(" ,")
            d["landmark"] = (m[2] or m[3]).strip(" ,")
        elif re.search(r"\d", line) and not re.search(r"\d{7,}", t):
            d["line1"] = line
        if "pincode" in d and (len(d["pincode"]) != 6 or not api("pin", d["pincode"])):
            del d["pincode"]
            return reply(say(c, "bad"))
        if not all(d.get(k) for k in ("line1", "landmark", "pincode")) or not re.search(
            r"\d", d["line1"]
        ):
            return reply(say(c, a))
        d = dict(d, city=c["city"])
        label = ", ".join(d[k] for k in ("line1", "landmark", "city", "pincode"))
    elif a == "reattempt":
        result = proposal(c, s, today())
        if not result:
            return reply(say(c, a))
        d, label = result
    else:
        d = (
            {"mode": "prepaid"}
            if a == "prepaid"
            else {"reason": "Customer confirmed refusal"}
        )
        label = say(c, a)
    c["pending"] = [a, d]
    reply(label + " — " + say(c, "ask"))
