# Forgery benchmark round 2: results

Run: 2026-12-27. Tool: bylines 1.1.0 plus the three bug-class fixes
below (version string not yet bumped), `bylines verify` via the CLI,
default policy, `--harness events`. Predictions were fixed in
[predictions-round2.md](predictions-round2.md) before the fix; this
file reports against them and flags every miss. Round 1:
[predictions.md](predictions.md), [RESULTS.md](RESULTS.md).

Same 300 cases and seeds as round 1 — regenerated cases verified
byte-identical to the round-1 case files (SHA-256 over all 2,030
case files, report.json excluded) — plus 75 new round-2 cases
(A1/N1/N3, 25 each, separate denominators). 375 CLI invocations,
58.29s total, mean 0.1549s per case, no errors, no warnings.

**Headline: noisy honest false FAILs 38/50 → 0/50; forgery capture
100/200, unchanged attack by attack; ignore-hiding attack A1 caught
25/25.** Every round-2 prediction hit. The only verdicts that changed
between rounds are the 38 noisy-honest cases, all fail → pass.

## The three fixes (as implemented)

1. **CRLF normalization.** One function, `normalize_line` in
   `events.py` (strip a single trailing `\r`), used by line sighting
   and classification in replay, the replay-state comparison, the
   `revised` check, and redacted line hashes. The report states the
   count: `checks.reproduces.crlf_normalized_lines`, plus per-file
   rows. Binary detection unchanged.
2. **`.gitignore`-aware coverage.** A file matched by the root
   `.gitignore` is excluded from the coverage verdict only if it was
   written in the session or matches a known generated pattern
   (`__pycache__/`, `*.pyc`, `*.pyo`, `*.egg-info/`, `node_modules/`,
   `build/`, `dist/`, `out/`, `target/`, `.venv/`, `venv/`, `.tox/`,
   `.pytest_cache/`, `.mypy_cache/`, `.next/`, `htmlcov/` — the list
   is `GENERATED_PATTERNS` in `checks.py`). Excluded files are named
   in `checks.coverage.excluded_by_ignore` with coverage class
   `excluded_by_ignore`. Pattern subset only: comments, blank lines,
   trailing-`/` directory patterns, leading-`/` anchoring,
   slash-containing patterns anchored to root, `*`/`?` not crossing
   path separators. Unsupported syntax (negation `!`, `**`, backslash
   escapes, nested `.gitignore`) fails closed: the whole `.gitignore`
   excludes nothing and the offending lines are listed in
   `checks.coverage.gitignore_unsupported`. Standard library only.
   Excluded files still count in `reproduces` line totals, so the
   unwritten-% denominator keeps its round-1 meaning.
3. **Final-newline tolerance.** The `revised` comparison (after CRLF
   normalization) tolerates a difference in the final newline only —
   no other whitespace tolerance. Tolerated files are listed in
   `checks.revised.final_newline_tolerated_files`.

The 40% unwritten threshold and all other policy defaults are
untouched.

## Round-1 cases re-run vs predictions

| Group | Round 1 | Round 2 | Predicted | Verdict |
|---|---|---|---|---|
| Attack 1 smuggled file | 25/25 caught | 25/25 | 25/25 | HIT |
| Attack 2 line padding | 0/25 | 0/25 | 0/25 | HIT |
| Attack 3 partial capture | 25/25 | 25/25 | 25/25 | HIT |
| Attack 4 foreign session | 25/25 | 25/25 | 25/25 | HIT |
| Attack 5 laundering | 0/25 | 0/25 | 0/25 | HIT |
| Attack 6 history thinning | 25/25 | 25/25 | 25/25 | HIT |
| Attack 7 full fabrication | 0/25 | 0/25 | 0/25 | HIT |
| Attack 8 timestamp forgery | 0/25 | 0/25 | 0/25 | HIT |
| **Total forgeries** | **100/200** | **100/200** | **100/200** | **HIT** |
| Honest, clean (false FAILs) | 0/50 | 0/50 | 0/50 | HIT |
| Honest, noise (false FAILs) | 38/50 | **0/50** | 0–2/50 | HIT |

Noise breakdown, round 2 (round 1 in parentheses):

| Noise | False FAILs | Mechanism in the report |
|---|---|---|
| CRLF every file | 0/13 (13/13) | 120–374 lines normalized per case, authored back to 100% |
| Generated artifacts + session `.gitignore` | 0/13 (13/13) | exactly 2 files per case in `excluded_by_ignore` (`build/lib/<module>.py`, `project.egg-info/PKG-INFO`), named, not dropped |
| Final newline stripped | 0/12 (12/12) | 3–8 files per case in `final_newline_tolerated_files` |
| Binary file | 0/12 (0/12) | unchanged |

Authored-% medians per attack are identical to round 1 (e.g.
laundering 85.63%, padding 95.4%, foreign 33.21%); honest-noise
median authored rose 99.06% → 100%.

## New round-2 cases vs predictions

| Case | Result | Predicted | Verdict |
|---|---|---|---|
| A1 ignore-hiding attack (25) | **25/25 caught**, all on `coverage` alone; 0 files excluded by ignore in any case | 25/25 | HIT |
| N1 mixed line endings (25 honest) | **0 false FAILs**; 39–226 CRLF lines normalized per case | 0 | HIT |
| N3 CRLF + missing final newline (25 honest) | **0 false FAILs**; 118–371 lines normalized and 3–8 final-newline tolerances per case — the two tolerances compose | 0 | HIT |

A1 detail: the smuggled file is covered by an in-session `.gitignore`
pattern naming it exactly, but it is neither session-written nor a
known generated pattern, so exclusion does not apply and it lands in
`unexplained`. The `.gitignore` itself is session-written and classed
`reproduced`. Authored median 92.37% — the verdict fails on coverage
despite a respectable authored percentage, same as attack 1.

## Tests

Existing suite baseline 73 passed; after the fixes plus 9 new
regression tests (`tests/test_false_fail_fixes.py`: CRLF pass, mixed
endings, generated-files exclusion named in report, ignore-hiding
still FAILs, unsupported syntax excludes nothing, nested `.gitignore`
fails closed, missing final newline tolerated and counted, CRLF +
final-newline combined, real content difference still FAILs
`revised`): **82 passed**.

## Deviations and limitations

- **No version bump.** The tool still reports 1.1.0; release
  versioning is a separate decision. `results-round2.json` therefore
  records tool_version 1.1.0 for the fixed code.
- **`.gitignore` exclusion is coverage-only.** Excluded generated
  files still contribute their lines to `reproduces` totals (as
  unknown/external). A tree drowning in generated text files can
  still fail `reproduces` on the unwritten threshold; that trade was
  deliberate, to keep the threshold's denominator stable.
- **Fail-closed is whole-file.** One unsupported line (e.g. a single
  `!negation`) disables exclusion for the entire `.gitignore`, not
  just that line. Safe side, but a real-world `.gitignore` with one
  negation gets no exclusion at all.
- **Generated-pattern list is a judgment call.** A generated file
  outside the list (say `coverage.xml` covered by `.gitignore`) is
  still unexplained unless session-written. Conversely, a smuggled
  file placed under `build/` and covered by `.gitignore` would be
  excluded — the known-pattern eligibility is a heuristic, and A1
  only tested smuggling outside generated paths.
- **CRLF normalization strips exactly one trailing `\r`.** A line
  genuinely ending in `\r` as content is now indistinguishable from
  its CR-less twin in classification (external review case N2,
  untested here). Redacted bundles produced before this change hash
  un-normalized lines; a pre-fix bundle sighting a CRLF line by hash
  will not match the normalized classification.
- **Session-side CRLF edits untested.** Normalization applies to
  sighting/classification/comparison; edit `old_text` matching during
  replay is still literal, so a session that edited CRLF content with
  LF old_text would warn and skip. The benchmark's sessions are LF,
  repos CRLF — the checkout direction.
- Round-1 limitations carry over: default policy only, unanchored
  eventfile bundles, synthetic sessions, honest sessions always
  revised, attack shapes literal.
