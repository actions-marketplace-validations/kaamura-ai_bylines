"""The four checks plus the three-tier verdict (PASS / REVIEW / FAIL).

REVIEW means "not proven clean": record shapes that a binary verdict
cannot separate (laundering vs external-heavy honest work, thinning vs
one-shot honest work) are flagged with named lines/files for a human
instead of being failed or silently passed.  FAIL conditions are the
round-1..3 hard failures, except that an external-driven unwritten
excess and a missing revised file are REVIEW, not FAIL.
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

from .events import Event, normalize_line, normalize_text
from .policy import Policy
from .replay import ReplayResult

# Known generated-artifact patterns (gitignore syntax).  A file matched by
# the repo's .gitignore is excluded from the coverage verdict only if it
# was written in the session or matches one of these: without that
# restriction, smuggling a file and writing a .gitignore to cover it
# would be a free pass (benchmark round 2, attack A1).
# Extensions whose presence in an excluded-by-ignore file is worth a
# human look when the session does not explain the file's lines
# (generated-path smuggling, benchmark round 3 attack B2).
SOURCE_LIKE_EXTENSIONS = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".rb", ".go",
    ".rs", ".java", ".kt", ".scala", ".c", ".h", ".cpp", ".hpp", ".cs",
    ".php", ".swift", ".sh", ".pl", ".lua", ".r", ".jl", ".ex", ".erl",
    ".hs", ".ml", ".clj", ".vue", ".svelte",
}

# An unwritten excess above policy.unwritten_max is a hard FAIL only
# when unknown lines drive it.  Below this unknown share the excess is
# external-driven (laundering / external-heavy honest work share one
# record shape) and becomes REVIEW[external-heavy] instead.
UNKNOWN_DRIVEN_MIN_PCT = 0.10

GENERATED_PATTERNS = [
    "__pycache__/",
    "*.pyc",
    "*.pyo",
    "*.egg-info/",
    "node_modules/",
    "build/",
    "dist/",
    "out/",
    "target/",
    ".venv/",
    "venv/",
    ".tox/",
    ".pytest_cache/",
    ".mypy_cache/",
    ".next/",
    "htmlcov/",
]


def load_repo_files(repo: Path) -> dict[str, dict]:
    """All files under repo (excluding .git), with text/binary classification."""
    files: dict[str, dict] = {}
    for path in sorted(repo.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(repo).as_posix()
        if rel.startswith(".git/") or rel == ".git":
            continue
        data = path.read_bytes()
        binary = b"\x00" in data[:8192]
        files[rel] = {
            "bytes": len(data),
            "binary": binary,
            "text": None if binary else data.decode("utf-8", errors="replace"),
        }
    return files


def _matches(rel: str, pat: str) -> bool:
    if fnmatch.fnmatch(rel, pat):
        return True
    if pat.startswith("**/") and fnmatch.fnmatch(rel, pat[3:]):
        return True
    if "/" not in pat and fnmatch.fnmatch(Path(rel).name, pat):
        return True
    return False


def _counted(rel: str, policy: Policy) -> bool:
    if any(_matches(rel, pat) for pat in policy.exclude):
        return False
    return any(_matches(rel, pat) for pat in policy.include)


# ---- .gitignore subset -------------------------------------------------
# Supported: comments, blank lines, negation (!), trailing-/ directory
# patterns, leading-/ anchoring, patterns containing a slash (anchored
# to the repo root), and */? wildcards that do not cross path
# separators.  Anything else (**, backslash escapes) is unsupported and
# fails closed PER LINE: that line excludes nothing and is noted in the
# report, while the supported lines still apply.  Nested .gitignore
# files are noted and not applied.  Excluding too little (a false FAIL)
# is the safe failure; excluding too much lets a forgery through.

def _parse_gitignore(text: str) -> tuple[list[tuple[str, bool]], list[str]]:
    """(rules, unsupported lines); a rule is (pattern, negated)."""
    rules: list[tuple[str, bool]] = []
    unsupported: list[str] = []
    for raw in text.split("\n"):
        line = normalize_line(raw).rstrip()
        if not line or line.startswith("#"):
            continue
        negated = line.startswith("!")
        pat = line[1:] if negated else line
        if not pat or pat.startswith("\\") or "**" in pat:
            unsupported.append(line)
            continue
        rules.append((pat, negated))
    return rules, unsupported


def _pattern_regex(pat: str) -> re.Pattern:
    out = []
    for ch in pat:
        if ch == "*":
            out.append("[^/]*")
        elif ch == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(ch))
    return re.compile("".join(out) + r"\Z")


def _gitignore_matches(rel: str, pat: str) -> bool:
    """Does gitignore pattern `pat` match repo-relative path `rel`?

    A pattern matching a directory matches everything under it.  A
    pattern with no slash (other than a trailing one) matches a path
    component at any depth; otherwise it is anchored to the repo root.
    """
    dir_only = pat.endswith("/")
    core = pat[:-1] if dir_only else pat
    anchored = core.startswith("/") or "/" in core
    if core.startswith("/"):
        core = core[1:]
    if not core:
        return False
    rx = _pattern_regex(core)
    parts = rel.split("/")
    if anchored:
        # The file itself (unless directory-only), or any ancestor dir.
        if not dir_only and rx.match(rel):
            return True
        return any(rx.match("/".join(parts[:i]))
                   for i in range(1, len(parts)))
    # Unanchored: any single component; a directory component match
    # excludes its contents, the basename match excludes the file.
    components = parts[:-1] if dir_only else parts
    return any(rx.match(part) for part in components)


def _gitignore_ignored(rel: str, rules: list[tuple[str, bool]]) -> bool:
    """Git semantics: the last matching pattern decides."""
    ignored = False
    for pat, negated in rules:
        if _gitignore_matches(rel, pat):
            ignored = not negated
    return ignored


def _gitignore_exclusions(
    repo_files: dict[str, dict],
    replayed: ReplayResult,
) -> tuple[set[str], list[str]]:
    """(files excluded from coverage by .gitignore, unsupported notes).

    Exclusion requires BOTH a .gitignore match (negations applied) AND
    eligibility: the file was written in the session, or it matches a
    known generated pattern.  Unsupported syntax fails closed per line;
    it no longer disables the whole file.
    """
    unsupported: list[str] = []
    for rel in sorted(repo_files):
        if rel != ".gitignore" and rel.endswith("/.gitignore"):
            unsupported.append(f"nested .gitignore not supported: {rel}")
    info = repo_files.get(".gitignore")
    if info is None or info["text"] is None:
        return set(), unsupported
    rules, bad = _parse_gitignore(info["text"])
    unsupported.extend(bad)
    if not rules:
        return set(), unsupported
    excluded = set()
    for rel in repo_files:
        if rel == ".gitignore":
            continue
        if not _gitignore_ignored(rel, rules):
            continue
        eligible = (rel in replayed.states
                    or any(_gitignore_matches(rel, pat)
                           for pat in GENERATED_PATTERNS))
        if eligible:
            excluded.add(rel)
    return excluded, unsupported


def _replay_match(state: str | None, text: str) -> tuple[str, bool]:
    """(match, final_newline_tolerated) for replayed state vs repo text.

    Both sides go through the one CRLF normalization.  A difference in
    the final newline only is tolerated (and flagged); no other
    whitespace difference is.
    """
    if state is None:
        return "none", False
    ns, nt = normalize_text(state), normalize_text(text)
    if ns == nt:
        return "exact", False
    if ns + "\n" == nt or nt + "\n" == ns:
        return "exact", True
    return "diverged", False


def _reason(code: str, severity: str, message: str, count: int,
            items: list[dict]) -> dict:
    """One verdict reason: named items capped at 5, rest as a count."""
    return {
        "code": code, "severity": severity, "message": message,
        "count": count, "items": items[:5],
        "more": max(0, count - min(count, len(items[:5]))),
    }


# Reason display priority (external review, round 4): the smuggling
# hole first, then the unwritten band, revised, external, unknown.
_REASON_PRIORITY = [
    "excluded-source-like", "coverage-unexplained", "unwritten-excess",
    "no-exact-replay", "authored-below-min", "in-window",
    "unwritten-band", "revised-ratio", "external-heavy", "unknown-lines",
]


def run_checks(
    repo_files: dict[str, dict],
    replayed: ReplayResult,
    events: list[Event],
    policy: Policy,
) -> tuple[dict, list[dict], dict]:
    """Returns (checks, per-file detail rows, verdict info).

    Verdict info: {"verdict": "pass"|"review"|"fail",
    "reasons": [reason, ...]} with reasons sorted fail-first, then by
    display priority.  REVIEW reasons name the lines/files a human
    should look at (max 5 items each, remainder as a count).
    """
    checks: dict = {}
    rows: list[dict] = []
    reasons: list[dict] = []

    # .gitignore exclusions first: unknown lines inside excluded files
    # do not count toward the unknown-lines REVIEW condition (they are
    # already named as excluded; generated artifacts are not padding).
    ignore_excluded, gitignore_unsupported = _gitignore_exclusions(
        repo_files, replayed)

    # ---- per-file line classification (counted, text files only) ----
    tot_lines = tot_authored = tot_external = tot_unknown = 0
    tot_unwritten = 0
    tot_crlf_normalized = 0
    unknown_review_lines = 0
    unknown_samples: list[dict] = []
    external_samples: list[dict] = []
    for rel, info in sorted(repo_files.items()):
        if info["binary"] or info["text"] is None:
            continue
        if not _counted(rel, policy):
            continue
        lines = info["text"].split("\n")
        crlf_lines = sum(1 for ln in lines if normalize_line(ln) != ln)
        authored = external = unknown = 0
        for lineno, ln in enumerate(lines, 1):
            cls = replayed.classify(ln)
            if cls == "authored":
                authored += 1
            elif cls == "external":
                external += 1
                if rel not in ignore_excluded and len(external_samples) < 5:
                    external_samples.append({
                        "path": rel, "line": lineno,
                        "text": normalize_line(ln)[:120]})
            else:
                unknown += 1
                if rel not in ignore_excluded and len(unknown_samples) < 5:
                    unknown_samples.append({
                        "path": rel, "line": lineno,
                        "text": normalize_line(ln)[:120]})
        match, fn_tolerated = _replay_match(replayed.states.get(rel),
                                            info["text"])
        rows.append({
            "path": rel, "lines": len(lines), "authored": authored,
            "external": external, "unknown": unknown,
            "authored_pct": round(authored / len(lines), 4) if lines else 0.0,
            "replay_match": match, "ops": replayed.ops.get(rel, 0),
            "crlf_normalized_lines": crlf_lines,
            "final_newline_tolerated": fn_tolerated,
        })
        tot_lines += len(lines)
        tot_authored += authored
        tot_external += external
        tot_unknown += unknown
        tot_unwritten += external + unknown
        tot_crlf_normalized += crlf_lines
        if rel not in ignore_excluded:
            unknown_review_lines += unknown

    authored_pct = (tot_authored / tot_lines) if tot_lines else 0.0
    unwritten_pct = (tot_unwritten / tot_lines) if tot_lines else 1.0
    external_pct = (tot_external / tot_lines) if tot_lines else 0.0
    unknown_pct = (tot_unknown / tot_lines) if tot_lines else 0.0
    unknown_review_pct = (unknown_review_lines / tot_lines) if tot_lines else 0.0

    authored_fail = tot_lines == 0 or authored_pct < policy.authored_min
    unwritten_excess = unwritten_pct > policy.unwritten_max
    unknown_driven_excess = (unwritten_excess
                             and unknown_pct >= UNKNOWN_DRIVEN_MIN_PCT)
    external_heavy = external_pct > policy.review_external_max
    unwritten_band = (policy.review_unwritten_min <= unwritten_pct
                      <= policy.unwritten_max)
    if authored_fail or unknown_driven_excess:
        repro_status = "fail"
    elif unwritten_band or external_heavy or unwritten_excess:
        repro_status = "review"
    else:
        repro_status = "pass"
    checks["reproduces"] = {
        "status": repro_status,
        "note": None if tot_lines else "no counted files matched the policy",
        "lines": tot_lines, "authored": tot_authored,
        "external": tot_external, "unknown": tot_unknown,
        "unwritten": tot_unwritten,
        "authored_pct": round(authored_pct, 4),
        "external_pct": round(external_pct, 4),
        "unknown_pct": round(unknown_pct, 4),
        "unwritten_pct": round(unwritten_pct, 4),
        "authored_min": policy.authored_min,
        "unwritten_max": policy.unwritten_max,
        "crlf_normalized_lines": tot_crlf_normalized,
    }
    if authored_fail:
        reasons.append(_reason(
            "authored-below-min", "fail",
            f"authored {authored_pct:.1%} is below the "
            f"{policy.authored_min:.0%} minimum"
            if tot_lines else "no counted files matched the policy",
            tot_lines - tot_authored, unknown_samples))
    if unknown_driven_excess:
        reasons.append(_reason(
            "unwritten-excess", "fail",
            f"unwritten {unwritten_pct:.1%} exceeds "
            f"{policy.unwritten_max:.0%}, driven by unknown lines "
            f"({unknown_pct:.1%})",
            tot_unknown, unknown_samples))
    if unwritten_band:
        reasons.append(_reason(
            "unwritten-band", "review",
            f"unwritten {unwritten_pct:.1%} is in the "
            f"{policy.review_unwritten_min:.0%}–"
            f"{policy.unwritten_max:.0%} review band",
            tot_unwritten, external_samples or unknown_samples))
    if external_heavy:
        reasons.append(_reason(
            "external-heavy", "review",
            f"external lines are {external_pct:.1%} of the submission "
            f"(> {policy.review_external_max:.0%}): laundering and "
            "external-heavy honest work share this record shape; a "
            "human decides from the named lines",
            tot_external, external_samples))
    if (unknown_review_lines >= policy.review_unknown_min_lines
            and unknown_review_pct >= policy.review_unknown_min_pct):
        reasons.append(_reason(
            "unknown-lines", "review",
            f"{unknown_review_lines} unknown line(s) "
            f"({unknown_review_pct:.1%}) appear in no session record",
            unknown_review_lines, unknown_samples))

    # ---- in_window ----
    if policy.opens is None and policy.closes is None:
        checks["in_window"] = {"status": "skipped"}
    else:
        violations = [
            e for e in events
            if (policy.opens and e.ts < policy.opens)
            or (policy.closes and e.ts > policy.closes)
        ]
        checks["in_window"] = {
            "status": "pass" if not violations else "fail",
            "events": len(events),
            "violations": len(violations),
            "first_violation": (violations[0].ts.isoformat()
                                if violations else None),
        }
        if violations:
            reasons.append(_reason(
                "in-window", "fail",
                f"{len(violations)} event(s) outside the policy window",
                len(violations),
                [{"path": None, "line": None,
                  "text": violations[0].ts.isoformat()}]))

    # ---- revised ----
    # Ratio over written files, excluding .gitignore itself and
    # excluded-by-ignore files (neither is evidence of revision).
    written_rows = [r for r in rows
                    if r["ops"] >= 1 and r["path"] != ".gitignore"
                    and r["path"] not in ignore_excluded]
    revised_files = [
        r["path"] for r in written_rows
        if r["ops"] >= policy.revised_min_ops and r["replay_match"] == "exact"
    ]
    revised_ratio = (len(revised_files) / len(written_rows)
                     if written_rows else 0.0)
    # Spread padding destroys every exact replay while leaving
    # substantial unknown lines: that combination stays FAIL.  A low
    # ratio alone (thinning / one-shot honest) is REVIEW.
    no_exact_replay = (not revised_files
                       and unknown_review_lines
                       >= policy.review_unknown_min_lines
                       and unknown_review_pct >= UNKNOWN_DRIVEN_MIN_PCT)
    if no_exact_replay:
        revised_status = "fail"
    elif (revised_ratio < policy.review_revised_ratio_min
            or len(revised_files) < policy.revised_min_files):
        revised_status = "review"
    else:
        revised_status = "pass"
    checks["revised"] = {
        "status": revised_status,
        "files": revised_files,
        "written_files": len(written_rows),
        "revised_ratio": round(revised_ratio, 4),
        "min_files": policy.revised_min_files,
        "min_ops": policy.revised_min_ops,
        "final_newline_tolerated_files": [
            r["path"] for r in rows if r["final_newline_tolerated"]],
    }
    unrevised = [r["path"] for r in written_rows
                 if r["path"] not in revised_files]
    if no_exact_replay:
        reasons.append(_reason(
            "no-exact-replay", "fail",
            "no written file replays exactly and "
            f"{unknown_review_lines} unknown line(s) "
            f"({unknown_review_pct:.1%}) are unexplained",
            len(unrevised),
            [{"path": p} for p in unrevised]))
    elif revised_status == "review":
        reasons.append(_reason(
            "revised-ratio", "review",
            f"only {len(revised_files)}/{len(written_rows)} written "
            f"file(s) show an exact revision trace "
            f"({revised_ratio:.0%} < "
            f"{policy.review_revised_ratio_min:.0%}): thinning and "
            "one-shot honest work share this record shape",
            len(unrevised),
            [{"path": p} for p in unrevised]))

    # ---- coverage ----
    # Files the policy excludes are not part of the submission at all:
    # they are neither counted nor flagged unexplained.  (Discovered by
    # dogfooding: a local .venv/ would otherwise drown the result.)
    # .gitignore-matched generated/session-written files are excluded
    # from the coverage verdict and named, never silently dropped.
    # They still count in reproduces above: the denominator does not
    # move, so the unwritten threshold keeps its round-1 meaning.
    coverage_rows = []
    unexplained = []
    excluded_by_ignore = []
    for rel, info in sorted(repo_files.items()):
        if any(_matches(rel, pat) for pat in policy.exclude):
            continue
        if rel in replayed.states:
            cls = "reproduced"
        elif rel in policy.declared:
            cls = "declared"
        elif info["binary"]:
            cls = "binary"
        elif rel in ignore_excluded:
            cls = "excluded_by_ignore"
            excluded_by_ignore.append(rel)
        else:
            cls = "unexplained"
            unexplained.append(rel)
        coverage_rows.append({"path": rel, "class": cls})

    # Excluded source-like files the session does not explain are the
    # generated-path smuggling hole: named in round 2/3, now REVIEW.
    # A generated copy of a session-written file is mostly authored
    # lines and does not fire this.
    row_by_path = {r["path"]: r for r in rows}
    excluded_source_like = []
    for rel in excluded_by_ignore:
        if Path(rel).suffix.lower() not in SOURCE_LIKE_EXTENSIONS:
            continue
        row = row_by_path.get(rel)
        if row is None or not row["lines"]:
            continue
        if (row["unknown"] >= policy.review_unknown_min_lines
                and row["unknown"] / row["lines"] > 0.5):
            excluded_source_like.append(rel)

    if unexplained and policy.unexplained == "fail":
        cov_status = "fail"
    elif unexplained or excluded_source_like:
        cov_status = "review"
    else:
        cov_status = "pass"
    checks["coverage"] = {
        "status": cov_status,
        "files": coverage_rows,
        "unexplained": unexplained,
        "excluded_by_ignore": excluded_by_ignore,
        "excluded_source_like": excluded_source_like,
        "gitignore_unsupported": gitignore_unsupported,
    }
    if unexplained:
        reasons.append(_reason(
            "coverage-unexplained",
            "fail" if policy.unexplained == "fail" else "review",
            f"{len(unexplained)} file(s) the session never wrote",
            len(unexplained),
            [{"path": p} for p in unexplained]))
    if excluded_source_like:
        reasons.append(_reason(
            "excluded-source-like", "review",
            "excluded-by-ignore source file(s) the session does not "
            "explain (generated-path smuggling shape)",
            len(excluded_source_like),
            [{"path": p} for p in excluded_source_like]))

    reasons.sort(key=lambda r: (
        0 if r["severity"] == "fail" else 1,
        _REASON_PRIORITY.index(r["code"])
        if r["code"] in _REASON_PRIORITY else len(_REASON_PRIORITY)))
    if any(r["severity"] == "fail" for r in reasons):
        verdict = "fail"
    elif reasons:
        verdict = "review"
    else:
        verdict = "pass"
    return checks, rows, {"verdict": verdict, "reasons": reasons}
