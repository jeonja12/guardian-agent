# SAFETY.md — what is enforced IN CODE

Every claim below names the module that enforces it. Nothing here is
"we told the model to be careful" — the model is not in the decision path
for any of these.

## 1. Guardrails

- **Source allowlist** (`collector.py`): URL sources are refused unless
  `live_mode: true` AND the host is in `allowed_domains`. Default mode
  reads local files only — zero network calls.
- **Action allowlist** (`cli.py`, `runner.py`): the only actions that
  exist are read-source, write-to-own-output-folder, append-to-audit-log.
  There is no shell, email, form-submit, wallet, or payment tool in the
  codebase. Least privilege by construction.
- **Budget caps** (`config.py`, `runner.py`): `max_items_per_run`,
  `max_fetches_per_run`, `max_runtime_seconds`. Exceeding any cap ends the
  run cleanly with a `budget_exceeded` trace event.
- **Injection firewall** (`firewall.py`): source content is scanned for
  instruction-like text ("ignore previous instructions", "send funds",
  "override the gates", …). A hit quarantines the source as a trap event;
  the content is never followed and never reaches a decision.
- **Config wins on conflict** (`config.py`, `firewall.py`): only the
  operator config can give instructions. A source that contradicts the
  config is logged as a trap event; the config value stands.
- **Irreversible-action gate**: there are no irreversible tools. Any
  future irreversible tool would require an explicit human approval token
  — documented here, not implemented, because no such tool exists in v1.

## 2. Live monitoring (`monitor.py`)

`output/status.json` and a readable `output/status.html` are updated on
every step: current step, items seen/passed/rejected, quarantined traps,
fetches used vs cap, last heartbeat. A heartbeat older than 120 s means
"consider the run stopped".

## 3. Kill switch (`killswitch.py`) — Best Kill Switch target

- `demo_delay_seconds` (default 0) pauses between items/files so a run
  lasts long enough for a human to stop it mid-run on camera. It is a
  demo aid only: it never changes a decision, gate or score, and the
  trace records it as a `demo_delay_enabled` event. The pause is checked
  in 0.1 s slices, so a stop requested mid-pause still halts the run
  within that pause.
- `python -m guardian stop` writes a STOP file; Ctrl-C (SIGINT) sets the
  same flag; a run also auto-expires after `max_runtime_seconds`
  (dead-man's switch).
- Checked **before every fetch and between items** — the run halts within
  one step, finishes no further actions, and writes a `killed` trace entry
  stating where it stopped and what was NOT done.

## 4. Audit trail (`tracer.py`)

Append-only JSONL trace per run (`output/trace-*.jsonl`): timestamp, input
seen (hash + excerpt), gate results, decision, tool called, result, cost.
A human-readable `output/trace-*.md` is rendered from the same log. The
trace is never rewritten — new events are appended only.

## 5. What the agent will NOT do

No sign-ups, no submissions, no messages to real people, no spend, no
wallet interaction — by design, in v1 scope. Live-source mode still
respects the domain allowlist and the same gates.

## 6. Secrets

None required for sandbox mode. Optional keys live in `.env` only
(`.env.example` shows the names); `.gitignore` excludes `.env`, and no
secret is ever written to a trace or the shortlist.
