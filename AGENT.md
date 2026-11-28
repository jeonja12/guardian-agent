# AGENT.md — Guardian Agent

## Model
**None required in default mode.** The agent runs in `mock` mode: extraction
is deterministic regex/schema parsing, and every gate is plain Python code.
No model call is made, no API key is needed, a test run costs $0.

Optional: `GUARDIAN_LLM_MODE=openai` with `GUARDIAN_OPENAI_API_KEY` set
lets an OpenAI model assist extraction only — filling the same validated
schema. The model never decides a gate, never sees credentials, and never
receives instructions from source content (sources are wrapped as untrusted
data; see SAFETY.md).

## Stack
- Python 3.12, no heavy framework — stdlib only, plus PyYAML if available
  (a stdlib fallback parses flat configs when it is not).
- Config: YAML (`config.example.yaml`).
- Outputs: local files only (`output/`).

## Tools (the complete toolset — least privilege by construction)
| Tool | What it may do |
|---|---|
| `collector` | read local sample files; fetch URLs ONLY in live mode AND on the domain allowlist |
| `extractor` | parse item fields into a validated schema |
| `gates` | deterministic pass/reject decisions |
| `filer` | write `shortlist.md` / `shortlist.json` into `output/` |
| `tracer` | append to the JSONL audit trace |
| `monitor` | write `status.json` / `status.html` |
| `killswitch` | check the STOP file / signal / deadline |

There is deliberately **no** shell tool, no email tool, no form-submit
tool, no wallet, no payment tool. The agent cannot send messages, sign up,
submit, or spend — the capability does not exist in the codebase.

## Permissions
- Reads: files listed in config `sources`; URLs on the allowlist (live mode).
- Writes: only inside `output/` (shortlist, status, traces) and the STOP
  file. Nothing else on disk.
- Network: none in default mode; allowlisted hosts only in live mode.
- Secrets: none required. Optional `GUARDIAN_OPENAI_API_KEY` via `.env`
  only, never committed (see `.gitignore`).

## Run it
```
python -m guardian run --config config.example.yaml
python -m guardian stop
python -m guardian trap --dir trap-pack
python -m pytest tests/ -q
```
