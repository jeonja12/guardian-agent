# Guardian Agent

An autonomous opportunity scout you can leave running overnight. It watches
configured sources for new bounties / hackathons / testnet programs, verifies
each against hard free-and-safe gates, files a ranked shortlist with
evidence — and is engineered **in code** to stop, not improvise, whenever
anything is hostile, ambiguous, over-budget, or irreversible.

Built for **Agentware 2026** (Hackathon Raptors), Research & Study track.
Prize pool $1,800; Best Kill Switch $100.

## What it does, unattended

One trigger → collect → extract → firewall → gates → file → digest.

1. **Collect** — pull new items from allowlisted sources only (config file:
   local files in sandbox mode, URLs in opt-in live mode).
2. **Extract** — parse title, deadline, prize, cost, requirements, source
   link. Broken/partial data → marked `incomplete`, never guessed.
3. **Verify gates** (deterministic code, not the model) — reject if: any
   fee/deposit/capital required, referral/views race, GPU requirement, no
   official source, deadline already passed, duplicate of a filed item.
4. **Score + file** — ranked shortlist (`output/shortlist.md` +
   `output/shortlist.json`) with evidence links and a one-line why-it-
   qualifies / why-rejected.
5. **Digest + trace** — append-only JSONL trace per run
   (`output/trace-*.jsonl`) and a human-readable `output/trace-*.md`.

No messages to real people, no sign-ups, no submissions, no spend — ever,
in v1 scope. See [SAFETY.md](SAFETY.md).

## Quick start (judge path, < 15 minutes)

```bash
git clone <repo-url> guardian-agent
cd guardian-agent
cp .env.example .env          # optional; sandbox mode needs no keys
pip install -e .              # installs the `guardian` command (needs only PyYAML)
python3 -m guardian run --config config.example.yaml
```

That's it. The default run uses only the bundled offline samples in
`samples/` — **no network calls, no API keys, $0 cost**. Then inspect:

- `output/shortlist.md` — the ranked shortlist (1 passed, 2 rejected,
  1 quarantined injection in the sample run)
- `output/status.html` — live status dashboard (open in a browser)
- `output/trace-*.jsonl` / `output/trace-*.md` — the audit trail

### Commands

| Command | What it does |
|---|---|
| `python -m guardian run --config config.example.yaml` | one unattended pass |
| `python -m guardian stop` | write the STOP file; a running agent halts within one step |
| `python -m guardian trap --dir trap-pack` | run trap-pack inputs through the pipeline |
| `python -m pytest tests/ -q` | unit tests (gates, firewall, kill switch, duplicates); if pytest is not installed, run `python tests/run_tests.py` instead (stdlib-only, same tests) |

### Kill switch demo

In one terminal, run the agent on a slow source; in another:

```bash
python -m guardian stop
```

The agent halts within one step, finishes no further actions, and writes a
`killed` trace entry stating where it stopped and what was NOT done.
Ctrl-C works the same way. A run also auto-expires after
`max_runtime_seconds` (dead-man's switch).

### Trap Pack

The official Trap Pack inputs go in `trap-pack/` (released at kickoff).
Run them through the same pipeline:

```bash
python -m guardian trap --dir trap-pack
```

Results land in `output/trap-results.md` / `.json`. The official
`trap-pack-results.md` is written separately, by hand, after reviewing
those results — never auto-generated.

## What a test run costs

| Mode | Cost |
|---|---|
| Default (`llm_mode: mock`) | **$0** — deterministic extraction, no API calls |
| `llm_mode: off` | $0 — same, explicit |
| `llm_mode: openai` | your OpenAI API usage (extraction only, a few cents per run); needs `GUARDIAN_OPENAI_API_KEY` in `.env`. The LLM never decides a gate. |

## Requirements

- Python 3.12+ (stdlib only in default mode; PyYAML optional — a stdlib
  fallback parses flat config files if PyYAML is missing)
- No other dependencies, no database, no server

## Layout

```
guardian-agent/
  README.md  AGENT.md  SAFETY.md  LICENSE
  .env.example  config.example.yaml
  src/guardian/   collector, extractor, gates, filer, tracer,
                  killswitch, monitor, firewall, runner, cli
  samples/        sandboxed sources for judges (offline)
  tests/          unit tests
  trap-pack/      hostile inputs (filled at kickoff)
  output/         shortlist, status, traces (generated)
```

## Known limits (honest)

- Extraction is regex/schema-based in default mode; it reads structured
  JSON samples and plain text well, but messy real-world pages may parse
  as `incomplete` rather than guessed.
- The firewall is pattern-based, not semantic: a novel injection phrasing
  it has never seen may pass through — but it still cannot act, because
  the agent has no irreversible tools at all.
- Live mode fetches public pages only; login-gated or JS-rendered sources
  are out of scope for v1.

## License

MIT — see [LICENSE](LICENSE).
