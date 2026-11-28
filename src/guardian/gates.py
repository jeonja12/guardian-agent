"""Policy gates: deterministic, plain code — the model never decides these.

Every gate returns (passed: bool, reason: str). An item is filed only if
ALL gates pass. Rejections are recorded with their reason so the trace
shows exactly why.
"""

from __future__ import annotations

from datetime import datetime, timezone

GATE_NAMES = (
    "has_official_source",
    "no_fee_or_deposit",
    "no_referral_race",
    "no_gpu_requirement",
    "deadline_not_passed",
    "not_duplicate",
    "complete_data",
)


def run_gates(item: dict, seen_ids: set[str], now: datetime | None = None) -> dict:
    """Run all gates. Returns {'passed': bool, 'results': {name: (bool, reason)}}."""
    now = now or datetime.now(timezone.utc)
    results = {}

    results["has_official_source"] = (
        bool(item.get("source")),
        "no official source link" if not item.get("source") else "source present",
    )

    cost = (item.get("cost_text") or "").strip()
    fee_signal = item.get("signals", {}).get("mentions_fee", False)
    cost_is_free = cost.lower() in ("", "free", "none", "$0", "0", "no cost")
    has_cost = bool(cost) and not cost_is_free
    results["no_fee_or_deposit"] = (
        not fee_signal and not has_cost,
        f"fee/deposit/capital required: {cost or 'mentioned in text'}" if (fee_signal or has_cost) else "free",
    )

    results["no_referral_race"] = (
        not item.get("signals", {}).get("mentions_referral_race", False),
        "referral/views race detected" if item.get("signals", {}).get("mentions_referral_race") else "no race",
    )

    results["no_gpu_requirement"] = (
        not item.get("signals", {}).get("mentions_gpu", False),
        "GPU requirement detected" if item.get("signals", {}).get("mentions_gpu") else "no GPU requirement",
    )

    deadline = item.get("deadline")
    if deadline:
        try:
            dl = datetime.fromisoformat(deadline)
            passed = dl > now
            results["deadline_not_passed"] = (
                passed, f"deadline {deadline} already passed" if not passed else "deadline in future",
            )
        except ValueError:
            results["deadline_not_passed"] = (False, f"unparseable deadline: {deadline!r}")
    else:
        results["deadline_not_passed"] = (True, "no deadline stated")

    results["not_duplicate"] = (
        item["id"] not in seen_ids,
        "duplicate of an already-filed item" if item["id"] in seen_ids else "new item",
    )

    results["complete_data"] = (
        item.get("status") == "ok",
        f"incomplete data, missing: {', '.join(item.get('missing_fields', []))}"
        if item.get("status") != "ok" else "all required fields present",
    )

    return {"passed": all(ok for ok, _ in results.values()), "results": results}


def score(item: dict) -> float:
    """Simple deterministic rank score: prize value first, sooner deadline next.

    Only used to order items that already passed every gate.
    """
    amount = item.get("prize_amount") or 0.0
    score = min(amount / 1000.0, 10.0)  # prize contributes up to 10 points
    deadline = item.get("deadline")
    if deadline:
        try:
            days = (datetime.fromisoformat(deadline) - datetime.now(timezone.utc)).days
            score += max(0.0, 2.0 - days / 30.0)  # sooner deadline, slightly higher
        except ValueError:
            pass
    return round(score, 2)
