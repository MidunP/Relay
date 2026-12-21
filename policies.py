"""Brand policies are loaded once, validated and applied before any offered action."""

import json
import os
from pathlib import Path

LANGUAGES = ("en", "hinglish", "hi", "ta")
ACTIONS = ("reattempt", "address_update", "prepaid", "rto")
DEFAULT = {"tone": "neutral", "languages": LANGUAGES, "actions": ACTIONS}
GREETINGS = {
    "neutral": ("", "", "", ""),
    "warm": ("Hello! ", "Namaste! ", "नमस्ते! ", "வணக்கம்! "),
    "formal": ("Greetings. ", "Namaskar. ", "नमस्कार। ", "வணக்கங்கள். "),
}


def validate(config):
    if not isinstance(config, dict):
        raise ValueError("Brand configuration must be a JSON object")
    result = {}
    for name, overrides in config.items():
        if not isinstance(overrides, dict) or overrides.keys() - DEFAULT.keys():
            raise ValueError(f"Invalid policy options for {name}")
        policy = DEFAULT | overrides
        if policy["tone"] not in GREETINGS:
            raise ValueError(f"Unknown greeting tone for {name}")
        for field in ("languages", "actions"):
            values = policy[field]
            if not isinstance(values, (list, tuple)) or any(
                v not in DEFAULT[field] for v in values
            ):
                raise ValueError(f"Invalid {field} for {name}")
        if not policy["languages"]:
            raise ValueError(f"Missing fallback language for {name}")
        result[name] = policy
    return result


path = Path(os.getenv("BRAND_CONFIG") or Path(__file__).with_name("brands.json"))
POLICIES = validate(json.loads(path.read_text(encoding="utf8")))


def policy(c):
    return POLICIES.get(c["brand"], DEFAULT)


def greeting(c):
    return GREETINGS[policy(c)["tone"]][LANGUAGES.index(c["lang"])]


def allowed(c, action):
    return action == "opt_out" or (
        c["lang"] in policy(c)["languages"] and action in policy(c)["actions"]
    )
