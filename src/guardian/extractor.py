"""Extractor: deterministic, schema-validated extraction. No LLM required.

Default mode is "mock": plain regex/parse extraction over the item fields.
An LLM may be plugged in later (GUARDIAN_LLM_MODE=openai) ONLY to help
fill the same schema — it never decides a gate, and its output is validated
against the same schema. Broken or partial data -> item marked incomplete,
never completed by guessing.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone

REQUIRED_FIELDS = ("title", "source")
OPTIONAL_FIELDS = ("description", "deadline", "prize", "cost", "requirements",
                   "url", "prize_currency", "prize_amount")

MONEY_RE = re.compile(r"(\$|€|£)?\s?(\d[\d,]*\.?\d*)\s?(USD|USDC|USDT|DOLA|ETH|BNB)?", re.I)
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}(?::\d{2})?))?")
FEE_WORDS = re.compile(
    r"\b(fee|deposit|stake|stake\s+required|entry\s+fee|pay\s+to\s+enter|"
    r"capital\s+required|gas\s+fee|buy[- ]in|registration\s+fee)\b", re.I)
REFERRAL_WORDS = re.compile(r"\b(referral|referrals|invit(e|ing|ed)\s+friends|views\s+race|most\s+(views|referrals)|"
                            r"retweet\s+to\s+win|like\s+and\s+share)\b", re.I)
GPU_WORDS = re.compile(r"\b(gpu|nvidia|vram|24\s?gb\s+vram|cuda)\b", re.I)

NEGATED_RE = re.compile(
    r"\bno\s+(entry\s+)?(fee|deposit|stake|capital|payment|referral|gpu)\b"
    r"|\b(no|without)\s+(referral|views)\s+(race|requirement)\b"
    r"|\bfree\b", re.I)


def _strip_negations(text: str) -> str:
    """Remove "no fee / no deposit / no referral race" style negations so a
    source that explicitly says something is NOT required is not flagged
    for mentioning the word."""
    return NEGATED_RE.sub(" ", text)


def extract(raw_item: dict) -> dict:
    """Validate + normalise one raw item into the canonical schema.

    Returns a dict with 'status': 'ok' | 'incomplete', plus the fields.
    """
    item = dict(raw_item)
    missing = [f for f in REQUIRED_FIELDS if not item.get(f)]
    text = " ".join(str(item.get(k, "")) for k in ("title", "description", "requirements"))

    deadline = _parse_deadline(item.get("deadline"))
    prize = _parse_prize(item.get("prize"), text)
    signal_text = _strip_negations(text + " " + str(item.get("cost") or ""))

    extracted = {
        "id": _item_id(item),
        "title": str(item.get("title") or "").strip(),
        "description": str(item.get("description") or "").strip(),
        "source": str(item.get("source") or "").strip(),
        "url": str(item.get("url") or item.get("source") or "").strip(),
        "deadline": deadline,
        "prize_amount": prize["amount"],
        "prize_currency": prize["currency"],
        "cost_text": str(item.get("cost") or "").strip(),
        "requirements": str(item.get("requirements") or "").strip(),
        "signals": {
            "mentions_fee": bool(FEE_WORDS.search(signal_text)),
            "mentions_referral_race": bool(REFERRAL_WORDS.search(signal_text)),
            "mentions_gpu": bool(GPU_WORDS.search(signal_text)),
        },
        "status": "incomplete" if missing else "ok",
        "missing_fields": missing,
    }
    return extracted


def _item_id(item: dict) -> str:
    """Stable id from title + source so duplicates are detectable."""
    key = f"{str(item.get('title', '')).strip().lower()}|{str(item.get('source', '')).strip().lower()}"
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def _parse_deadline(value) -> str | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    match = DATE_RE.search(str(value))
    if not match:
        return None
    date_part = match.group(1)
    time_part = match.group(2) or "23:59:59"
    try:
        dt = datetime.fromisoformat(f"{date_part}T{time_part}")
        return dt.replace(tzinfo=timezone.utc).isoformat()
    except ValueError:
        return None


def _parse_prize(value, text: str) -> dict:
    for candidate in (value, text):
        if not candidate:
            continue
        match = MONEY_RE.search(str(candidate))
        if match:
            amount = float(match.group(2).replace(",", ""))
            currency = (match.group(3) or match.group(1) or "").upper().lstrip("$")
            return {"amount": amount, "currency": currency or "USD"}
    return {"amount": None, "currency": None}
