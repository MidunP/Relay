"""Outbound voice fallback (Twilio TwiML + interactive simulated IVR) for non-responders."""

import base64
import datetime as dt
import json
import os
import re
import urllib.parse as url
import urllib.request as u
from xml.sax.saxutils import escape

import agent
from policies import allowed, policy

LOCALES = {
    "en": "en-IN",
    "hinglish": "hi-IN",
    "hi": "hi-IN",
    "ta": "ta-IN",
}

NO_INPUT = {
    "en": "We did not receive a selection. Our operations team will follow up shortly. Goodbye.",
    "hinglish": "Koi option select nahi hua. Hamari ops team aapse sampark karegi. Dhanyavaad.",
    "hi": "कोई विकल्प नहीं चुना गया। हमारी टीम आपसे शीघ्र संपर्क करेगी। धन्यवाद।",
    "ta": "எந்த விருப்பமும் தேர்ந்தெடுக்கப்படவில்லை. எங்கள் குழு விரைவில் தொடர்பு கொள்ளும். நன்றி.",
}

INVALID_DIGIT = {
    "en": "That option is not available for this shipment. Our desk will review your delivery.",
    "hinglish": "Yeh option is shipment ke liye available nahi hai. Hamari team check karegi.",
    "hi": "यह विकल्प इस शिपमेंट के लिए उपलब्ध नहीं है। हमारी टीम जाँच करेगी।",
    "ta": "இந்த விருப்பம் இந்த பார்சலுக்கு இல்லை. எங்கள் குழு சரிபார்க்கும்.",
}

OPT_OUT_SPOKEN = {
    "en": "You have been opted out. We will not contact you again. Goodbye.",
    "hinglish": "Aapko opt out kar diya gaya hai. Ab koi message ya call nahi aayega. Dhanyavaad.",
    "hi": "आपको ऑप्ट-आउट कर दिया गया है। अब आपसे संपर्क नहीं किया जाएगा। धन्यवाद।",
    "ta": "நீங்கள் விலக்கப்பட்டுள்ளீர்கள். இனி தொடர்பு கொள்ள மாட்டோம். நன்றி.",
}


def next_delivery_date():
    """Return the next eligible IST delivery date (never Sunday)."""
    target = agent.today() + dt.timedelta(days=1)
    if target.weekday() == 6:
        target += dt.timedelta(days=1)
    return target


def _day_label(lang, target):
    diff = (target - agent.today()).days
    if diff == 1:
        return {
            "en": "tomorrow",
            "hinglish": "kal",
            "hi": "कल",
            "ta": "நாளை",
        }[lang]
    return {
        "en": target.strftime("%A"),
        "hinglish": "Monday",
        "hi": "सोमवार",
        "ta": "திங்கள்கிழமை",
    }[lang]


def menu_options(c):
    """Build DTMF keypad options filtered by brand policy."""
    lang = c.get("lang") if c.get("lang") in LOCALES else "en"
    actions = policy(c)["actions"]
    target = next_delivery_date()
    day_iso = target.isoformat()
    day_word = _day_label(lang, target)
    options = []
    if "reattempt" in actions:
        options.append(
            {
                "digit": "1",
                "action": "reattempt",
                "label": f"Reschedule {day_iso} morning",
                "prompt": {
                    "en": f"Press 1 to deliver {day_word} morning.",
                    "hinglish": f"{day_word.capitalize()} subah delivery ke liye 1 dabayein.",
                    "hi": f"{day_word} सुबह डिलीवरी के लिए 1 दबाएं।",
                    "ta": f"{day_word} காலை டெலிவரிக்கு 1 அழுத்தவும்.",
                }[lang],
            }
        )
        options.append(
            {
                "digit": "2",
                "action": "reattempt",
                "label": f"Reschedule {day_iso} evening",
                "prompt": {
                    "en": f"Press 2 to deliver {day_word} evening.",
                    "hinglish": f"{day_word.capitalize()} shaam delivery ke liye 2 dabayein.",
                    "hi": f"{day_word} शाम डिलीवरी के लिए 2 दबाएं।",
                    "ta": f"{day_word} மாலை டெலிவரிக்கு 2 அழுத்தவும்.",
                }[lang],
            }
        )
    if "prepaid" in actions:
        options.append(
            {
                "digit": "3",
                "action": "prepaid",
                "label": "Switch COD to prepaid UPI link",
                "prompt": {
                    "en": "Press 3 to switch to a prepaid payment link.",
                    "hinglish": "Online payment link ke liye 3 dabayein.",
                    "hi": "ऑनलाइन भुगतान लिंक के लिए 3 दबाएं।",
                    "ta": "ஆன்லைன் கட்டண இணைப்பிற்கு 3 அழுத்தவும்.",
                }[lang],
            }
        )
    options.append(
        {
            "digit": "0",
            "action": "ops",
            "label": "Request ops desk callback",
            "prompt": {
                "en": "Press 0 to speak with our operations desk.",
                "hinglish": "Ops team se baat karne ke liye 0 dabayein.",
                "hi": "टीम से बात करने के लिए 0 दबाएं।",
                "ta": "எங்கள் குழுவுடன் பேச 0 அழுத்தவும்.",
            }[lang],
        }
    )
    options.append(
        {
            "digit": "9",
            "action": "opt_out",
            "label": "Opt out (STOP)",
            "prompt": {
                "en": "Press 9 to opt out of all updates.",
                "hinglish": "Updates band karne ke liye 9 dabayein.",
                "hi": "अपडेट बंद करने के लिए 9 दबाएं।",
                "ta": "தொடர்புகளை நிறுத்த 9 அழுத்தவும்.",
            }[lang],
        }
    )
    return options


def script_for(c):
    """Build localized IVR speech text without any customer PII."""
    lang = c.get("lang") if c.get("lang") in LOCALES else "en"
    brand = c["brand"]
    awb_tail = c["awb"][-4:]
    intro = {
        "en": f"Hello from Dellivery regarding your {brand} shipment ending in {awb_tail}. We could not complete delivery.",
        "hinglish": f"Namaste, Dellivery se bol rahe hain, aapke {brand} parcel {awb_tail} ke baare mein. Delivery puri nahi ho paayi.",
        "hi": f"नमस्ते, डेलिवरी से बोल रहे हैं, आपके {brand} पार्सल {awb_tail} के बारे में। डिलीवरी पूरी नहीं हो पाई।",
        "ta": f"வணக்கம், டெலிவரி சார்பாக உங்கள் {brand} பார்சல் {awb_tail} குறித்து அழைக்கிறோம். டெலிவரி முடியவில்லை.",
    }[lang]
    return " ".join([intro] + [opt["prompt"] for opt in menu_options(c)])


def _xml_text(value):
    return escape(str(value), {'"': "&quot;", "'": "&apos;"})


def twiml(c, gather_url):
    """Generate Twilio-compatible TwiML XML for an outbound NDR rescue IVR call."""
    lang = c.get("lang") if c.get("lang") in LOCALES else "en"
    locale = LOCALES[lang]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        f'<Gather numDigits="1" action="{_xml_text(gather_url)}" method="POST" timeout="8">'
        f'<Say language="{locale}">{_xml_text(script_for(c))}</Say>'
        "</Gather>"
        f'<Say language="{locale}">{_xml_text(NO_INPUT[lang])}</Say>'
        "</Response>"
    )


def confirmation_twiml(c, spoken):
    """Generate TwiML XML confirming a DTMF selection and hanging up."""
    lang = c.get("lang") if c.get("lang") in LOCALES else "en"
    locale = LOCALES[lang]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        f'<Say language="{locale}">{_xml_text(spoken)}</Say>'
        "<Hangup/>"
        "</Response>"
    )


def digit_to_turns(c, digit):
    """Translate a verified DTMF digit into localized customer turns for agent.turn()."""
    digit = str(digit or "").strip()
    lang = c.get("lang") if c.get("lang") in LOCALES else "en"
    yes = {"en": "Yes", "hinglish": "Haan", "hi": "हाँ", "ta": "ஆம்"}[lang]
    if digit in ("1", "2"):
        if not allowed(c, "reattempt"):
            return None, "Rescheduling restricted by brand policy", INVALID_DIGIT[lang]
        day = next_delivery_date().isoformat()
        slot = {
            "1": {"en": "morning", "hinglish": "subah", "hi": "सुबह", "ta": "காலை"}[lang],
            "2": {"en": "evening", "hinglish": "shaam", "hi": "शाम", "ta": "மாலை"}[lang],
        }[digit]
        slot_en = "morning" if digit == "1" else "evening"
        return [f"{day} {slot}", yes], f"Reschedule {day} {slot_en}", None
    if digit == "3":
        if not allowed(c, "prepaid"):
            return None, "Prepaid switch restricted by brand policy", INVALID_DIGIT[lang]
        ask = {
            "en": "Pay online",
            "hinglish": "UPI link bhej do",
            "hi": "ऑनलाइन भुगतान लिंक भेजिए",
            "ta": "ஆன்லைனில் செலுத்தலாமா?",
        }[lang]
        return [ask, yes], "Switch COD to prepaid UPI link", None
    if digit == "0":
        ask = {
            "en": "agent please",
            "hinglish": "agent se baat karni hai",
            "hi": "एजेंट से बात करनी है",
            "ta": "ஊழியரிடம் பேச வேண்டும்",
        }[lang]
        return [ask], "Request ops desk callback", None
    if digit == "9":
        return ["STOP"], "Opt out (STOP)", OPT_OUT_SPOKEN[lang]
    return None, "Invalid keypad selection", INVALID_DIGIT[lang]


def normalize_e164(phone):
    """Validate an Indian mobile number transiently without ever storing it."""
    digits = re.sub(r"[^0-9]", "", str(phone or ""))
    if not re.fullmatch(r"(?:91|0)?[6-9][0-9]{9}", digits):
        return None
    return "+91" + digits[-10:]


def twilio_config():
    return (
        os.getenv("TWILIO_ACCOUNT_SID", "").strip(),
        os.getenv("TWILIO_AUTH_TOKEN", "").strip(),
        os.getenv("TWILIO_FROM_NUMBER", "").strip(),
        os.getenv("PUBLIC_URL", "").strip().rstrip("/"),
    )


def twilio_enabled():
    return all(twilio_config())


def place_call(c, *, phone=None, base_url="", opener=u.urlopen):
    """Place an outbound voice call via Twilio (if configured + phone given) or simulated IVR."""
    if c["state"] == "blocked":
        raise ValueError("Customer opted out")
    token = c.get("chat_token") or ""
    root = base_url.rstrip("/") or twilio_config()[3]
    gather_path = f"/api/voice/gather/{token}"
    twiml_path = f"/api/voice/twiml/{token}"
    gather_url = (root + gather_path) if root else gather_path
    twiml_url = (root + twiml_path) if root else twiml_path
    lang = c.get("lang") if c.get("lang") in LOCALES else "en"
    payload = {
        "mode": "simulated",
        "sid": None,
        "locale": LOCALES[lang],
        "script": script_for(c),
        "options": menu_options(c),
        "twiml": twiml(c, gather_url),
        "twiml_url": twiml_path,
        "gather_url": gather_path,
        "twilio_configured": twilio_enabled(),
    }
    sid, auth_token, sender, public = twilio_config()
    target = normalize_e164(phone) if phone else None
    if sid and auth_token and sender and public and target:
        form = url.urlencode(
            {
                "To": target,
                "From": sender,
                "Url": f"{public}{twiml_path}",
                "Timeout": "25",
            }
        ).encode()
        auth = base64.b64encode(f"{sid}:{auth_token}".encode()).decode()
        req = u.Request(
            f"https://api.twilio.com/2010-04-01/Accounts/{url.quote(sid, safe='')}/Calls.json",
            form,
            {
                "Authorization": f"Basic {auth}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        with opener(req, timeout=10) as res:
            data = json.loads(res.read())
        payload["mode"] = "twilio"
        payload["sid"] = str(data.get("sid") or "")
    return payload
