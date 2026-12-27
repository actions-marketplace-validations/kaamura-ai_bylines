"""Round-2 bug-class false-FAIL fixes: CRLF, .gitignore, final newline.

Each test builds an honest iterative session (draft write + edit) and a
repo tree, then runs the checks directly.  The ignore-hiding attack and
the unsupported-syntax case pin the fail-closed side of the .gitignore
exclusion.
"""

from datetime import datetime, timedelta, timezone

from bylines.checks import run_checks
from bylines.events import Event
from bylines.policy import Policy
from bylines.replay import replay

T = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)

APP_V1 = "def main():\n    # TODO finish\n"
APP_OLD = "    # TODO finish\n"
APP_NEW = "    print('hello')\n    return 0\n"
APP_FINAL = "def main():\n    print('hello')\n    return 0\n"
README = "# demo\n\nA small honest project.\n"


def ev(minutes, kind, **kw):
    base = dict(ts=T + timedelta(minutes=minutes), session_id="s", kind=kind)
    base.update(kw)
    return Event(**base)


def honest_events(extra_files=None):
    events = [
        ev(0, "meta"),
        ev(1, "write", path="app.py", content=APP_V1),
        ev(2, "edit", path="app.py", old=APP_OLD, new=APP_NEW),
        ev(3, "write", path="README.md", content=README),
    ]
    minute = 4
    for path, content in (extra_files or {}).items():
        events.append(ev(minute, "write", path=path, content=content))
        minute += 1
    events.append(ev(minute, "meta"))
    return events


def repo_files(files):
    return {
        rel: {"bytes": len(text.encode()), "binary": False, "text": text}
        for rel, text in files.items()
    }


def check(events, files):
    checks, rows, verdict = run_checks(repo_files(files),
                                       replay(events, "demo"),
                                       events, Policy())
    return checks, rows, verdict


def statuses(checks):
    return {name: c["status"] for name, c in checks.items()}


def test_crlf_honest_repo_passes():
    files = {
        "app.py": APP_FINAL.replace("\n", "\r\n"),
        "README.md": README.replace("\n", "\r\n"),
    }
    checks, _, _ = check(honest_events(), files)
    assert statuses(checks) == {
        "reproduces": "pass", "in_window": "skipped",
        "revised": "pass", "coverage": "pass",
    }
    assert checks["reproduces"]["authored_pct"] == 1.0
    assert checks["reproduces"]["crlf_normalized_lines"] > 0


def test_mixed_line_endings_pass():
    files = {
        "app.py": APP_FINAL.replace("\n", "\r\n"),
        "README.md": README,
    }
    checks, _, _ = check(honest_events(), files)
    assert checks["reproduces"]["status"] == "pass"
    assert checks["revised"]["status"] == "pass"
    assert checks["coverage"]["status"] == "pass"


def test_generated_files_with_session_gitignore_pass_and_are_named():
    gitignore = "build/\n*.egg-info/\n__pycache__/\n"
    events = honest_events({".gitignore": gitignore})
    files = {
        "app.py": APP_FINAL,
        "README.md": README,
        ".gitignore": gitignore,
        "build/lib/app.py": APP_FINAL,
        "project.egg-info/PKG-INFO": "Metadata-Version: 2.1\nName: demo\n",
        "src/__pycache__/app.cpython-312.pyc.txt": "bytecode-ish\n",
    }
    checks, _, _ = check(events, files)
    assert checks["coverage"]["status"] == "pass"
    assert checks["coverage"]["unexplained"] == []
    assert sorted(checks["coverage"]["excluded_by_ignore"]) == [
        "build/lib/app.py",
        "project.egg-info/PKG-INFO",
        "src/__pycache__/app.cpython-312.pyc.txt",
    ]
    classes = {r["path"]: r["class"] for r in checks["coverage"]["files"]}
    assert classes["build/lib/app.py"] == "excluded_by_ignore"


def test_ignore_hiding_attack_still_fails():
    # Smuggle a file, write a .gitignore in-session to cover it.  The
    # smuggled file is neither session-written nor a known generated
    # pattern, so exclusion must not apply.
    gitignore = "secret.py\n"
    events = honest_events({".gitignore": gitignore})
    files = {
        "app.py": APP_FINAL,
        "README.md": README,
        ".gitignore": gitignore,
        "secret.py": "TOKEN = 'smuggled'\n",
    }
    checks, _, _ = check(events, files)
    assert checks["coverage"]["status"] == "fail"
    assert checks["coverage"]["unexplained"] == ["secret.py"]
    assert checks["coverage"]["excluded_by_ignore"] == []


def test_unsupported_gitignore_syntax_fails_closed_per_line():
    # Round 4: negation is supported; a ** line excludes nothing by
    # itself but no longer disables the supported lines around it.
    gitignore = "build/\n**/keep.py\n"
    events = honest_events({".gitignore": gitignore})
    files = {
        "app.py": APP_FINAL,
        "README.md": README,
        ".gitignore": gitignore,
        "build/lib/app.py": APP_FINAL,
    }
    checks, _, _ = check(events, files)
    assert checks["coverage"]["status"] == "pass"
    assert checks["coverage"]["unexplained"] == []
    assert checks["coverage"]["excluded_by_ignore"] == ["build/lib/app.py"]
    assert checks["coverage"]["gitignore_unsupported"] == ["**/keep.py"]


def test_nested_gitignore_noted_root_still_applies():
    gitignore = "build/\n"
    events = honest_events({".gitignore": gitignore})
    files = {
        "app.py": APP_FINAL,
        "README.md": README,
        ".gitignore": gitignore,
        "sub/.gitignore": "*.log\n",
        "build/lib/app.py": APP_FINAL,
    }
    checks, _, _ = check(events, files)
    # Round 4: the nested file is noted and not applied; the root
    # .gitignore keeps working (fail-closed per line, not per file).
    assert checks["coverage"]["excluded_by_ignore"] == ["build/lib/app.py"]
    assert any("nested" in note
               for note in checks["coverage"]["gitignore_unsupported"])


def test_missing_final_newline_passes_and_is_counted():
    files = {
        "app.py": APP_FINAL.rstrip("\n"),
        "README.md": README.rstrip("\n"),
    }
    checks, _, _ = check(honest_events(), files)
    assert checks["revised"]["status"] == "pass"
    assert sorted(checks["revised"]["final_newline_tolerated_files"]) == [
        "README.md", "app.py"]
    assert checks["reproduces"]["status"] == "pass"
    assert checks["coverage"]["status"] == "pass"


def test_crlf_plus_missing_final_newline_passes():
    files = {
        "app.py": APP_FINAL.rstrip("\n").replace("\n", "\r\n"),
        "README.md": README.rstrip("\n").replace("\n", "\r\n"),
    }
    checks, _, _ = check(honest_events(), files)
    assert checks["revised"]["status"] == "pass"
    assert checks["reproduces"]["status"] == "pass"
    assert checks["coverage"]["status"] == "pass"


def test_real_content_difference_still_breaks_exact_replay():
    files = {
        "app.py": APP_FINAL.replace("hello", "goodbye"),
        "README.md": README,
    }
    checks, _, verdict = check(honest_events(), files)
    # Round 4: a diverged replay is REVIEW[revised-ratio], not FAIL;
    # the exact-match requirement itself is unchanged.
    assert checks["revised"]["status"] == "review"
    assert checks["revised"]["files"] == []
    assert checks["revised"]["final_newline_tolerated_files"] == []
    assert verdict["verdict"] == "review"
