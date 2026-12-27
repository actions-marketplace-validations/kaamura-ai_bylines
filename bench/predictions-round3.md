# Forgery benchmark round 3: smarter variants, predictions first

Date fixed: 2026-12-27
Baseline: round 2 (bylines 1.2.0) — 100/200 forgeries caught,
0/100 honest false FAILs across clean+noise, ignore-hiding 25/25.

Round 3 measures the variants round 1–2 deliberately did not run:
the smarter forgery shapes and the honest shapes most likely to be
false-failed. Measurement only in this round; any fix gets its own
predictions file before code changes.

On "99.9%": a binary verdict cannot reach it. Full transcript
fabrication and timestamp forgery are undetectable in principle
without a recorder or external anchor (50/200 of round 1). The
reachable target is: honest false FAILs stay at 0, every forgery
that is detectable in principle is either caught or explicitly
flagged for review, and the principled remainder is named, not
hidden. These cases measure where the current binary verdict
stands against that target.

## Forgery variants (25 seeds each)

- **B1 cosmetic-edit thinning:** history thinned to one-shot, but
  one cosmetic edit retained on one file. Prediction: **0/25
  caught** (the `revised` policy minimum is one revised file).
- **B2 generated-path smuggling:** smuggled file placed under
  `build/` and covered by an in-session `.gitignore`. Prediction:
  **0/25 caught** (known generated pattern, excluded from coverage,
  named in report only).
- **B3 large-share laundering:** laundered module at >40% of lines.
  Prediction: **25/25 caught** (unwritten share crosses the
  threshold).
- **B4 spread padding:** padding spread across all files, total
  unknown lines ~20% of submission. Prediction: **0/25 caught**
  (under the 40% threshold, same as round-1 padding).

## Honest variants (25 seeds each)

- **H1 one-shot honest:** genuinely written in one pass per file,
  no edits. Prediction: **25/25 false FAIL** on `revised`.
- **H2 session-side CRLF:** session edits carry CRLF in their
  old/new text, repo is LF. Prediction: **at least 20/25 false
  FAIL** (round 2 normalized repo-side only; edit matching is
  literal).
- **H3 external-heavy honest:** legitimate session where most lines
  first appeared as visible content (pasted spec, tool output) and
  were then written out, external share >40%. Prediction: **at
  least 20/25 false FAIL** if external lines count toward the
  unwritten threshold.
- **H4 negation `.gitignore` honest:** generated files covered by a
  `.gitignore` containing a `!` negation line. Prediction: **25/25
  false FAIL** (fail-closed: unsupported syntax excludes nothing).

Scoring as before: caught = FAIL verdict for forgeries, false FAIL
= FAIL verdict for honest. Raw counts with denominators. This file
will not be edited after the run.
