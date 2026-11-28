"""Filer: write the ranked shortlist (markdown + JSON) into output/.

Only items that passed every gate are filed. Rejected items are recorded
in the same files with their rejection reason — the shortlist is also the
evidence log.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def write_shortlist(output_dir: str | Path, passed: list[dict], rejected: list[dict]) -> tuple[Path, Path]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    passed_sorted = sorted(passed, key=lambda i: i.get("score", 0), reverse=True)

    md = [
        "# Guardian Agent — shortlist",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        f"Filed: {len(passed_sorted)} passed, {len(rejected)} rejected.",
        "",
        "## Passed (ranked)",
        "",
    ]
    for rank, item in enumerate(passed_sorted, 1):
        md.append(f"### {rank}. {item['title']} (score {item.get('score')})")
        md.append(f"- Prize: {item.get('prize_amount')} {item.get('prize_currency') or ''}")
        md.append(f"- Deadline: {item.get('deadline') or 'not stated'}")
        md.append(f"- Source: {item.get('source')}")
        md.append(f"- Why it qualifies: free, no deposit, no referral race, no GPU requirement, official source, deadline in future.")
        md.append("")
    md.append("## Rejected")
    md.append("")
    for item in rejected:
        reasons = "; ".join(
            f"{name}: {reason}" for name, (ok, reason) in item["gates"]["results"].items() if not ok
        )
        md.append(f"- **{item['title']}** — {reasons} (source: {item.get('source')})")
    md.append("")

    md_path = output_dir / "shortlist.md"
    md_path.write_text("\n".join(md), encoding="utf-8")

    data = {
        "generated": datetime.now(timezone.utc).isoformat(),
        "passed": [{k: v for k, v in item.items() if k != "gates"} for item in passed_sorted],
        "rejected": [
            {"title": item["title"], "source": item.get("source"),
             "reasons": {k: v[1] for k, v in item["gates"]["results"].items() if not v[0]}}
            for item in rejected
        ],
    }
    json_path = output_dir / "shortlist.json"
    json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return md_path, json_path
