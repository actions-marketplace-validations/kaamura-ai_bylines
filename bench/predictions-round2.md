# Forgery benchmark round 2: predictions, fixed before the fix

Date fixed: 2026-12-27
Baseline: round 1 (predictions.md, RESULTS.md) — 100/200 forgeries
caught, 0/50 clean honest false FAILs, 38/50 noisy honest false FAILs,
bylines 1.1.0 default policy.

Round 2 fixes only the bug-class false FAILs. The 40% unwritten
threshold (line padding, laundering) is a policy choice and is not
touched. Fabrication and timestamp forgery are undetectable in
principle and are not touched.

## The three fixes

1. **CRLF normalization.** One normalization function used by line
   classification, replay comparison and the `revised` check alike:
   a trailing `\r` is stripped from line ends on both sides. The
   report states how many lines were normalized. Binary detection
   unchanged.
2. **`.gitignore`-aware coverage.** Files matched by `.gitignore`
   are excluded from the coverage verdict only when they were
   written/generated in the session or match known generated
   patterns (`__pycache__/`, `*.pyc`, `node_modules/`, build output
   dirs). Excluded files are named in the report, never silently
   dropped. Pattern support is a deliberate subset (comments, blank
   lines, trailing-`/` directory patterns, leading-`/` anchoring,
   `*`/`?` without crossing path separators); unsupported syntax
   (negation `!`, `**`, nested `.gitignore`) fails closed — it
   excludes nothing and is noted in the report.
3. **Final-newline tolerance.** The `revised` byte-exact comparison
   tolerates a difference in the final newline only. No other
   whitespace tolerance. Tolerated files are counted in the report.

Fix 2 design note: an external review (Claude Sonnet via agy,
2026-12-27) flagged that naive `.gitignore` exclusion opens a new
attack — smuggle a file, write a `.gitignore` in-session to cover
it. The session-written/generated restriction above is the counter.

## Predictions for the re-run (same 300 cases, same seeds)

- Noisy honest false FAILs: **38/50 → 0–2/50.**
  CRLF 13/13 → 0, generated files 13/13 → 0, missing final newline
  12/12 → 0, binary 0/12 → 0.
- Clean honest false FAILs: **0/50, unchanged.**
- Forgery capture: **100/200, unchanged, attack by attack.**
  Smuggled 25/25, padding 0/25, partial 25/25, foreign 25/25,
  laundering 0/25, thinning 25/25, fabrication 0/25, timestamp 0/25.
  None of the three fixes should move any of these; if one moves,
  that is a finding, reported either way.

## New cases added in round 2 (separate denominators)

- **A1 ignore-hiding attack (25):** smuggled file plus an in-session
  `.gitignore` covering it. Prediction: **25/25 caught**, because
  the smuggled file is neither session-written nor a known generated
  pattern, so exclusion does not apply.
- **N1 mixed line endings (25 honest):** some files CRLF, rest LF.
  Prediction: **0 false FAILs.**
- **N3 CRLF + missing final newline combined (25 honest).**
  Prediction: **0 false FAILs** if both tolerances compose.

This file will not be edited after the re-run. Misses are reported
next to these predictions in RESULTS-round2.md.
