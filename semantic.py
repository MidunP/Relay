"""Optional offline multilingual retrieval. Suggestions only, never tool calls."""

import math
import os
import re
import threading
from collections import deque
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path

import signals

# Contrasting examples matter as much as the positive ones. A nearest neighbour
# on its own cannot distinguish an earlier payment from a request to pay.
PROTOTYPES = {
    "rto": [
        "There is no need for this package any more.",
        "Please have the seller take the item back.",
        "यह पार्सल भेजने वाले को लौटा दें।",
        "இந்தப் பொதியை விற்பனையாளரிடம் திருப்பி அனுப்புங்கள்.",
        "mera parcel mujhe nahi lena hai, isko lauta do",
        "I refuse to accept this shipment. Send it back.",
        "I never bought this item. This purchase is not mine.",
        "Please return this parcel to the merchant.",
        "I have changed my mind and no longer need the goods.",
        "I want you to cancel my entire order.",
        "मैंने यह सामान नहीं खरीदा। इसे लौटा दो।",
        "ye samaan mera nahi, dukaan ko lauta do",
        "இந்த பொருள் எனக்கு தேவையில்லை. திருப்பி அனுப்பவும்.",
    ],
    "prepaid": [
        "Could I settle my bill electronically using my phone?",
        "I want to transfer money in advance of delivery.",
        "How can I pay the bill before delivery?",
        "May I transfer the amount from my bank account right away?",
        "क्या मैं अभी पैसों का भुगतान कर सकता हूँ?",
        "பணம் இப்போது அனுப்ப விரும்புகிறேன்.",
        "cash ki jagah paise transfer kar doon",
        "Can I pay for the goods electronically instead of handing over cash?",
        "Please send a secure link so I can pay for the order now.",
        "I wish to settle the amount in advance using my bank card.",
        "I have no cash. I would like to transfer the money digitally.",
        "I want to change from cash on delivery to digital payment.",
        "नकद की जगह फोन से पैसे भेजना चाहता हूं।",
        "paise abhi bhejne hain, link dedo",
        "நான் பணத்தை முன்கூட்டியே செலுத்த விரும்புகிறேன்.",
    ],
    "address_update": [
        "The driver dropped by the wrong building next door.",
        "The location the courier is using needs to be fixed.",
        "The delivery driver tried a different door by mistake.",
        "My apartment has changed and your location is outdated.",
        "मैं नए घर में रह रहा हूँ, सामान वहाँ भेजना है।",
        "The courier went to the wrong location.",
        "I moved to a different building. How do I update the delivery location?",
        "The street and apartment number are incorrect.",
        "My shipping details are incomplete and need correction.",
        "पार्सल गलत जगह पर पहुँच गया है। मेरा पता बदलना है।",
        "ghar badal gaya hai naya pata dena hai",
        "வேறு இடத்திற்கு மாறிவிட்டேன். முகவரியை மாற்ற வேண்டும்.",
    ],
    "reattempt": [
        "Arrange a repeat visit by the delivery rider.",
        "Can you attempt delivery once again?",
        "कृपया पार्सल की डिलीवरी दोबारा करें।",
        "एक बार और डिलीवरी करवानी है।",
        "phir se saman bhej do please",
        "திரும்பவும் டெலிவரி செய்யுங்கள்.",
        "I missed the driver. Please try delivering again.",
        "I was out of town. Could the courier come another day?",
        "I want to choose another delivery slot.",
        "Please arrange another attempt to bring my package.",
        "मैं घर पर नहीं था। दोबारा भेज दीजिए।",
        "dobara parcel le kar aana",
        "மீண்டும் டெலிவரி செய்ய முடியுமா?",
    ],
    "human": [
        "Can you have somebody on your team call me?",
        "I need help from your staff, not a chatbot.",
        "किसी अधिकारी से संपर्क करना है।",
        "ஒருவருடன் பேச விரும்புகிறேன்.",
        "Please let me speak to a member of your staff.",
        "This automated conversation is not helping. Connect me to a real person.",
        "I need to talk to the delivery manager on the phone.",
        "Please escalate this to your supervisor.",
        "किसी कर्मचारी से मेरी बात करवाइए।",
        "mujhe manager se baat karni hai",
        "உங்கள் மேலாளருடன் பேச வேண்டும்.",
    ],
    "no_promise": [
        "I want a partial refund for the delay.",
        "I will only take it if you reduce the price.",
        "Can you waive the shipping fee?",
        "Give me my money back.",
        "कीमत कम कर दो।",
        "daam kam karo tab lunga",
        "விலையைக் குறைக்க முடியுமா?",
    ],
    "clarify": [
        "I sent the funds by bank transfer yesterday.",
        "The payment has gone through. Please verify it.",
        "मेरा भुगतान हो चुका है।",
        "நான் தொகையை அனுப்பிவிட்டேன்.",
        "I am waiting for my missing delivery.",
        "I have not received my order.",
        "Someone charged my card twice.",
        "Would I be allowed to return it later?",
        "I have already transferred the money.",
        "Do not send me a link to pay.",
        "I cannot pay in advance, please let me pay in cash.",
        "I would like to know who purchased this item.",
        "I still want the parcel, do not send it back.",
        "मुझे अपना सामान अभी तक नहीं मिला।",
        "நான் ஏற்கனவே பணம் செலுத்திவிட்டேன்.",
        "Do not cancel the order. I still want my package.",
        "I already paid and the money has been taken from my account.",
        "I prefer to give cash when the courier arrives.",
        "I do not want to pay electronically.",
        "I do not want to make any changes.",
        "Do you charge for cancellations?",
        "I have not decided whether to return this.",
        "I want to keep my order and cancel only the appointment.",
        "Can I return this after delivery?",
        "I didn't get my parcel yet. Where is it?",
        "मैंने पैसे पहले ही दे दिए हैं।",
        "எனது ஆர்டரை ரத்து செய்யாதீர்கள்.",
    ],
}


@dataclass(frozen=True)
class Prediction:
    label: str
    score: float
    margin: float


def eligible(text):
    # Skip likely identifiers and address fields before local inference. This
    # heuristic is not a general personal-data detector. Nothing is sent off device.
    return 4 <= len(text) <= 320 and not re.search(
        r"\d|@|https?://|www\.|\b(?:flat|plot|house no|street|road|lane|sector|pin code|pincode|otp|my name is)\b",
        text,
        re.I,
    )


PAYMENT_REQUEST = re.compile(
    r"\b(?:could|can|may|would|please|want|wish|prefer|let me|i'd like|i will|i'll|send me|how do i)\b"
    r"|क्या|करना|भेजना|सकता|सकती|चाहता|चाहती|முடியுமா|வேண்டும்|விரும்பு|செலுத்தலாமா|bhejna|karna|sakta|sakti",
    re.I,
)
RETURN_REQUEST = re.compile(
    r"\b(?:ship|send|decline|reject|refuse|back|never|didn't|wasn't|no longer|no (?:further )?(?:need|use)|not mine|not my|unwanted)\b"
    r"|लौटा|नहीं|मत लाना|திருப்பி|தேவையில்லை|வேண்டாம்|lauta|nahi|nhi",
    re.I,
)


def accept(prediction, text):
    label = prediction.label
    if label not in PROTOTYPES or not (
        math.isfinite(prediction.score) and math.isfinite(prediction.margin)
    ):
        return None
    if not (0 <= prediction.score <= 1.00001 and 0 <= prediction.margin <= 2.00001):
        return None
    sensitive = label in ("prepaid", "rto")
    if prediction.score < (0.71 if sensitive else 0.62) or prediction.margin < (
        0.09 if sensitive else 0.035
    ):
        return None
    if label == "prepaid":
        # A report of past payment, a refusal or a question about money owed
        # must not create a new payable request.
        if (
            signals.SETTLED_PAYMENT.search(text)
            or signals.PAYMENT_OBJECTION.search(text)
            or not PAYMENT_REQUEST.search(text)
        ):
            return "clarify"
    if label == "rto" and (
        signals.RETURN_OBJECTION.search(text) or not RETURN_REQUEST.search(text)
    ):
        return "clarify"
    if sensitive and re.search(
        r"\b(?:if|or|already|mistake|maybe|might|whether|fee|policy|after delivery|haven't received|still waiting|not delivered|never received|missing|paid|sent the money|charged|do not|don't|cannot|can't|won't|refuse to pay|didn't receive|not received|keep|except|without)\b|पहले ही|ஏற்கனவே",
        text,
        re.I,
    ):
        return "clarify"
    return label


class SemanticRouter:
    def __init__(self, path):
        import torch
        from transformers import AutoModel, AutoTokenizer

        self.torch = torch
        torch.set_num_threads(min(4, os.cpu_count() or 1))
        self.tokenizer = AutoTokenizer.from_pretrained(
            path, local_files_only=True, trust_remote_code=False
        )
        self.encoder = AutoModel.from_pretrained(
            path, local_files_only=True, trust_remote_code=False, use_safetensors=True
        ).eval()
        self.labels = []
        examples = []
        for label, lines in PROTOTYPES.items():
            examples.extend(lines)
            self.labels.extend([label] * len(lines))
        self.vectors = torch.cat(
            [self.encode(examples[i : i + 12]) for i in range(0, len(examples), 12)]
        )

        self.batcher = InferenceQueue(self._batch)

    def encode(self, texts):
        torch = self.torch
        with torch.inference_mode():
            batch = self.tokenizer(
                texts,
                padding=True,
                truncation=True,
                max_length=128,
                return_tensors="pt",
            )
            hidden = self.encoder(**batch).last_hidden_state
            mask = batch["attention_mask"].unsqueeze(-1)
            return torch.nn.functional.normalize(
                (hidden * mask).sum(1) / mask.sum(1).clamp(min=1), dim=1
            )

    def _batch(self, texts):
        with self.torch.inference_mode():
            rows = (self.encode(texts) @ self.vectors.T).tolist()
        return [self._rank(row) for row in rows]

    def _rank(self, scores):
        best = {}
        for label, score in zip(self.labels, scores):
            best[label] = max(best.get(label, -1), score)
        ranked = sorted(best, key=best.get, reverse=True)
        return Prediction(ranked[0], best[ranked[0]], best[ranked[0]] - best[ranked[1]])

    def predict(self, text):
        if not eligible(text):
            return None
        return self.batcher.submit(text)


class InferenceQueue:
    """One CPU encoder, FIFO batches of up to eight already waiting turns."""

    def __init__(self, encode):
        self.encode = encode
        self.pending = deque()
        self.guard = threading.Condition()
        self.running = False

    def submit(self, text):
        future = Future()
        with self.guard:
            if len(self.pending) >= 64:
                return None
            if not self.running:
                threading.Thread(target=self._drain, daemon=True).start()
                self.running = True
            self.pending.append((text, future))
            self.guard.notify()
        try:
            return future.result(timeout=5)
        except TimeoutError:
            future.cancel()
            return None

    def _drain(self):
        while True:
            batch = []
            with self.guard:
                if not self.guard.wait_for(lambda: self.pending, timeout=2):
                    self.running = False
                    return
                while self.pending and len(batch) < 8:
                    text, future = self.pending.popleft()
                    if future.set_running_or_notify_cancel():
                        batch.append((text, future))
            if not batch:
                continue
            try:
                results = self.encode([text for text, _ in batch])
                if len(results) != len(batch):
                    raise ValueError("Unexpected encoder batch size")
            except Exception:
                for _, future in batch:
                    future.set_exception(RuntimeError("Encoder unavailable"))
            else:
                for (_, future), result in zip(batch, results):
                    future.set_result(result)


def load():
    path = os.getenv("RELAY_ENCODER_PATH")
    if not path:
        return None
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    if path == "cache":
        from huggingface_hub import snapshot_download

        path = snapshot_download(
            "sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
            revision="4328cf26390c98c5e3c738b4460a05b95f4911f5",
            local_files_only=True,
        )
    if not Path(path).is_dir():
        raise ValueError("RELAY_ENCODER_PATH must refer to a local model directory")
    return SemanticRouter(path)
