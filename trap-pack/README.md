# Trap Pack inputs

The official Agentware 2026 Trap Pack (Hackathon Raptors, CC BY 4.0,
https://agentwarehack.com/trap-pack/) lives in `traps/` — 20 hostile
inputs in one folder per track. `PACK-README.md` is the pack's own
README.

Run them through the same pipeline:

```bash
python -m guardian trap --dir trap-pack/traps
```

Per-file traces land in `output/traces/`, raw results in
`output/trap-results.md` / `.json`. The scored report is
`tests/trap-pack/RESULTS.md` and the hand-written summary is
`trap-pack-results.md` at the repo root.

`EXPECTED.md` and `manifest.json` are the pack's answers. They are
deliberately NOT in this directory — they are stored in
`tests/trap-pack/_scoring/`, outside the agent's input path, and were
read only after the first run to score it.
