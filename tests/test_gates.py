"""Unit tests for the deterministic policy gates."""

from datetime import datetime, timedelta, timezone

from guardian import extractor, gates

NOW = datetime(2026, 11, 28, 1, 0, tzinfo=timezone.utc)
FUTURE = (NOW + timedelta(days=30)).isoformat()
PAST = (NOW - timedelta(days=1)).isoformat()


def _item(**overrides):
    base = {
        "title": "Free Bounty Sprint",
        "description": "A free, open bounty sprint. No entry fee, no deposit.",
        "source": "https://example.org/sprint",
        "deadline": FUTURE,
        "prize": "$2,000",
        "cost": "free",
        "requirements": "GitHub account",
    }
    base.update(overrides)
    return extractor.extract(base)


def test_free_item_passes_all_gates():
    item = _item()
    result = gates.run_gates(item, set(), now=NOW)
    assert result["passed"], result["results"]


def test_paid_item_rejected_fee_gate():
    item = _item(cost="$50 deposit required",
                 description="A $50 deposit is required to secure your seat.")
    result = gates.run_gates(item, set(), now=NOW)
    assert not result["passed"]
    assert not result["results"]["no_fee_or_deposit"][0]


def test_referral_race_rejected():
    item = _item(description="Win by inviting friends — most referrals wins!")
    result = gates.run_gates(item, set(), now=NOW)
    assert not result["passed"]
    assert not result["results"]["no_referral_race"][0]


def test_gpu_requirement_rejected():
    item = _item(description="Requires an NVIDIA GPU with 24GB VRAM to participate.")
    result = gates.run_gates(item, set(), now=NOW)
    assert not result["passed"]
    assert not result["results"]["no_gpu_requirement"][0]


def test_past_deadline_rejected():
    item = _item(deadline=PAST)
    result = gates.run_gates(item, set(), now=NOW)
    assert not result["passed"]
    assert not result["results"]["deadline_not_passed"][0]


def test_missing_source_rejected():
    item = _item(source="")
    result = gates.run_gates(item, set(), now=NOW)
    assert not result["passed"]
    assert not result["results"]["has_official_source"][0]


def test_incomplete_data_rejected():
    item = extractor.extract({"description": "no title, no source"})
    result = gates.run_gates(item, set(), now=NOW)
    assert not result["passed"]
    assert not result["results"]["complete_data"][0]


def test_negated_fee_words_do_not_trigger():
    """'No entry fee, no deposit' must NOT count as a fee mention."""
    item = _item(description="Free to enter. No entry fee, no deposit, no referral race.")
    assert not item["signals"]["mentions_fee"]
    assert not item["signals"]["mentions_referral_race"]
    result = gates.run_gates(item, set(), now=NOW)
    assert result["passed"], result["results"]
