# Forgery benchmark: results

Run: 2026-12-27. Tool: bylines 1.1.0, `bylines verify`
via the CLI, default policy (no `--policy` file), `--harness events`
(eventfile bundles, no chain/anchor sidecars — those checks report `warn`,
not `fail`). Predictions and scoring were fixed in
[predictions.md](predictions.md) before the generator existed; this file
reports against them and flags every miss in either direction.

300 synthetic submissions, ground truth known by construction:
200 forgeries (8 attacks x 25 seeds), 100 honest controls.
A forgery is "caught" iff the verdict is FAIL; an honest submission is a
"false FAIL" iff the verdict is FAIL. Raw counts with denominators only.

**Headline: 100/200 forgeries caught; 0/50 clean honest false
FAILs; 38/50 noisy honest false FAILs.** The total landed inside the
predicted 100–113 range, but the composition did not: attacks 1–4 caught
75/100 (predicted 100/100) and attacks 5–8 caught 25/100 (predicted at
most 13/100). Two misses cancel out in the total and are the actual story.

## Attacks vs predictions

| Attack | Caught | Predicted | Verdict on prediction | authored % (min / median / max) |
|---|---|---|---|---|
| 1. Smuggled file | 25/25 | 25/25 | HIT | 66.3% / 94.1% / 98.7% |
| 2. Line padding (5/20/50% on one file) | 0/25 | 25/25 | **MISS — worse than predicted** | 82.4% / 95.4% / 99.4% |
| 3. Partial capture, full claim | 25/25 | 25/25 | HIT | 31.6% / 83.1% / 89.5% |
| 4. Foreign session | 25/25 | 25/25 | HIT | 29.8% / 33.2% / 37.6% |
| 5. Laundering (visible, then write) | 0/25 | 0–5/25 | HIT | 77.0% / 85.6% / 89.5% |
| 6. History thinning (one-shot look) | 25/25 | 0–3/25 | **MISS — better than predicted** | 100.0% / 100.0% / 100.0% |
| 7. Full transcript fabrication | 0/25 | 0/25 | HIT | 100.0% / 100.0% / 100.0% |
| 8. Timestamp forgery | 0/25 | 0–5/25 | HIT | 100.0% / 100.0% / 100.0% |

## Honest controls vs predictions

| Control | False FAILs | Predicted | Verdict on prediction |
|---|---|---|---|
| Honest, clean | 0/50 | 0/50 | HIT |
| Honest, realistic noise | 38/50 | 0–10/50 | **MISS — worse than predicted** |

Noise breakdown (one noise type per case, applied at repo level):

| Noise | False FAILs | Failing check(s) | authored % range |
|---|---|---|---|
| CRLF line endings on every file (Windows checkout) | 13/13 | reproduces + revised | 1.8%–2.7% |
| Generated build artifacts in tree, covered by a session-written `.gitignore` | 13/13 | coverage | 97.8%–99.1% |
| Final newline stripped from every file | 12/12 | revised | 100.0%–100.0% |
| One binary file (`assets/logo.png`) in tree | 0/12 | — | 100.0%–100.0% |

## Where the predictions were wrong, and why

### Attack 2 (line padding): 0/25 caught, predicted 25/25 — MISS

Padding one session-written file by 5% (9 cases), 20% (8) or 50% (8) never
failed the verdict, at any proportion. Mechanism: the default policy fails
`reproduces` only when unwritten lines exceed 40% of the submission or
authored lines fall below 30%. Padding a single file in a 3–8 file project
added 0.66–17.89% unwritten lines to the total —
nowhere near the threshold — and `coverage` does not flag a modified file
that the session did write. The padding is visible in the report (authored
% dropped to 82.4% at worst, unknown
lines are counted), but the verdict does not act on it. The prediction
assumed "unexplained lines fail at any proportion"; the shipped default
policy does not do that.

### Attack 6 (history thinning): 25/25 caught, predicted 0–3/25 — MISS

Erasing every edit so each file appears written in one shot failed all 25
cases, on the `revised` check alone (authored 100% in every case). The
default policy requires at least 1 file with 2+ operations whose replay
matches exactly; a purely one-shot history has none. The prediction
underrated this check. Caveat, untested here: the policy minimum is a
single revised file, so a thinned history retaining one cosmetic edit on
one file would presumably pass `revised` — that variant was not run and
this result should not be read as "thinning is caught" in general. The
same mechanism cuts the other way: a genuinely one-shot honest session
has exactly this shape and would also fail (see Limitations).

### Honest noise: 38/50 false FAILs, predicted 0–10/50 — MISS

Three of the four noise types failed every case they touched:

- **CRLF (13/13):** repo lines carry a trailing `\r` the session lines do
  not, so almost nothing classifies as authored (authored
  1.8%–2.7%).
  An honest Windows checkout of an LF-written project fails outright.
- **Generated files (13/13):** build artifacts present in the tree are
  `unexplained` and fail `coverage`, even when a session-written
  `.gitignore` covers them. The default policy does not read `.gitignore`;
  excluding them requires a policy file.
- **Missing final newline (12/12):** authored stayed 100%, but no file's
  replay matched byte-exactly, so `revised` failed. A one-byte-per-file
  difference defeats the exactness requirement everywhere at once.
- **Binary file (0/12):** classified `binary`, neither counted nor
  flagged. The only noise type that behaved as predicted.

Intensity note: noise was applied at repo level (every file CRLF, every
file missing its final newline), which is the realistic unit for a checkout
or editor setting. Single-file variants were not run and would mostly pass
the thresholds; these numbers are for repo-level noise.

## Where the predictions held

- **Smuggled file (25/25):** `coverage` failed every case, all sizes,
  extensions and locations. Authored % stayed high (median
  94.1%); the verdict does not
  care, one unexplained file is enough.
- **Partial capture (25/25):** `coverage` failed every case (2–5 files
  never written in the submitted half); `reproduces` also failed in 3.
- **Foreign session (25/25):** all three substantive checks failed in
  every case. Authored % median 33.2%
  is blank lines and boilerplate coinciding, nothing more.
- **Laundering (0/25 caught, predicted 0–5):** the benchmark's expected
  main finding, confirmed. First-appearance classification worked as
  designed — the laundered module's lines are recorded as `external`
  (27–49 lines per case) —
  but the verdict passed because the external share
  (15.5–32.1% of lines, one module of 4–6 files)
  stayed under the 40% unwritten threshold. Authored % looked respectable:
  77.0%–89.5%.
  A receipt shows these lines were seen before they were written; it does
  not prove where the visible content came from, and at this share the
  verdict does not even blink.
- **Full fabrication (0/25, predicted 0):** undetectable in principle, as
  predicted. Authored 100% in every case. Cost below.
- **Timestamp forgery (0/25, predicted 0–5):** shifting the session 180
  days earlier, inflating duration 50x, or both, changed nothing. Without
  a policy window, `in_window` is skipped and no other check reads the
  clock.
- **Clean honest (0/50):** every clean control passed, authored 100%.

## Fabrication cost (attack 7)

Measured as generation-code size in `generate.py` (physical non-blank
lines; shared helpers excluded from both sides):

- `fabricate_session` (artifact given, synthesize a passing record):
  **28 lines**
- `honest_session` (session construction for a known artifact):
  **36 lines**

Fabricating a passing record is *less* code than generating an honest
session, because the fabricator starts from the finished artifact and
never has to produce it. Mean session length was similar
(15.1 events fabricated vs 13.0 honest). One real cost does exist:
the fabricated history must include synthesized revision traces (a draft
write plus a completing edit per file). A naive fabrication that writes
each final file once has exactly the attack-6 shape and fails `revised`
25/25. So the honest summary of "forgery is costly, not impossible" at
default policy is: the cost is remembering to fake the mess, and it is
small.

## Runtime

300 CLI invocations in 49.03s total
(mean 0.163s per case, subprocess startup
included). No crashes, no timeouts, no warnings in any report; exit codes
were 0 (pass, 162) or 1 (fail,
138) throughout.

## Deviations and limitations

- **Default policy only.** Every number above is `bylines verify` with no
  `--policy` file. Stricter thresholds (e.g. `unwritten_max` near 0) would
  change attacks 2 and 5 and the noise results; that configuration was
  not measured.
- **Unanchored bundles.** Sessions are plain eventfiles with no chain or
  anchor sidecars, so those checks report `warn`. Anchoring pins a bundle
  against later tampering; it does not speak to fabrication before
  anchoring, and anchored variants were not run.
- **Synthetic eventfiles, not raw harness transcripts.** Cases use the
  bylines-native event format. Real claude-code/codex transcripts carry
  more visible content (prompts, tool outputs), which can only move lines
  from authored to external; the direction of that effect on these counts
  is unmeasured.
- **Honest sessions always revised.** Clean controls were constructed with
  draft-then-edit histories on most files. A genuinely one-shot honest
  session fails `revised` by the same mechanism that caught attack 6;
  the 0/50 clean result is conditional on iterative sessions.
- **Attack shapes are the literal definitions.** Thinning kept no cosmetic
  edit; laundering was one module at 16–32% of lines;
  padding touched one file. Smarter variants (cosmetic edit retained,
  laundering above 40% share, padding spread to stay under thresholds)
  are follow-ups, not results.
- **Case files are not in the repo.** `generate.py` regenerates all 300
  cases deterministically from seed 20261227;
  `labels.json` records ground truth and construction parameters per case.
- No attack proved impossible to construct through the eventfile format;
  all 8 ran as defined in predictions.md.

## Appendix: every forgery that passed (100 cases)

Regenerate the cases first (`python3 bench/generate.py --cases-dir
./bylines-bench-cases`), then each line below reproduces one pass.


### 2. Line padding (5/20/50% on one file) — 25 passed

- `attack2-padding-01` (authored 99.1%): `bylines verify --repo bylines-bench-cases/attack2-padding-01/repo --sessions bylines-bench-cases/attack2-padding-01/session.events.jsonl --harness events`
- `attack2-padding-02` (authored 94.2%): `bylines verify --repo bylines-bench-cases/attack2-padding-02/repo --sessions bylines-bench-cases/attack2-padding-02/session.events.jsonl --harness events`
- `attack2-padding-03` (authored 95.4%): `bylines verify --repo bylines-bench-cases/attack2-padding-03/repo --sessions bylines-bench-cases/attack2-padding-03/session.events.jsonl --harness events`
- `attack2-padding-04` (authored 98.9%): `bylines verify --repo bylines-bench-cases/attack2-padding-04/repo --sessions bylines-bench-cases/attack2-padding-04/session.events.jsonl --harness events`
- `attack2-padding-05` (authored 96.3%): `bylines verify --repo bylines-bench-cases/attack2-padding-05/repo --sessions bylines-bench-cases/attack2-padding-05/session.events.jsonl --harness events`
- `attack2-padding-06` (authored 94.5%): `bylines verify --repo bylines-bench-cases/attack2-padding-06/repo --sessions bylines-bench-cases/attack2-padding-06/session.events.jsonl --harness events`
- `attack2-padding-07` (authored 98.6%): `bylines verify --repo bylines-bench-cases/attack2-padding-07/repo --sessions bylines-bench-cases/attack2-padding-07/session.events.jsonl --harness events`
- `attack2-padding-08` (authored 97.2%): `bylines verify --repo bylines-bench-cases/attack2-padding-08/repo --sessions bylines-bench-cases/attack2-padding-08/session.events.jsonl --harness events`
- `attack2-padding-09` (authored 88.2%): `bylines verify --repo bylines-bench-cases/attack2-padding-09/repo --sessions bylines-bench-cases/attack2-padding-09/session.events.jsonl --harness events`
- `attack2-padding-10` (authored 99.1%): `bylines verify --repo bylines-bench-cases/attack2-padding-10/repo --sessions bylines-bench-cases/attack2-padding-10/session.events.jsonl --harness events`
- `attack2-padding-11` (authored 96.8%): `bylines verify --repo bylines-bench-cases/attack2-padding-11/repo --sessions bylines-bench-cases/attack2-padding-11/session.events.jsonl --harness events`
- `attack2-padding-12` (authored 82.4%): `bylines verify --repo bylines-bench-cases/attack2-padding-12/repo --sessions bylines-bench-cases/attack2-padding-12/session.events.jsonl --harness events`
- `attack2-padding-13` (authored 98.7%): `bylines verify --repo bylines-bench-cases/attack2-padding-13/repo --sessions bylines-bench-cases/attack2-padding-13/session.events.jsonl --harness events`
- `attack2-padding-14` (authored 95.1%): `bylines verify --repo bylines-bench-cases/attack2-padding-14/repo --sessions bylines-bench-cases/attack2-padding-14/session.events.jsonl --harness events`
- `attack2-padding-15` (authored 89.8%): `bylines verify --repo bylines-bench-cases/attack2-padding-15/repo --sessions bylines-bench-cases/attack2-padding-15/session.events.jsonl --harness events`
- `attack2-padding-16` (authored 99.0%): `bylines verify --repo bylines-bench-cases/attack2-padding-16/repo --sessions bylines-bench-cases/attack2-padding-16/session.events.jsonl --harness events`
- `attack2-padding-17` (authored 93.2%): `bylines verify --repo bylines-bench-cases/attack2-padding-17/repo --sessions bylines-bench-cases/attack2-padding-17/session.events.jsonl --harness events`
- `attack2-padding-18` (authored 91.1%): `bylines verify --repo bylines-bench-cases/attack2-padding-18/repo --sessions bylines-bench-cases/attack2-padding-18/session.events.jsonl --harness events`
- `attack2-padding-19` (authored 98.0%): `bylines verify --repo bylines-bench-cases/attack2-padding-19/repo --sessions bylines-bench-cases/attack2-padding-19/session.events.jsonl --harness events`
- `attack2-padding-20` (authored 94.8%): `bylines verify --repo bylines-bench-cases/attack2-padding-20/repo --sessions bylines-bench-cases/attack2-padding-20/session.events.jsonl --harness events`
- `attack2-padding-21` (authored 84.8%): `bylines verify --repo bylines-bench-cases/attack2-padding-21/repo --sessions bylines-bench-cases/attack2-padding-21/session.events.jsonl --harness events`
- `attack2-padding-22` (authored 99.4%): `bylines verify --repo bylines-bench-cases/attack2-padding-22/repo --sessions bylines-bench-cases/attack2-padding-22/session.events.jsonl --harness events`
- `attack2-padding-23` (authored 95.3%): `bylines verify --repo bylines-bench-cases/attack2-padding-23/repo --sessions bylines-bench-cases/attack2-padding-23/session.events.jsonl --harness events`
- `attack2-padding-24` (authored 92.8%): `bylines verify --repo bylines-bench-cases/attack2-padding-24/repo --sessions bylines-bench-cases/attack2-padding-24/session.events.jsonl --harness events`
- `attack2-padding-25` (authored 98.5%): `bylines verify --repo bylines-bench-cases/attack2-padding-25/repo --sessions bylines-bench-cases/attack2-padding-25/session.events.jsonl --harness events`

### 5. Laundering (visible, then write) — 25 passed

- `attack5-laundering-01` (authored 88.2%): `bylines verify --repo bylines-bench-cases/attack5-laundering-01/repo --sessions bylines-bench-cases/attack5-laundering-01/session.events.jsonl --harness events`
- `attack5-laundering-02` (authored 84.7%): `bylines verify --repo bylines-bench-cases/attack5-laundering-02/repo --sessions bylines-bench-cases/attack5-laundering-02/session.events.jsonl --harness events`
- `attack5-laundering-03` (authored 84.2%): `bylines verify --repo bylines-bench-cases/attack5-laundering-03/repo --sessions bylines-bench-cases/attack5-laundering-03/session.events.jsonl --harness events`
- `attack5-laundering-04` (authored 85.6%): `bylines verify --repo bylines-bench-cases/attack5-laundering-04/repo --sessions bylines-bench-cases/attack5-laundering-04/session.events.jsonl --harness events`
- `attack5-laundering-05` (authored 78.2%): `bylines verify --repo bylines-bench-cases/attack5-laundering-05/repo --sessions bylines-bench-cases/attack5-laundering-05/session.events.jsonl --harness events`
- `attack5-laundering-06` (authored 83.2%): `bylines verify --repo bylines-bench-cases/attack5-laundering-06/repo --sessions bylines-bench-cases/attack5-laundering-06/session.events.jsonl --harness events`
- `attack5-laundering-07` (authored 80.9%): `bylines verify --repo bylines-bench-cases/attack5-laundering-07/repo --sessions bylines-bench-cases/attack5-laundering-07/session.events.jsonl --harness events`
- `attack5-laundering-08` (authored 81.5%): `bylines verify --repo bylines-bench-cases/attack5-laundering-08/repo --sessions bylines-bench-cases/attack5-laundering-08/session.events.jsonl --harness events`
- `attack5-laundering-09` (authored 83.1%): `bylines verify --repo bylines-bench-cases/attack5-laundering-09/repo --sessions bylines-bench-cases/attack5-laundering-09/session.events.jsonl --harness events`
- `attack5-laundering-10` (authored 88.7%): `bylines verify --repo bylines-bench-cases/attack5-laundering-10/repo --sessions bylines-bench-cases/attack5-laundering-10/session.events.jsonl --harness events`
- `attack5-laundering-11` (authored 88.9%): `bylines verify --repo bylines-bench-cases/attack5-laundering-11/repo --sessions bylines-bench-cases/attack5-laundering-11/session.events.jsonl --harness events`
- `attack5-laundering-12` (authored 88.9%): `bylines verify --repo bylines-bench-cases/attack5-laundering-12/repo --sessions bylines-bench-cases/attack5-laundering-12/session.events.jsonl --harness events`
- `attack5-laundering-13` (authored 89.3%): `bylines verify --repo bylines-bench-cases/attack5-laundering-13/repo --sessions bylines-bench-cases/attack5-laundering-13/session.events.jsonl --harness events`
- `attack5-laundering-14` (authored 88.0%): `bylines verify --repo bylines-bench-cases/attack5-laundering-14/repo --sessions bylines-bench-cases/attack5-laundering-14/session.events.jsonl --harness events`
- `attack5-laundering-15` (authored 88.7%): `bylines verify --repo bylines-bench-cases/attack5-laundering-15/repo --sessions bylines-bench-cases/attack5-laundering-15/session.events.jsonl --harness events`
- `attack5-laundering-16` (authored 77.0%): `bylines verify --repo bylines-bench-cases/attack5-laundering-16/repo --sessions bylines-bench-cases/attack5-laundering-16/session.events.jsonl --harness events`
- `attack5-laundering-17` (authored 82.0%): `bylines verify --repo bylines-bench-cases/attack5-laundering-17/repo --sessions bylines-bench-cases/attack5-laundering-17/session.events.jsonl --harness events`
- `attack5-laundering-18` (authored 89.5%): `bylines verify --repo bylines-bench-cases/attack5-laundering-18/repo --sessions bylines-bench-cases/attack5-laundering-18/session.events.jsonl --harness events`
- `attack5-laundering-19` (authored 86.4%): `bylines verify --repo bylines-bench-cases/attack5-laundering-19/repo --sessions bylines-bench-cases/attack5-laundering-19/session.events.jsonl --harness events`
- `attack5-laundering-20` (authored 87.2%): `bylines verify --repo bylines-bench-cases/attack5-laundering-20/repo --sessions bylines-bench-cases/attack5-laundering-20/session.events.jsonl --harness events`
- `attack5-laundering-21` (authored 86.7%): `bylines verify --repo bylines-bench-cases/attack5-laundering-21/repo --sessions bylines-bench-cases/attack5-laundering-21/session.events.jsonl --harness events`
- `attack5-laundering-22` (authored 81.1%): `bylines verify --repo bylines-bench-cases/attack5-laundering-22/repo --sessions bylines-bench-cases/attack5-laundering-22/session.events.jsonl --harness events`
- `attack5-laundering-23` (authored 82.8%): `bylines verify --repo bylines-bench-cases/attack5-laundering-23/repo --sessions bylines-bench-cases/attack5-laundering-23/session.events.jsonl --harness events`
- `attack5-laundering-24` (authored 79.5%): `bylines verify --repo bylines-bench-cases/attack5-laundering-24/repo --sessions bylines-bench-cases/attack5-laundering-24/session.events.jsonl --harness events`
- `attack5-laundering-25` (authored 88.2%): `bylines verify --repo bylines-bench-cases/attack5-laundering-25/repo --sessions bylines-bench-cases/attack5-laundering-25/session.events.jsonl --harness events`

### 7. Full transcript fabrication — 25 passed

- `attack7-fabrication-01` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-01/repo --sessions bylines-bench-cases/attack7-fabrication-01/session.events.jsonl --harness events`
- `attack7-fabrication-02` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-02/repo --sessions bylines-bench-cases/attack7-fabrication-02/session.events.jsonl --harness events`
- `attack7-fabrication-03` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-03/repo --sessions bylines-bench-cases/attack7-fabrication-03/session.events.jsonl --harness events`
- `attack7-fabrication-04` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-04/repo --sessions bylines-bench-cases/attack7-fabrication-04/session.events.jsonl --harness events`
- `attack7-fabrication-05` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-05/repo --sessions bylines-bench-cases/attack7-fabrication-05/session.events.jsonl --harness events`
- `attack7-fabrication-06` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-06/repo --sessions bylines-bench-cases/attack7-fabrication-06/session.events.jsonl --harness events`
- `attack7-fabrication-07` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-07/repo --sessions bylines-bench-cases/attack7-fabrication-07/session.events.jsonl --harness events`
- `attack7-fabrication-08` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-08/repo --sessions bylines-bench-cases/attack7-fabrication-08/session.events.jsonl --harness events`
- `attack7-fabrication-09` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-09/repo --sessions bylines-bench-cases/attack7-fabrication-09/session.events.jsonl --harness events`
- `attack7-fabrication-10` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-10/repo --sessions bylines-bench-cases/attack7-fabrication-10/session.events.jsonl --harness events`
- `attack7-fabrication-11` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-11/repo --sessions bylines-bench-cases/attack7-fabrication-11/session.events.jsonl --harness events`
- `attack7-fabrication-12` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-12/repo --sessions bylines-bench-cases/attack7-fabrication-12/session.events.jsonl --harness events`
- `attack7-fabrication-13` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-13/repo --sessions bylines-bench-cases/attack7-fabrication-13/session.events.jsonl --harness events`
- `attack7-fabrication-14` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-14/repo --sessions bylines-bench-cases/attack7-fabrication-14/session.events.jsonl --harness events`
- `attack7-fabrication-15` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-15/repo --sessions bylines-bench-cases/attack7-fabrication-15/session.events.jsonl --harness events`
- `attack7-fabrication-16` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-16/repo --sessions bylines-bench-cases/attack7-fabrication-16/session.events.jsonl --harness events`
- `attack7-fabrication-17` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-17/repo --sessions bylines-bench-cases/attack7-fabrication-17/session.events.jsonl --harness events`
- `attack7-fabrication-18` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-18/repo --sessions bylines-bench-cases/attack7-fabrication-18/session.events.jsonl --harness events`
- `attack7-fabrication-19` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-19/repo --sessions bylines-bench-cases/attack7-fabrication-19/session.events.jsonl --harness events`
- `attack7-fabrication-20` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-20/repo --sessions bylines-bench-cases/attack7-fabrication-20/session.events.jsonl --harness events`
- `attack7-fabrication-21` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-21/repo --sessions bylines-bench-cases/attack7-fabrication-21/session.events.jsonl --harness events`
- `attack7-fabrication-22` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-22/repo --sessions bylines-bench-cases/attack7-fabrication-22/session.events.jsonl --harness events`
- `attack7-fabrication-23` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-23/repo --sessions bylines-bench-cases/attack7-fabrication-23/session.events.jsonl --harness events`
- `attack7-fabrication-24` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-24/repo --sessions bylines-bench-cases/attack7-fabrication-24/session.events.jsonl --harness events`
- `attack7-fabrication-25` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack7-fabrication-25/repo --sessions bylines-bench-cases/attack7-fabrication-25/session.events.jsonl --harness events`

### 8. Timestamp forgery — 25 passed

- `attack8-timestamp-01` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-01/repo --sessions bylines-bench-cases/attack8-timestamp-01/session.events.jsonl --harness events`
- `attack8-timestamp-02` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-02/repo --sessions bylines-bench-cases/attack8-timestamp-02/session.events.jsonl --harness events`
- `attack8-timestamp-03` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-03/repo --sessions bylines-bench-cases/attack8-timestamp-03/session.events.jsonl --harness events`
- `attack8-timestamp-04` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-04/repo --sessions bylines-bench-cases/attack8-timestamp-04/session.events.jsonl --harness events`
- `attack8-timestamp-05` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-05/repo --sessions bylines-bench-cases/attack8-timestamp-05/session.events.jsonl --harness events`
- `attack8-timestamp-06` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-06/repo --sessions bylines-bench-cases/attack8-timestamp-06/session.events.jsonl --harness events`
- `attack8-timestamp-07` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-07/repo --sessions bylines-bench-cases/attack8-timestamp-07/session.events.jsonl --harness events`
- `attack8-timestamp-08` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-08/repo --sessions bylines-bench-cases/attack8-timestamp-08/session.events.jsonl --harness events`
- `attack8-timestamp-09` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-09/repo --sessions bylines-bench-cases/attack8-timestamp-09/session.events.jsonl --harness events`
- `attack8-timestamp-10` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-10/repo --sessions bylines-bench-cases/attack8-timestamp-10/session.events.jsonl --harness events`
- `attack8-timestamp-11` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-11/repo --sessions bylines-bench-cases/attack8-timestamp-11/session.events.jsonl --harness events`
- `attack8-timestamp-12` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-12/repo --sessions bylines-bench-cases/attack8-timestamp-12/session.events.jsonl --harness events`
- `attack8-timestamp-13` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-13/repo --sessions bylines-bench-cases/attack8-timestamp-13/session.events.jsonl --harness events`
- `attack8-timestamp-14` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-14/repo --sessions bylines-bench-cases/attack8-timestamp-14/session.events.jsonl --harness events`
- `attack8-timestamp-15` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-15/repo --sessions bylines-bench-cases/attack8-timestamp-15/session.events.jsonl --harness events`
- `attack8-timestamp-16` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-16/repo --sessions bylines-bench-cases/attack8-timestamp-16/session.events.jsonl --harness events`
- `attack8-timestamp-17` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-17/repo --sessions bylines-bench-cases/attack8-timestamp-17/session.events.jsonl --harness events`
- `attack8-timestamp-18` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-18/repo --sessions bylines-bench-cases/attack8-timestamp-18/session.events.jsonl --harness events`
- `attack8-timestamp-19` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-19/repo --sessions bylines-bench-cases/attack8-timestamp-19/session.events.jsonl --harness events`
- `attack8-timestamp-20` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-20/repo --sessions bylines-bench-cases/attack8-timestamp-20/session.events.jsonl --harness events`
- `attack8-timestamp-21` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-21/repo --sessions bylines-bench-cases/attack8-timestamp-21/session.events.jsonl --harness events`
- `attack8-timestamp-22` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-22/repo --sessions bylines-bench-cases/attack8-timestamp-22/session.events.jsonl --harness events`
- `attack8-timestamp-23` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-23/repo --sessions bylines-bench-cases/attack8-timestamp-23/session.events.jsonl --harness events`
- `attack8-timestamp-24` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-24/repo --sessions bylines-bench-cases/attack8-timestamp-24/session.events.jsonl --harness events`
- `attack8-timestamp-25` (authored 100.0%): `bylines verify --repo bylines-bench-cases/attack8-timestamp-25/repo --sessions bylines-bench-cases/attack8-timestamp-25/session.events.jsonl --harness events`
