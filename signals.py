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
            r"(?:संदेश|मैसेज|मेसेज) (?:बंद|मत|नहीं)|(?:செய்தி|மெசேஜ்) அனுப்ப வேண்டாம்|நிறுத்து|"
            r"\b(?:message|msg|sms|whatsapp) (?:anupathinga|anuppadheenga|vendam)\b",
            text,
        )
    )


def wants_human(text):
    return bool(
        re.search(
            r"\b(?:manager|supervisor|team lead|senior|staff member)\b.{0,45}\b(?:baat|phone|call|contact|speak|talk|connect)\b|"
            r"\b(?:staff (?:member|se)|staff ko|real person|actual person|representative|speak with someone|speak to someone|support agent|customer service|human|operator|customer (?:support|care|service)|live agent|agent please|speak to (?:an? )?agent|talk to (?:an? )?agent)\b|"
            r"\b(?:can|could|would) (?:someone|you|somebody) (?:please )?call me\b|\b(?:please call me|call (?:me )?back|callback please|(?:mujhe|hume) (?:call|phone) kar\w*|call kar do)\b|"
            r"\b(?:ring me|put me through|talk to (?:your |the )?(?:dispatch|support) team|executive se baat|call par baat|phone karo)\b|"
            r"कर्मचारी से बात|मुझे (?:फोन|कॉल)|ஊழியரிடம் பேச|போன் பண்ண|(?:கால்|போன்) செய்ய|"
            r"इंसान से|एजेंट से|कस्टमर केयर|மனிதரிடம்|வாடிக்கையாளர் சேவை|agent se baat|"
            r"\b(?:insaan|insan|aadmi) se baat\b|\bcustomer care kooda\b",
            text,
        )
    )


def confirmed(text):
    # A correction containing "yes" is a new request, never an authorization.
    if re.fullmatch(r"👍[🏻🏼🏽🏾🏿]?", text):
        return True
    text = text.rstrip(" ✅👍🏻🏼🏽🏾🏿!.,।")
    text = re.sub(r"[,\s]+", " ", text)
    return bool(
        re.fullmatch(
            r"(?:बिल्कुल|हाँ ठीक है|haan thik hai|yup|perfect|ok thanks|okay thanks|yes that's fine|yes that is fine|yes please confirm|yes confirm it|go ahead|book it|that's right|that's correct|"
            r"yes go ahead|yes that works|sounds good|sounds great|that works|works for me|all good|ok done|done|kar do|kardo|yes book it|yes please do|please confirm|i confirm|ठीक है|हाँ जी|हां जी|जी हाँ|जी हां|सही है|சரி|ஆமாம்|ஆமா|சரி தான்|seri|sari|aama|thik hai|theek hai|bilkul|sahi hai|haan ji|hanji|haanji|ji haan|yes|yep|yeah|"
            r"haan|han|ha|हाँ|हां|ஆம்|ok|okay|confirm|confirmed|correct|sure)"
            r"(?: (?:bhai|yaar|bro|sir|ma'am|mam|ji))?"
            r"(?: (?:that's correct|correct|sahi hai|सही है|சரி|please|please do|confirm|do it|bilkul|kar do|kardo|theek hai|thik hai|ठीक है|कर दीजिए|சரிதான்))?",
            text,
        )
    )


PAYMENT = re.compile(
    r"\b(?:pay|settle)(?:\s+(?:it|the|my|up|amount|bill|balance|this)){0,3}\s+(?:electronically|digitally)\b|"
    r"\b(?:bank|account|amount|paisa|paise|pese)\b.{0,38}\btransfer (?:karna|karni|kardu|karu|karoon|karun|kar du|kar doon)\b|"
    r"\b(?:paytm|phonepe|gpay) (?:kar dunga|karunga|se pay karunga|se bhar dunga)\b|"
    r"\b(?:gpay|phonepe|paytm|upi|online|payment) (?:ka |ki )?link\b|\bonline la pay\b|"
    r"\b(?:use|via|using|with) (?:phonepe|gpay|paytm)\b|फोनपे से|"
    r"\blink .{0,40}\bpay by card\b|"
    r"\b(?:upi|on[ -]?line|pre[ -]?paid|(?:payment|pay|prepayment) (?:ka |ki )?(?:link|url)|pay (?:by|with|via|using) (?:a |my )?(?:card|gpay|phonepe|paytm)|card payment|pay digitally|pay in advance|pay ahead of time|pay beforehand|pay now|pay first|prepay)\b|ऑनलाइन|आनलाइन|यूपीआई|पेमेंट लिंक|ஆன்லை|யுபிஐ|கட்டண இணைப்ப"
)
REFUSAL = re.compile(
    r"\b(?:cancel|rto)\b|(?:did not|didn't|never) (?:place|placed|make|made) (?:this |the |an )?order|(?:not|isn't) my (?:order|parcel)|refuse (?:this|the) (?:parcel|order)|never ordered|not ordered|didn't order|did not order|send (?:it|this) back|"
    r"\b(?:take (?:this|the|my) (?:parcel|order) back|send (?:them|the parcel|the order) back|"
    r"(?:order|purchase) (?:wasn't|was not) made by me|lautado|lauta do)\b|कैंसिल कर|(?:பொருள்|பார்சல்|ஆர்டர்) தேவையில்லை|"
    r"\breturn kar (?:do|dijiye)\b|"
    r"\b(?:(?:order|parcel) (?:venam|vendaam)|return pann(?:unga|u|idunga)|naan order pannala|(?:ye |yeh )?mera (?:order|parcel) (?:nahi|nhi) hai)\b|"
    r"return (?:it|this|to sender)|refuse (?:the )?delivery|do not want|don't want|"
    r"(?:do not|don't|no longer) need (?:it|this|the (?:parcel|order|item))|"
    r"nahi chahiye|nhi chahiye|wapas|vapas|wapis|waapas|order (?:hi )?(?:nahi|nhi) kiya|"
    r"(?:order |parcel |ye )?(?:maine )?(?:nahi|nhi) (?:mangaya|mangwaya)|रद्द|वापस|नहीं चाहिए|ऑर्डर नहीं किया|मंगाया (?:ही )?नहीं|नहीं मंगाया|(?:என்|என்னுடைய) ஆர்டர் இல்லை|ரத்து|வேண்டாம்|ஆர்டர் செய்யவில்லை|திருப்பி அனுப்ப"
)


# A payment method mentioned in a question is not necessarily a request to use it.
PRICE_REQUEST = re.compile(
    r"\b\d{1,3}\s*(?:%|percent)\s*off\b|"
    r"\b(?:refund|discount|cashback|free (?:delivery|shipping)|reduce (?:the )?(?:cost|amount|price)|lower (?:the )?price)\b"
    r"|\b(?:drop|lower|remove|waive|reduce)\w* (?:the )?(?:delivery|shipping|courier) (?:charges?|fees?)\b"
    r"|\b(?:daam|paisa|paise|price|rate|amount|charges?) (?:thoda |aur )?(?:kam|kum|ghata)\b"
    r"|छूट|रिफंड|मुफ्त डिलीवरी|(?:दाम|पैसे|कीमत|राशि|पैसा) (?:थोड़ा )?(?:कम|घटा)|தள்ளுபடி|பணத்தைத் திருப்பி|விலையில் சலுகை"
)
LOCATION_ERROR = re.compile(
    r"\b(?:driver|courier|delivery|agent|rider|parcel)\b.{0,65}\b(?:wrong|different|neighbou?ring|adjacent) (?:house|building|door|apartment|location|block)\b"
)

SETTLED_PAYMENT = re.compile(
    r"\b(?:finished (?:the )?(?:upi |online )?payment|transferred|settled|sent (?:the |my )?(?:amount|funds|money)|already (?:paid|deposited)|debited|charged|paid in full|payment went through|payment (?:was )?successful|paise bhej diye|payment ho (?:gaya|gya)|bhar diya)\b"
    r"|भुगतान हो|हो चुका|हो चुकी|भर दिए|भेज दि|जमा कर|पैसे कट|செலுத்திய|செலுத்திவிட்ட|அனுப்பிவிட்ட|செலுத்தினேன்|கட்டிவிட்ட"
)
PAYMENT_OBJECTION = re.compile(
    r"\b(?:fee|fees|how much|charge|cost|got (?:a |the |my )?(?:upi|payment|pay|prepaid) link|pending|check|browse|when|why|where|who|track(?:ing)?|trace|status|store|shopping|shop|website|refund|scam|pay me|refuse|decline|avoid|unable|won't|dont|can't|cash only|cod only|charged|deducted|debited|completed|done|successful|failed|received)\b"
    r"|नकद ही|ऑनलाइन नहीं|नहीं करना|पहले (?:ही )?|कर (?:दिया|चुका|चुकी)|हो गया|कट गए|पेमेंट हो|भुगतान किया|करना नहीं|मत भेज|முடியாது|ஏற்கனவே|செலுத்தி|கட்டிவிட்ட|வேண்டாம்|பிடித்தம்|(?:payment|pay|paisa|transfer|transaction|upi) (?:ho (?:gaya|gya)|kar (?:diya|diya tha|chuka|chuki))|pehle hi|nahi karna|nhi karna|nahi bhejna|karna nahi|nhi kar|karni nahi"
)
RETURN_OBJECTION = re.compile(
    r"\b(?:can't|cannot|kyun|kyu|button|when|why|where|who|cost|penalty|other|previous|different|another|second|dont|avoid|without|already|mistake|accidentally|keep it|changed my mind|still want|not yet|undo|reverse|revoke|mat|matt)\b"
    r"|(?:mat|nahi|nhi) (?:cancel|wapas|vapas)|(?:मत|नहीं|न) (?:भेज|कर|रद्द)|रद्द (?:मत|न |नहीं)|திருப்பி அனுப்பாத|செய்யாத|ரத்து செய்ய வேண்டாம்"
)
UNCERTAIN = re.compile(
    r"\b(?:might|may need|may want|may have to|thinking|considering|unsure|not sure|not confirmed|possibly|hold on|wait|let me (?:think|decide|check|ask|see|verify|confirm|find out|discuss)|still deciding|not decided|shayad|pata nahi|ruk jao)\b"
    r"|शायद|पक्का नहीं|तय नहीं|रुकिए|தெரியவில்லை|தெரியாது|முடிவு செய்யவில்லை|காத்திரு"
)


def conflicts(text, scheduled):
    """Require a new, unambiguous request before collecting consent."""
    payment = bool(PAYMENT.search(text))
    refusal = bool(REFUSAL.search(text))
    if UNCERTAIN.search(text):
        return True
    if payment and re.search(
        r"\b(?:cash|cod) (?:instead|only|hi|please|preferred)\b|\b(?:prefer|keep|stick to) (?:the )?(?:cash|cod)\b",
        text,
    ):
        return True
    if payment and (PAYMENT_OBJECTION.search(text) or SETTLED_PAYMENT.search(text)):
        return True
    if refusal and RETURN_OBJECTION.search(text):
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
        r"\b(?:cancellation|unless|if(?! (?:possible|that helps|that works|convenient)\b)|maybe|perhaps)\b|\bor cancel\b|cancel (?:nahi|mat)|रद्द मत|ரத்து வேண்டாம்",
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


# Repeat only a proposal of the kind the customer is asking about.
REPEAT = re.compile(
    r"(?:please )?(?:repeat (?:that|it)|say (?:that|it) again|repeat yourself)|"
    r"(?:फिर से|दोबारा) (?:बताइए|बताओ|बोलिए)|மீண்டும் (?:சொல்லுங்கள்|சொல்லவும்)"
)
REPEAT_SLOT = re.compile(
    r"(?:what|which) (?:time|day|slot|date) (?:did you (?:say|pick)|was that)|"
    r"(?:pakka )?(?:wahi )?(?:time|slot|din) batao"
)
REPEAT_ADDRESS = re.compile(
    r"(?:which|what) (?:address|pin|landmark) (?:did you (?:get|save)|do you have)"
)
HESITATION = re.compile(
    r"\b(?:give me (?:a|one|some|another|few|[0-9]+) (?:min(?:ute)?s?|sec(?:ond)?s?|moment|time)|wait|hold on|hold off|hang on|just a (?:sec|minute|moment)|"
    r"let me (?:check|ask|see|think|confirm)|i (?:need|have) to (?:ask|check|confirm)|not sure|one moment|"
    r"ek (?:minute|min|second)|ruko|ruk jao)\b|रुको|एक मिनट|ज़रा रुको|கொஞ்சம் பொறு|ஒரு நிமிடம்"
)
