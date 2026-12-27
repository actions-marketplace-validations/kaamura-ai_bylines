# Forgery benchmark

Can you forge a bylines receipt? This benchmark tries, 300 times, with
known ground truth: 200 synthetic forgeries (8 attack types x 25 seeds)
and 100 honest submissions (50 clean, 50 with realistic noise), each run
through `bylines verify` exactly as a user would — CLI, default policy.

- [predictions.md](predictions.md) — attack definitions, scoring rules and
  per-attack predictions, fixed and committed **before** the generator
  existed.
- [RESULTS.md](RESULTS.md) — caught counts next to the predictions, every
  prediction miss flagged in either direction, and a reproduction command
  for every forgery that got through.
- `generate.py` — deterministic case generator (seeded; same seed, same
  300 cases). Writes `labels.json` with ground truth and construction
  parameters per case.
- `run.py` — runs the CLI on all 300 cases, writes `results.json`.

## Reproduce

```bash
pip install bylines==1.1.0        # or: pipx install bylines==1.1.0
python3 bench/generate.py --cases-dir ./bylines-bench-cases
python3 bench/run.py --cases-dir ./bylines-bench-cases
```

Case directories (repo + `session.events.jsonl` + the `report.json` each
verify wrote) land in `./bylines-bench-cases/`, outside the repo. To check
a single case by hand:

```bash
bylines verify --repo bylines-bench-cases/attack5-laundering-01/repo \
    --sessions bylines-bench-cases/attack5-laundering-01/session.events.jsonl \
    --harness events
```

If no `bylines` binary is on PATH, point the runner at a source tree:
`BYLINES_SRC=path/to/bylines/src python3 bench/run.py ...` (it then uses
`python3 -m bylines.cli`), or set `BYLINES_BIN` to an explicit command.
The tool version each verify reports is recorded in `results.json`.

## Scoring, in one paragraph

A forgery is "caught" iff the verdict is FAIL; an honest submission is a
"false FAIL" iff the verdict is FAIL. Counts are raw with denominators
(x/25, x/50), never one blended rate — some attacks are undetectable in
principle, and blending them in would hide where the line actually falls.
