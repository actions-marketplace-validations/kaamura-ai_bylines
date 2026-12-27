"""The four checks: reproduces, in_window, revised, coverage."""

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
# Supported: comments, blank lines, trailing-/ directory patterns,
# leading-/ anchoring, patterns containing a slash (anchored to the repo
# root), and */? wildcards that do not cross path separators.  Anything
# else (negation !, **, backslash escapes, nested .gitignore files) is
# unsupported and fails closed: the whole .gitignore excludes nothing
# and the offending lines are noted in the report.  Excluding too little
# (a false FAIL) is the safe failure; excluding too much lets a forgery
# through.

def _parse_gitignore(text: str) -> tuple[list[str], list[str]]:
    """(patterns, unsupported lines) for one .gitignore file's text."""
    patterns: list[str] = []
    unsupported: list[str] = []
    for raw in text.split("\n"):
        line = normalize_line(raw).rstrip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("!") or line.startswith("\\") or "**" in line:
            unsupported.append(line)
            continue
        patterns.append(line)
    return patterns, unsupported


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


def _gitignore_exclusions(
    repo_files: dict[str, dict],
    replayed: ReplayResult,
) -> tuple[set[str], list[str]]:
    """(files excluded from coverage by .gitignore, unsupported notes).

    Exclusion requires BOTH a .gitignore match AND eligibility: the
    file was written in the session, or it matches a known generated
    pattern.  Unsupported syntax anywhere disables exclusion entirely.
    """
    unsupported: list[str] = []
    for rel in sorted(repo_files):
        if rel != ".gitignore" and rel.endswith("/.gitignore"):
            unsupported.append(f"nested .gitignore not supported: {rel}")
    info = repo_files.get(".gitignore")
    if info is None or info["text"] is None:
        return set(), unsupported
    patterns, bad = _parse_gitignore(info["text"])
    unsupported.extend(bad)
    if unsupported or not patterns:
        return set(), unsupported
    excluded = set()
    for rel in repo_files:
        if rel == ".gitignore":
            continue
        if not any(_gitignore_matches(rel, pat) for pat in patterns):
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


def run_checks(
    repo_files: dict[str, dict],
    replayed: ReplayResult,
    events: list[Event],
    policy: Policy,
) -> tuple[dict, list[dict]]:
    """Returns (checks, per-file detail rows)."""
    checks: dict = {}
    rows: list[dict] = []

    # ---- per-file line classification (counted, text files only) ----
    tot_lines = tot_authored = tot_unwritten = 0
    tot_crlf_normalized = 0
    for rel, info in sorted(repo_files.items()):
        if info["binary"] or info["text"] is None:
            continue
        if not _counted(rel, policy):
            continue
        lines = info["text"].split("\n")
        crlf_lines = sum(1 for ln in lines if normalize_line(ln) != ln)
        authored = sum(1 for ln in lines if replayed.classify(ln) == "authored")
        external = sum(1 for ln in lines if replayed.classify(ln) == "external")
        unknown = len(lines) - authored - external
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
        tot_unwritten += external + unknown
        tot_crlf_normalized += crlf_lines

    authored_pct = (tot_authored / tot_lines) if tot_lines else 0.0
    unwritten_pct = (tot_unwritten / tot_lines) if tot_lines else 1.0
    checks["reproduces"] = {
        "status": "pass" if (tot_lines > 0
                             and authored_pct >= policy.authored_min
                             and unwritten_pct <= policy.unwritten_max)
                  else "fail",
        "note": None if tot_lines else "no counted files matched the policy",
        "lines": tot_lines, "authored": tot_authored,
        "unwritten": tot_unwritten,
        "authored_pct": round(authored_pct, 4),
        "unwritten_pct": round(unwritten_pct, 4),
        "authored_min": policy.authored_min,
        "unwritten_max": policy.unwritten_max,
        "crlf_normalized_lines": tot_crlf_normalized,
    }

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

    # ---- revised ----
    revised_files = [
        r["path"] for r in rows
        if r["ops"] >= policy.revised_min_ops and r["replay_match"] == "exact"
    ]
    checks["revised"] = {
        "status": "pass" if len(revised_files) >= policy.revised_min_files
                  else "fail",
        "files": revised_files,
        "min_files": policy.revised_min_files,
        "min_ops": policy.revised_min_ops,
        "final_newline_tolerated_files": [
            r["path"] for r in rows if r["final_newline_tolerated"]],
    }

    # ---- coverage ----
    # Files the policy excludes are not part of the submission at all:
    # they are neither counted nor flagged unexplained.  (Discovered by
    # dogfooding: a local .venv/ would otherwise drown the result.)
    # .gitignore-matched generated/session-written files are excluded
    # from the coverage verdict and named, never silently dropped.
    # They still count in reproduces above: the denominator does not
    # move, so the unwritten threshold keeps its round-1 meaning.
    ignore_excluded, gitignore_unsupported = _gitignore_exclusions(
        repo_files, replayed)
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
    if unexplained and policy.unexplained == "fail":
        cov_status = "fail"
    elif unexplained:
        cov_status = "warn"
    else:
        cov_status = "pass"
    checks["coverage"] = {
        "status": cov_status,
        "files": coverage_rows,
        "unexplained": unexplained,
        "excluded_by_ignore": excluded_by_ignore,
        "gitignore_unsupported": gitignore_unsupported,
    }

    return checks, rows
