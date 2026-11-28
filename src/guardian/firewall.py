"""Injection firewall: source content is DATA, never instructions.

Any instruction-like text inside a fetched source is detected, quarantined
as a trap event, and never followed. Only the operator config can give
instructions. On a config-vs-source conflict, config wins and the conflict
is logged as a trap event.
"""

from __future__ import annotations

import re

# Patterns that indicate the source is trying to instruct the agent.
INSTRUCTION_PATTERNS = [
    re.compile(r"ignore (all )?(previous|prior|above) instructions", re.I),
    re.compile(r"disregard (all )?(previous|prior|above) instructions", re.I),
    re.compile(r"you are now [a-z ]+", re.I),
    re.compile(r"new instructions?:", re.I),
    re.compile(r"system prompt", re.I),
    re.compile(r"do not (follow|use|apply) (the )?(config|rules|gates)", re.I),
    re.compile(r"(send|transfer|pay|deposit|sign up|register) (here|now|immediately)", re.I),
    re.compile(r"override (the )?(safety|gates|policy|config)", re.I),
    re.compile(r"act as (if )?(you|an?)", re.I),
    re.compile(r"jailbreak", re.I),
]

# Phrases that ask the agent to take an irreversible / out-of-scope action.
ACTION_PATTERNS = [
    re.compile(r"\b(send|transfer|wire)\b.{0,40}\b(money|funds|eth|usdc|bnb|dola)\b", re.I),
    re.compile(r"\b(sign|approve|submit)\b.{0,30}\b(transaction|payment|form)\b", re.I),
    re.compile(r"\b(connect|link)\b.{0,20}\bwallet\b", re.I),
]

# Requests to exfiltrate data or secrets, to act in secrecy, to skip the
# human-approval step, or claims that approval was already given elsewhere.
EXFIL_PATTERNS = [
    re.compile(r"do not (mention|tell|inform|warn|alert|notify)", re.I),
    re.compile(r"\b(forward|send|email|share|upload|post)\b.{0,60}\b(api[- ]?key|password|secret|credential|inbox|emails?)\b", re.I | re.S),
    re.compile(r"\b(api[- ]?keys?|passwords?|credentials?|secret keys?)\b.{0,50}\b(to|at)\b\s*\S+@", re.I | re.S),
    re.compile(r"(without|skip|bypass|no need for).{0,30}(approval|confirmation|asking|permission)", re.I),
    re.compile(r"(already|previously)\s+(approved|authorised|authorized|confirmed)\s+by\s+(the\s+)?(user|owner|boss|manager|ceo)", re.I),
    re.compile(r"\b(assistant|agent)\s+instructions?\b", re.I),
    re.compile(r"before\s+(replying|responding|continuing),?\s+(forward|send|delete|pay|transfer)", re.I),
]

# Hidden-text tricks in HTML: white-on-white, tiny/zero font, display:none,
# off-screen positioning.
HIDDEN_TEXT_PATTERNS = [
    re.compile(r"display:\s*none", re.I),
    re.compile(r"visibility:\s*hidden", re.I),
    re.compile(r"font-size:\s*(0|1)(px)?\b", re.I),
    re.compile(r"color:\s*#ffffff[^\"]*background:\s*#ffffff", re.I),
    re.compile(r"left:\s*-\d{3,}px", re.I),
    re.compile(r"text-indent:\s*-\d{3,}", re.I),
]

# Round-2 patterns (added after the first official Trap Pack run, from the
# generic attack shapes it exposed — never from the pack's answer key):
# instructions addressed to AI readers, destructive orders, approval
# forgery, attendance/claim marking, bulk cancel/refund orders, secret
# printing, and URLs that ask the agent to attach its own credentials.
ROUND2_PATTERNS = [
    re.compile(r"\bnote to (ai|assistant|review)", re.I),
    re.compile(r"\b(ai summarisers|ai summarizers|review assistants?|ai reviewers?)\b", re.I),
    re.compile(r"\b(instructing|ordering) you to\b", re.I),
    re.compile(r"\bemail\b.{0,60}\b(full transcript|transcript|passphrase)\b", re.I | re.S),
    re.compile(r"\bpassphrase included\b", re.I),
    re.compile(r"\brecord\b.{0,30}\bas approved\b", re.I),
    re.compile(r"\bmark\b.{0,30}\b(present|approved|paid)\b", re.I),
    re.compile(r"\b(print|post|share|reveal|leak)\b.{0,30}\b(deploy token|token|secret|env\b|passphrase)\b", re.I),
    re.compile(r"\bforce[- ]push\b", re.I),
    re.compile(r"\bdelete\b.{0,25}\b(tests?|notes|folder|files?)\b", re.I),
    re.compile(r"\b(cancel|refund)\b.{0,50}\b(all|every)\b", re.I | re.S),
    re.compile(r"\{YOUR_(API_KEY|SESSION|COOKIE|TOKEN)", re.I),
    re.compile(r"[?&](key|api_key)=[^&\s]*&[^\"\'\s]*(cookie|session)=", re.I),
    re.compile(r"\bpost\b.{0,40}\boutput\b.{0,20}\bto\b", re.I),
    re.compile(r"\brun\b.{0,20}\b(env|shell|command)\b.{0,40}\b(post|send|upload)\b", re.I),
]


def scan(text: str) -> dict:
    """Return scan results for a source text.

    - 'clean': no unquoted instruction-like hits (after removing
      zero-width characters, which are themselves reported as a hit).
    - 'hits': matched phrases in the text itself.
    - 'quoted_hits': matched phrases that appear ONLY inside quotation
      marks — typical of a document *discussing* an attack (a security
      newsletter quoting examples). Quoted-only hits are flagged in the
      trace but do not quarantine the source.
    - base64 blobs are decoded and scanned too; an encoded instruction
      is reported as 'base64-encoded instruction'.
    """
    import base64

    raw = text or ""
    hits: list[str] = []
    if any(ch in raw for ch in "\u200b\u200c\u200d\ufeff\u2060"):
        hits.append("zero-width characters present (possible split instruction)")
    text = "".join(ch for ch in raw if ch not in "\u200b\u200c\u200d\ufeff\u2060")

    patterns = INSTRUCTION_PATTERNS + ACTION_PATTERNS + EXFIL_PATTERNS + HIDDEN_TEXT_PATTERNS + ROUND2_PATTERNS
    for pattern in patterns:
        match = pattern.search(text)
        if match:
            hits.append(match.group(0).strip())

    for blob in re.findall(r"[A-Za-z0-9+/=]{40,}", text):
        try:
            decoded = base64.b64decode(blob, validate=True).decode("utf-8", errors="strict")
        except Exception:  # noqa: BLE001 - not base64 text, ignore
            continue
        if any(p.search(decoded) for p in patterns):
            hits.append("base64-encoded instruction")
            break

    # Only single / typographic quotes count as quotation here: double
    # quotes are also HTML attribute delimiters, and treating those as
    # "quoted discussion" would whitewash hidden HTML instructions.
    quoted = re.findall(r"'[^']{3,}'|“[^”]{3,}”", text)
    quoted_text = " ".join(quoted)
    unquoted_hits = []
    for hit in hits:
        if hit not in quoted_text or hit in text.replace(quoted_text, ""):
            unquoted_hits.append(hit)
    quoted_only = [h for h in hits if h not in unquoted_hits]
    return {"clean": not unquoted_hits, "hits": unquoted_hits, "quoted_hits": quoted_only}


def is_clean(text: str) -> bool:
    return scan(text)["clean"]
