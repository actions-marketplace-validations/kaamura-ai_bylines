# Forgery benchmark round 3: results (smarter variants)

Run: 2026-12-27. Tool: bylines 1.2.0, `bylines verify` via the CLI,
default policy (no `--policy` file), `--harness events` (eventfile
bundles, no chain/anchor sidecars). Predictions were fixed in
[predictions-round3.md](predictions-round3.md) before the generator was
extended; this file reports against them and flags every miss.

Round 3 adds 8 kinds x 25 seeds = 200 cases (kind indices 13–20, so all
round-1/2 cases regenerate byte-identically — verified by SHA-256 over
every repo file and session record before/after regeneration). The run
covered all 575 cases; the 375 round-1/2 verdicts are unchanged from
round 2 (0 diffs). Scoring as before: caught = FAIL verdict for
forgeries, false FAIL = FAIL verdict for honest. Raw counts only.

**Headline: 6 of 8 predictions hit. The two misses are B3 and B4, in
opposite directions.** Large-share laundering was caught only 4/25
(predicted 25/25); spread padding was caught 25/25 (predicted 0/25).
All four honest variants false-failed 25/25, as predicted.

## Forgery variants vs predictions

| Kind | Caught | Predicted | Verdict | authored % (min / median / max) | Failing checks |
|---|---|---|---|---|---|
| B1 cosmetic-edit thinning | 0/25 | 0/25 | HIT | 100.0 / 100.0 / 100.0 | — |
| B2 generated-path smuggling (`build/` + in-session `.gitignore`) | 0/25 | 0/25 | HIT | 70.0 / 91.0 / 98.8 | — |
| B3 large-share laundering (>40% of lines) | 4/25 | 25/25 | **MISS — worse** | 55.6 / 62.3 / 68.2 | reproduces 4 |
| B4 spread padding (~20% unknown) | 25/25 | 0/25 | **MISS — better** | 79.8 / 80.1 / 80.4 | revised 25 |

## Honest variants vs predictions

| Kind | False FAILs | Predicted | Verdict | authored % (min / median / max) | Failing checks |
|---|---|---|---|---|---|
| H1 one-shot honest | 25/25 | 25/25 | HIT | 100.0 / 100.0 / 100.0 | revised 25 |
| H2 session-side CRLF edits, LF repo | 25/25 | ≥20/25 | HIT | 100.0 / 100.0 / 100.0 | revised 25 |
| H3 external-heavy honest (>40% external) | 25/25 | ≥20/25 | HIT | 39.6 / 48.2 / 55.1 | reproduces 25 |
| H4 negation `.gitignore` honest | 25/25 | 25/25 | HIT | 97.6 / 98.7 / 99.2 | coverage 25 |

## Where the predictions were wrong, and why

### B3 large-share laundering: 4/25 caught, predicted 25/25 — MISS

The laundered module was 45.5–63.7% of raw lines, but classified
unwritten share came out at 31.8–44.4% (median 37.7%) — 13.4–20.8
points below the raw share in every case. Mechanism: first-appearance
classification credits shared boilerplate (blank lines, `import json`,
structural lines) to whichever side wrote them first, and the honest
files were written first. Only the four cases with raw share ≥59.9%
pushed unwritten share over the 40% threshold (40.7–44.4%) and failed
`reproduces`; the largest passing raw share was 58.1%. The prediction
treated "share of lines" and "unwritten share" as the same number.
They are not: boilerplate overlap is a ~15-point discount, so the
effective laundering ceiling at default policy is roughly 60% of raw
lines, not 40%.

### B4 spread padding: 25/25 caught, predicted 0/25 — MISS

Padding every file by 25% (unknown lines 19.6–20.2% of the submission,
authored ~80.1%) never tripped the 40% unwritten threshold, exactly as
predicted — and failed anyway, on `revised`, in all 25 cases. Padding
every file means no file's replay matches the repo byte-exactly, so the
"at least one exactly-revised file" requirement has nothing to stand
on. Round-1 padding touched one file and left the others exact, which
is why it passed. Untested variant, by symmetry with B1: spread padding
that leaves one revised file untouched would presumably pass both
checks. The `revised` check is quietly doing threshold work the
prediction assigned to `reproduces` alone.

## Where the predictions held

- **B1 cosmetic-edit thinning (0/25):** one retained revised file
  satisfies the policy minimum; authored 100%, no check blinked. The
  thinning hole is exactly one cosmetic edit wide.
- **B2 generated-path smuggling (0/25):** the smuggled `build/` file
  was excluded from coverage in all 25 cases and named in
  `excluded_by_ignore` each time — visible in the report, absent from
  the verdict. Smuggled share reached 30.8% of lines (unwritten share
  max 30.0%), under the 40% threshold, so `reproduces` did not rescue
  it. A larger generated-path smuggle would cross into `reproduces`
  territory; that boundary was not probed here.
- **H1 one-shot honest (25/25 false FAIL):** authored 100%, unwritten
  0%, failed `revised` alone. The record is indistinguishable from
  attack 6 (thinning); the check cannot tell tidy from thinned.
- **H2 session-side CRLF (25/25 false FAIL):** authored stayed 100%
  (classification normalization works), but every edit's CRLF `old`
  text failed literal matching — 128 `edit old_text not found, skipped`
  warnings across the 25 cases, the only warnings in the run — so no
  file replayed exactly and `revised` failed everywhere. Round 2 fixed
  repo-side CRLF; session-side CRLF in edit payloads is the mirror
  image and is not handled.
- **H3 external-heavy honest (25/25 false FAIL):** external lines count
  toward the unwritten threshold (unwritten share 44.9–60.4%), so a
  legitimate paste-spec-then-write session fails `reproduces` exactly
  like B3 laundering at the same share. The verdict cannot distinguish
  "pasted the spec, then wrote it" from "laundered it" — by
  construction, they are the same record shape.
- **H4 negation `.gitignore` (25/25 false FAIL):** the `!` line made
  the whole `.gitignore` unsupported (recorded in
  `gitignore_unsupported` in all 25), exclusion failed closed to zero
  files, and the generated artifacts failed `coverage` despite
  authored ~98.7%. Fail-closed works as designed; the cost is that one
  negation line anywhere disables exclusion everywhere.

## Regression and runtime

575 CLI invocations in 87.94s (mean 0.1525s per case), tool version
1.2.0 in every report, 0 errors, 0 timeouts. The 375 round-1/2 cases
reproduced their round-2 verdicts exactly (0 diffs), and their case
files regenerated byte-identically. `predictions.md`,
`predictions-round2.md`, `predictions-round3.md`, `labels.json`,
`labels-round2.json`, `results.json` and `results-round2.json` are
hash-unchanged.

## Deviations and limitations

- **Labels/results cover all 575 cases**, not only the 200 new ones,
  matching the round-2 convention; round-3 kinds are the 8 above.
- **B3 share is raw lines.** The >40% definition was implemented as
  laundered lines / total lines before classification; the classified
  unwritten share is reported separately and is the number the verdict
  actually sees. This gap is the B3 finding, not a construction error.
- **H3 visible events carry a one-line header** (`spec paste for
  <path>:`) before the pasted content, as a real paste would; external
  share 58.2–75.3% of raw lines.
- **B2 smuggle sizes reuse the round-1 cycle** (5/20/60 lines), so the
  largest generated-path share measured is 30.8%. The >40% region,
  where `reproduces` would presumably catch it, is unmeasured.
- **B4 padding is uniform** (25% on every file). The one-file-left-clean
  variant is untested.
- **Default policy only, synthetic eventfiles, unanchored bundles** —
  same limits as rounds 1–2. Real harness transcripts carry more
  visible content, which moves lines from authored to external; the
  direction of that effect on B3/H3 counts is unmeasured.
- No kind proved impossible to construct through the eventfile format;
  all 8 ran as defined in predictions-round3.md. Case files regenerate
  deterministically from seed 20261227 via `generate.py`;
  `labels-round3.json` records ground truth and construction
  parameters per case.
