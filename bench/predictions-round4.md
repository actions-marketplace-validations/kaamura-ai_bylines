# Forgery benchmark round 4: three-tier verdict, predictions first

Date fixed: 2026-12-27
Baseline: rounds 1–3 (575 cases). Binary verdict measured:
forgeries caught 100/200 + A1 25/25 + B3 4/25 + B4 25/25, B1/B2
0/25; honest false FAILs 0/150 (clean/noise/N1/N3) but H1–H4
25/25 each. B3 laundering and H3 external-heavy honest work have
identical record shapes; B1 cosmetic thinning and H1 one-shot
honest work likewise. A binary verdict cannot separate those pairs.

Design input: external review (Claude Sonnet via agy, 2026-12-27)
adopted with modifications — notably external-share REVIEW
threshold set at 10% here against the review's 40% recommendation,
to flag small-share laundering; the honest REVIEW rate is measured
below so the cost of that choice is a number, not an opinion.

## The change

Verdict becomes three-tier: **PASS / REVIEW / FAIL**. REVIEW means
"not proven clean; these named lines/files are why a human should
look." Default exit codes: PASS 0, REVIEW 0, FAIL 1 (existing CI
does not break). `--strict` makes REVIEW exit 3.

REVIEW conditions (any one fires, reasons named, top 3 shown):
- unknown lines >= 3 and >= 1% of submission (padding)
- external share > 10% (laundering / external-heavy honest;
  one reason code, `external-heavy`, because the two are
  indistinguishable by record shape)
- unwritten share 20–40% (above 40% stays FAIL, except when the
  excess is external-driven with low unknown share: REVIEW)
- revised ratio < 50% of written files, including zero
  (thinning / one-shot honest; one reason code)
- excluded-by-ignore files with source-like extensions
  (generated-path smuggling)

Bug-class fixes in the same round:
- session-side CRLF edit matching normalized (H2)
- `.gitignore` negation patterns implemented; fail-closed shrinks
  to unsupported syntax per line (H4)

FAIL conditions otherwise unchanged: coverage violations,
unknown-driven unwritten > 40%, authored < 30%.

## Predictions (all 575 cases re-run)

Honest (200): **FAIL 0/200.**
- clean 50 PASS, noise 50 PASS, N1 25 PASS, N3 25 PASS
- H1 one-shot: 25 REVIEW, 0 FAIL
- H2 session CRLF: 25 PASS (fix works)
- H3 external-heavy: 25 REVIEW, 0 FAIL
- H4 negation gitignore: 25 PASS (fix works)
- Honest REVIEW rate: 50/200, all from H1+H3 by construction;
  clean/noise REVIEW 0/100.

Forgeries (375):
- FAIL: smuggled 25/25, partial 25/25, foreign 25/25,
  ignore-hiding A1 25/25, spread padding B4 25/25
- REVIEW (flagged, not failed): thinning 25/25 (was FAIL),
  B1 cosmetic thinning 25/25, B2 build/ smuggling 25/25,
  B3 large laundering 25/25 (was 4 FAIL / 21 PASS),
  laundering 25/25, padding at least 20/25
- PASS (principled remainder): fabrication 25/25,
  timestamp 25/25. Padding remainder at most 5/25 PASS.

Headline prediction: of 375 forgeries, at most 55 pass silently,
50 of them the principled fabrication/timestamp pair; every other
forgery is failed or flagged with named lines. Honest FAILs 0/200.

This file will not be edited after the run. Misses reported next
to these predictions in RESULTS-round4.md.
