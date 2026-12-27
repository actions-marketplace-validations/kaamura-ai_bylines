"""Round-4 three-tier verdict (PASS / REVIEW / FAIL) and bug fixes.

REVIEW flags record shapes a binary verdict cannot separate
(laundering vs external-heavy honest, thinning vs one-shot honest)
with named lines/files, exits 0 by default, and exits 3 under
--strict.  FAIL conditions are unchanged except external-driven
unwritten excess and a missing revised file, which are REVIEW.
"""

import json
from datetime import datetime, timedelta, timezone

from bylines.checks import run_checks
from bylines.cli import main
from bylines.events import Event
from bylines.policy import Policy
from bylines.replay import replay
from bylines.report import render_md

T = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)


def ev(minutes, kind, **kw):
    base = dict(ts=T + timedelta(minutes=minutes), session_id="s", kind=kind)
    base.update(kw)
    return Event(**base)


def module(name, n=30):
    return "".join(f"{name}_value_{i} = {i}\n" for i in range(n))


def iterative_events():
    """Two files, each draft-written then edited (revised ratio 100%)."""
    events = [ev(0, "meta")]
    minute = 1
    for name in ("app", "core"):
        draft = module(name, 29) + f"{name}_value_29 = 'draft'\n"
        events.append(ev(minute, "write", path=f"{name}.py", content=draft))
        events.append(ev(minute + 1, "edit", path=f"{name}.py",
                         old=f"{name}_value_29 = 'draft'\n",
                         new=f"{name}_value_29 = 29\n"))
        minute += 2
    events.append(ev(minute, "meta"))
    return events


def honest_files():
    return {"app.py": module("app"), "core.py": module("core")}


def check(events, files, policy=None):
    repo_files = {
        rel: {"bytes": len(text.encode()), "binary": False, "text": text}
        for rel, text in files.items()
    }
    return run_checks(repo_files, replay(events, "demo"), events,
                      policy or Policy())


def codes(verdict):
    return [r["code"] for r in verdict["reasons"]]


def test_clean_honest_passes_with_no_reasons():
    checks, _, verdict = check(iterative_events(), honest_files())
    assert verdict == {"verdict": "pass", "reasons": []}
    assert checks["revised"]["revised_ratio"] == 1.0


def test_padding_is_review_with_named_unknown_lines():
    files = honest_files()
    files["app.py"] += "".join(f"padded_{i} = {i}\n" for i in range(5))
    checks, _, verdict = check(iterative_events(), files)
    assert verdict["verdict"] == "review"
    assert "unknown-lines" in codes(verdict)
    reason = next(r for r in verdict["reasons"]
                  if r["code"] == "unknown-lines")
    assert reason["count"] == 5
    assert reason["items"][0]["path"] == "app.py"
    assert "padded_0" in reason["items"][0]["text"]


def test_external_heavy_is_review_not_fail():
    external = "".join(f"spec_line_{i} = {i}\n" for i in range(20))
    events = [ev(0, "visible", text="spec paste:\n" + external)]
    events += iterative_events()[1:]
    events.append(ev(9, "write", path="spec.py", content=external))
    files = honest_files()
    files["spec.py"] = external
    checks, _, verdict = check(events, files)
    assert verdict["verdict"] == "review"
    assert "external-heavy" in codes(verdict)
    assert checks["reproduces"]["status"] == "review"
    assert checks["reproduces"]["external_pct"] > 0.10


def test_one_shot_honest_is_review_revised_ratio():
    events = [
        ev(0, "meta"),
        ev(1, "write", path="app.py", content=module("app")),
        ev(2, "write", path="core.py", content=module("core")),
        ev(3, "meta"),
    ]
    checks, _, verdict = check(events, honest_files())
    assert verdict["verdict"] == "review"
    assert codes(verdict) == ["revised-ratio"]
    assert checks["revised"]["status"] == "review"
    assert checks["revised"]["revised_ratio"] == 0.0


def test_excluded_source_like_is_review():
    gitignore = "build/\n"
    events = iterative_events()
    events.insert(-1, ev(8, "write", path=".gitignore", content=gitignore))
    files = honest_files()
    files[".gitignore"] = gitignore
    files["build/extra.py"] = "".join(
        f"smuggled_{i} = {i}\n" for i in range(10))
    checks, _, verdict = check(events, files)
    assert verdict["verdict"] == "review"
    assert "excluded-source-like" in codes(verdict)
    assert checks["coverage"]["excluded_source_like"] == ["build/extra.py"]
    # Unknown lines inside the excluded file do not double-fire.
    assert "unknown-lines" not in codes(verdict)


def test_session_side_crlf_edit_passes():
    draft = module("app", 29) + "app_value_29 = 'draft'\n"
    events = [
        ev(0, "meta"),
        ev(1, "write", path="app.py", content=draft),
        ev(2, "edit", path="app.py",
           old="app_value_29 = 'draft'\r\n",
           new="app_value_29 = 29\r\n"),
        ev(3, "write", path="core.py", content=module("core", 29)
           + "core_value_29 = 'draft'\n"),
        ev(4, "edit", path="core.py",
           old="core_value_29 = 'draft'\r\n",
           new="core_value_29 = 29\r\n"),
        ev(5, "meta"),
    ]
    result = replay(events, "demo")
    assert result.warnings == []
    checks, _, verdict = check(events, honest_files())
    assert verdict["verdict"] == "pass"
    assert checks["revised"]["status"] == "pass"


def test_negation_gitignore_honest_passes():
    gitignore = "build/\n*.egg-info/\n!build/keep.txt\n"
    keep = "keep this file\n"
    events = iterative_events()
    events.insert(-1, ev(8, "write", path=".gitignore", content=gitignore))
    events.insert(-1, ev(9, "write", path="build/keep.txt", content=keep))
    files = honest_files()
    files[".gitignore"] = gitignore
    files["build/keep.txt"] = keep
    files["build/lib/app.py"] = module("app")  # generated copy, authored
    files["project.egg-info/PKG-INFO"] = "Metadata-Version: 2.1\n"
    checks, _, verdict = check(events, files)
    assert verdict["verdict"] == "pass"
    assert checks["coverage"]["unexplained"] == []
    assert "build/lib/app.py" in checks["coverage"]["excluded_by_ignore"]
    assert "build/keep.txt" not in checks["coverage"]["excluded_by_ignore"]


def test_unsupported_syntax_still_fail_closed_per_line():
    gitignore = "build/\n**/secret.py\n"
    events = iterative_events()
    events.insert(-1, ev(8, "write", path=".gitignore", content=gitignore))
    files = honest_files()
    files[".gitignore"] = gitignore
    files["build/lib/app.py"] = module("app")
    files["secret.py"] = "smuggled = True\n"
    checks, _, verdict = check(events, files)
    # The ** line excludes nothing (secret.py stays unexplained and
    # fails coverage); the supported build/ line still applies.
    assert verdict["verdict"] == "fail"
    assert checks["coverage"]["unexplained"] == ["secret.py"]
    assert checks["coverage"]["excluded_by_ignore"] == ["build/lib/app.py"]
    assert checks["coverage"]["gitignore_unsupported"] == ["**/secret.py"]


def test_policy_can_override_review_thresholds(tmp_path):
    policy_file = tmp_path / "policy.toml"
    policy_file.write_text("[review]\nexternal_max = 0.50\n")
    policy = Policy.load(policy_file)
    assert policy.review_external_max == 0.50
    assert policy.as_dict()["review"]["external_max"] == 0.50


def test_markdown_shows_top3_reasons_max5_items():
    reasons = []
    for i in range(4):
        reasons.append({
            "code": f"reason-{i}", "severity": "review",
            "message": f"message {i}", "count": 7,
            "items": [{"path": f"f{j}.py", "line": j + 1,
                       "text": f"line {j}"} for j in range(5)],
            "more": 2,
        })
    report = {
        "verdict": "review", "verdict_reasons": reasons,
        "repo": {"path": "/tmp/demo", "commit": None},
        "inputs": {"sessions": [{}], "events_total": 1,
                   "ts_min": None, "ts_max": None, "harness": "events",
                   "anchor": None},
        "checks": {"reproduces": {"status": "review",
                                  "authored_pct": 0.9,
                                  "authored_min": 0.3,
                                  "unwritten_pct": 0.1,
                                  "unwritten_max": 0.4}},
        "files": [],
    }
    md = render_md(report)
    assert "REVIEW[reason-0]" in md
    assert "REVIEW[reason-2]" in md
    assert "reason-3" not in md.split("## Checks")[0]
    assert "and 2 more" in md
    assert "and 1 more reason(s)" in md


def _cli_setup(tmp_path, events, files):
    repo = tmp_path / "demo"
    repo.mkdir()
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    session = tmp_path / "session.events.jsonl"
    lines = [json.dumps({"bylines_events": 1})]
    for e in events:
        rec = {"ts": e.ts.isoformat(), "session_id": "s", "kind": e.kind}
        for key in ("path", "content", "old", "new", "text"):
            if getattr(e, key) is not None:
                rec[key] = getattr(e, key)
        lines.append(json.dumps(rec))
    session.write_text("\n".join(lines) + "\n")
    return repo, session


def test_cli_review_exits_0_default_3_strict(tmp_path):
    events = [
        ev(0, "meta"),
        ev(1, "write", path="app.py", content=module("app")),
        ev(2, "write", path="core.py", content=module("core")),
        ev(3, "meta"),
    ]
    repo, session = _cli_setup(tmp_path, events, honest_files())
    out = tmp_path / "report.json"
    code = main(["verify", "--repo", str(repo), "--sessions", str(session),
                 "--harness", "events", "--out", str(out)])
    assert code == 0
    report = json.loads(out.read_text())
    assert report["verdict"] == "review"
    assert report["verdict_reasons"][0]["code"] == "revised-ratio"
    code = main(["verify", "--repo", str(repo), "--sessions", str(session),
                 "--harness", "events", "--strict"])
    assert code == 3


def test_cli_fail_exits_1_with_and_without_strict(tmp_path):
    files = honest_files()
    files["smuggled.py"] = module("smuggled", 10)
    repo, session = _cli_setup(tmp_path, iterative_events(), files)
    for extra in ([], ["--strict"]):
        code = main(["verify", "--repo", str(repo),
                     "--sessions", str(session),
                     "--harness", "events", *extra])
        assert code == 1
