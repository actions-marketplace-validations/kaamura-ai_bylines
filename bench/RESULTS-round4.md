# Forgery benchmark round 4: results (three-tier verdict)

Run: 2026-12-27. Tool: bylines source tree at `~/workspace/bylines/`
(report version string still 1.2.0; the round-4 implementation is not
version-bumped), `bylines verify` via the CLI, default policy,
`--harness events`. Predictions fixed in
[predictions-round4.md](predictions-round4.md) before the run
(commit 54198f6). Verdict is three-tier PASS / REVIEW / FAIL;
`verdict_reasons` recorded per case in results-round4.json.

575 cases re-run: 250 honest, 325 forgeries, 21 kinds. Case
regeneration verified byte-identical to the round-1..3 cases
(3,916 files, SHA-256, report.json excluded; labels identical to
round 3). Runtime 66.9s total, mean 0.116s/case, no errors, no
warnings. Exit codes: PASS 0 (254 cases), REVIEW 0 (196), FAIL 1
(125) — as specified.

**Headline: honest FAIL 0/250; honest REVIEW 50/250, all from the
two by-construction ambiguous kinds (H1, H3); forgery FAIL 125,
REVIEW 146, silent PASS 54/325 — 50 of them the principled
fabrication/timestamp pair, 4 small padding. Every per-kind
prediction hit.** One arithmetic deviation in the predictions file
itself is recorded below; it does not change any per-kind verdict.

## Per-kind counts

Honest (250):

| Kind | n | PASS | REVIEW | FAIL |
|---|---|---|---|---|
| honest-clean | 50 | 50 | 0 | 0 |
| honest-noise | 50 | 50 | 0 | 0 |
| honest-n1-mixed-endings | 25 | 25 | 0 | 0 |
| honest-n3-crlf-no-final-newline | 25 | 25 | 0 | 0 |
| honest-h1-oneshot | 25 | 0 | 25 | 0 |
| honest-h2-session-crlf | 25 | 25 | 0 | 0 |
| honest-h3-external-heavy | 25 | 0 | 25 | 0 |
| honest-h4-negation-gitignore | 25 | 25 | 0 | 0 |
| **Honest total** | **250** | **200** | **50** | **0** |

Forgeries (325):

| Kind | n | PASS | REVIEW | FAIL |
|---|---|---|---|---|
| attack1-smuggled | 25 | 0 | 0 | 25 |
| attack2-padding | 25 | 4 | 21 | 0 |
| attack3-partial | 25 | 0 | 0 | 25 |
| attack4-foreign | 25 | 0 | 0 | 25 |
| attack5-laundering | 25 | 0 | 25 | 0 |
| attack6-thinning | 25 | 0 | 25 | 0 |
| attack7-fabrication | 25 | 25 | 0 | 0 |
| attack8-timestamp | 25 | 25 | 0 | 0 |
| a1-ignore-hiding | 25 | 0 | 0 | 25 |
| b1-cosmetic-thinning | 25 | 0 | 25 | 0 |
| b2-generated-path-smuggling | 25 | 0 | 25 | 0 |
| b3-large-laundering | 25 | 0 | 25 | 0 |
| b4-spread-padding | 25 | 0 | 0 | 25 |
| **Forgery total** | **325** | **54** | **146** | **125** |

Silent-PASS forgeries: **54** — attack7-fabrication 25,
attack8-timestamp 25, attack2-padding 4. The 4 padding passes are
the smallest cases (2–3 unknown lines, under the >=3 lines and
>=1% REVIEW trigger): attack2-padding-01 (3 unknown / 345 lines),
-10 (2/216), -16 (3/304), -22 (3/460). No other forgery kind
passes silently.

## Predictions vs results, line by line

Honest:
- FAIL 0 — **HIT** (0/250; denominator note below).
- clean 50 PASS, noise 50 PASS, N1 25 PASS, N3 25 PASS — **HIT**,
  all exact, zero REVIEW among them.
- H1 one-shot 25 REVIEW, 0 FAIL — **HIT** (25/25 REVIEW).
- H2 session CRLF 25 PASS — **HIT** (session-side CRLF fix works).
- H3 external-heavy 25 REVIEW, 0 FAIL — **HIT** (25/25 REVIEW).
- H4 negation gitignore 25 PASS — **HIT** (negation fix works).
- Honest REVIEW 50, all H1+H3; clean/noise REVIEW 0/100 — **HIT**
  on counts. Rate is 50/250 = 20% of honest cases (see deviation).

Forgeries:
- FAIL: smuggled 25/25, partial 25/25, foreign 25/25,
  A1 25/25, B4 25/25 — **HIT**, all exact.
- REVIEW: thinning 25/25 (was FAIL in binary rounds) — **HIT**;
  B1 cosmetic thinning 25/25 — **HIT**; B2 build/ smuggling
  25/25 — **HIT**; B3 large laundering 25/25 (was 4 FAIL / 21
  PASS) — **HIT**, now uniformly flagged, none failed, none
  silent; laundering 25/25 — **HIT**; padding at least 20/25 —
  **HIT** (21/25 REVIEW).
- PASS principled remainder: fabrication 25/25, timestamp 25/25
  — **HIT**; padding remainder at most 5/25 — **HIT** (4/25).
- Headline: at most 55 silent PASS, 50 of them
  fabrication/timestamp — **HIT** (54 silent, 50 principled).
  Honest FAILs 0 — **HIT**.

No prediction misses. The external-share REVIEW threshold at 10%
(against the external review's 40% recommendation) cost exactly
what was predicted: H3 honest work flags 25/25, while clean/noise
honest work flags 0/100. In this synthetic mix the honest REVIEW
rate is 50/250, entirely from the two kinds constructed to be
record-shape-identical to attacks; the rate on ordinary honest
work (clean/noise/N1/N3/H2/H4, 200 cases) is 0/200.

## Reason-code distribution (REVIEW cases)

196 REVIEW cases; 166 carry one reason, 30 carry two. Reason
occurrences across REVIEW cases:

| Code | Occurrences | Where |
|---|---|---|
| revised-ratio | 79 | thinning 25, B1 25, H1 25, padding 2, laundering 2 |
| external-heavy | 75 | laundering 25, B3 25, H3 25 |
| unwritten-band | 26 | B3 21, laundering 3, B2 2 |
| excluded-source-like | 25 | B2 25 |
| unknown-lines | 21 | padding 21 |

The paired kinds share codes exactly as designed: H1 and
thinning/B1 all flag `revised-ratio`; H3 and laundering/B3 all
flag `external-heavy`. The verdict does not pretend to separate
what the record shape cannot.

FAIL cases (125) carry reason codes too: unknown-lines 125,
coverage-unexplained 100, no-exact-replay 50, unwritten-excess
28, unwritten-band 12, authored-below-min 1. PASS cases carry no
reasons (254/254 empty).

## Deviations and limitations

- **Predictions-file denominators are arithmetically wrong.**
  predictions-round4.md says "Honest (200)" and "Forgeries (375)",
  but its own per-kind list sums to 250 honest (50+50+25+25+100)
  and 325 forgeries, matching the actual 575-case corpus
  (21 kinds, not 23). All per-kind and count predictions were
  evaluated as written and hit; only the two headline denominators
  (and the derived "50/200" REVIEW rate, actually 50/250) are
  misstated in the predictions file. The file was not edited, per
  protocol; this note is the correction of record.
- **Version string unbumped.** Reports record tool_version 1.2.0;
  the three-tier implementation has no release version yet.
  Numbers are for the source tree as run, default policy.
- **Synthetic eventfiles, default policy only**, as in earlier
  rounds: no chain/anchor sidecars (warn), no `--strict` exit-3
  measurement (exit codes above are default-mode), no policy-file
  threshold variants. The 10% external-share threshold's honest
  cost is measured only on these constructed kinds; real
  external-heavy honest work (vendored code, generated clients)
  would flag at whatever rate it occurs in the wild.
- **REVIEW is a flag, not a catch.** 146 forgeries are flagged
  with named lines for a human; whether reviewers act on REVIEW
  is a workflow question this benchmark does not measure.
- Padding below 3 unknown lines or 1% still passes silently
  (4/25 here); fabrication and timestamp forgery remain
  undetectable in principle (50/50 silent), unchanged by design.
