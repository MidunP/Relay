"""Normalize customer input and identify high-priority conversational signals."""

import re
import unicodedata


def normalize(text):
    text = unicodedata.normalize("NFKC", text).replace("’", "'").replace("‘", "'")
    text = "".join(
        str(unicodedata.decimal(ch)) if ch.isdecimal() else ch
        for ch in text
        if ch not in "\u200b\ufeff"
    )
    return " ".join(text.split()).strip(" .!।")


def opts_out(text):
    return bool(
        re.search(
            r"^(?:please\s+)?stop\b(?!\s+(?:by|at|near|payment|the payment|the delivery|delivery|the order|my order)\b)|\bstop (?:messaging|texting|sending|contacting)|"
            r"(?:don't|do not|never|dont) (?:send|give)(?: [a-z]+){0,5} (?:texts?|messages?|msgs?|sms|notifications?)\b|"
            r"\b(?:no more|enough) (?:texts?|messages?|notifications?)\b|\bremove me from (?:your|this) list\b|"
            r"(?:msg|message|मैसेज|संदेश) (?:bhejna band|भेजना बंद)|தொடர்பு கொள்ள வேண்டாம்|"
            r"\b(?:unsubscribe|opt[ -]?(?:me )?out)\b|(?:do not|don't|never) (?:contact|text|message|msg|ping)\b|"
            r"(?:messages?|msg|sms|whatsapp) (?:band|mat|nahi) (?:karo|karna|bhej\w*)|"
            r"(?:संदेश|मैसेज|मेसेज) (?:बंद|मत|नहीं)|(?:செய்தி|மெசேஜ்) அனுப்ப வேண்டாம்|நிறுத்து",
            text,
        )
    )


def wants_human(text):
    return bool(
        re.search(
            r"\b(?:real person|actual person|representative|speak with someone|speak to someone|support agent|customer service|human|operator|customer (?:support|care|service)|live agent|agent please|speak to (?:an? )?agent|talk to (?:an? )?agent)\b|"
            r"इंसान से|एजेंट से|कस्टमर केयर|மனிதரிடம்|வாடிக்கையாளர் சேவை|agent se baat",
            text,
        )
    )


def confirmed(text):
    # A correction containing "yes" is a new request, never an authorization.
    text = text.rstrip(" ✅👍🏻🏼🏽🏾🏿!.,।")
    text = re.sub(r"[,\s]+", " ", text)
    return bool(
        re.fullmatch(
            r"(?:yes please confirm|yes confirm it|go ahead|book it|that's right|that's correct|"
            r"yes go ahead|yes that works|sounds good|that works|ok done|yes book it|yes please do|please confirm|i confirm|ठीक है|जी हाँ|जी हां|सही है|சரி|ஆமாம்|ஆமா|சரி தான்|seri|sari|aama|thik hai|theek hai|bilkul|sahi hai|haan ji|hanji|haanji|ji haan|yes|yep|yeah|"
            r"haan|han|ha|हाँ|हां|ஆம்|ok|okay|confirm|confirmed|correct|sure)"
            r"(?: (?:that's correct|correct|sahi hai|सही है|சரி|please|please do|confirm|do it|bilkul|kar do|kardo|theek hai|ठीक है|कर दीजिए|சரிதான்))?",
            text,
        )
    )


PAYMENT = re.compile(
    r"\b(?:upi|on[ -]?line|pre[ -]?paid|(?:payment|pay|prepayment) (?:link|url)|pay (?:by|with|via|using) (?:a |my )?(?:card|gpay|phonepe|paytm)|card payment|pay digitally|pay in advance)\b|ऑनलाइन|आनलाइन|यूपीआई|पेमेंट लिंक|ஆன்லை|யுபிஐ|கட்டண இணைப்பு"
)
REFUSAL = re.compile(
    r"\b(?:cancel|rto)\b|(?:did not|didn't|never) (?:place|make) (?:this |the |an )?order|(?:not|isn't) my (?:order|parcel)|refuse (?:this|the) (?:parcel|order)|never ordered|not ordered|didn't order|did not order|send (?:it|this) back|"
    r"return (?:it|this|to sender)|refuse (?:the )?delivery|do not want|don't want|"
    r"nahi chahiye|nhi chahiye|wapas|vapas|wapis|waapas|order (?:hi )?(?:nahi|nhi) kiya|"
    r"रद्द|वापस|नहीं चाहिए|ऑर्डर नहीं किया|ரத்து|வேண்டாம்|ஆர்டர் செய்யவில்லை|திருப்பி அனுப்ப"
)


def conflicts(text, scheduled):
    """Require a new, unambiguous request before collecting consent."""
    payment = bool(PAYMENT.search(text))
    refusal = bool(REFUSAL.search(text))
    if payment and re.search(
        r"\b(?:store|shopping|shop|website|refund|scam|pay me|refuse|decline|avoid|unable|won't|dont|can't|cash only|cod only)\b|नहीं करना|செலுத்த முடியாது",
        text,
    ):
        return True
    if refusal and re.search(
        r"\b(?:other|previous|different|another|second|dont|avoid|without|already|mistake|accidentally)\b|(?:mat|nahi|nhi) (?:cancel|wapas|vapas)|(?:मत|नहीं) (?:भेज|कर|रद्द)|திருப்பி அனுப்பாத",
        text,
    ):
        return True
    if sum([payment, refusal, scheduled]) > 1:
        return True
    if refusal and re.search(
        r"(?:cancel|don't want|do not want)(?: my| the| this| a)? (?:reschedule|slot|reattempt|re-?delivery|payment|change|request)|cancel(?: the)? cancellation|(?:fee|charge|policy|possible|what happens|how (?:do|can))",
        text,
    ):
        return True
    if re.search(r"\b(?:only if|if not|if you|if i|if we|if they)\b", text):
        return True
    if re.search(
        r"\b(?:cancellation|unless|if(?! possible)|maybe|perhaps)\b|\bor cancel\b|cancel (?:nahi|mat)|रद्द मत|ரத்து வேண்டாம்",
        text,
    ):
        return True
    if payment and re.search(
        r"\b(?:no|not|don't|cannot|can't|never|paid|nahi|nhi|mat|prefer cash|already)\b|नहीं चाहिए|मत |வேண்டாம்|செலுத்திவிட்டேன்",
        re.sub(
            r"(?:(?:cash|cod) nahi (?:tha|hai|de paunga)|did not have cash|no cash|don't have cash|cannot pay cash)",
            "",
            text,
        ),
    ):
        return True
    if refusal and re.search(
        r"\b(?:do not|don't|never|cannot|can't|not) (?:want to )?(?:cancel|return|send back)|(?:cancel|return) (?:mat|nahi)|नहीं करना",
        text,
    ):
        return True
    return False


def delivery_clause(text):
    """Isolate a requested delivery after an explanation of an earlier absence."""
    parts = re.split(r"[,;।]|\.\s+|\bbut\b|\binstead[,]?\s+", text)
    if len(parts) != 2:
        return text
    context, request = parts
    if re.search(
        r"\b(?:cancel|return|pay|address|refund|discount|unless|if)\b", context
    ):
        return text
    if re.search(
        r"\b(?:not home|not at home|was out|wasn't home|was away|not going to be there|not available|not tomorrow|missed|was travelling|was traveling)\b|नहीं|nahi tha",
        context,
    ):
        return request.strip()
    return text
