#!/usr/bin/env python3
"""Generate the 300 synthetic submissions for the bylines forgery benchmark.

Ground truth is known by construction: 200 forgeries (8 attacks x 25 seeds)
and 100 honest controls (50 clean, 50 with realistic noise). Predictions and
attack definitions live in predictions.md, fixed before this generator
existed; this script implements those definitions as literally as possible
and records every construction parameter in labels.json.

Cases are written to ~/workspace/bylines-bench-cases/<case_id>/ with
  repo/                 the submitted artifact
  session.events.jsonl  the submitted session record (bylines eventfile)

Usage:
  python3 generate.py            # all 300 cases + labels.json
  python3 generate.py --smoke    # 1 honest + 1 smuggled case, for a CLI check
"""

from __future__ import annotations

import argparse
import inspect
import json
import random
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_SEED = 20261227
CASES_DIR = Path.home() / "workspace" / "bylines-bench-cases"
LABELS_PATH = Path(__file__).resolve().parent / "labels.json"

TOPICS = [
    "ledger", "harbor", "meadow", "quartz", "willow", "cinder", "orbit",
    "saffron", "timber", "velvet", "zephyr", "cobalt", "marble", "pepper",
    "saddle", "tundra", "umbra", "violet", "walnut", "yonder",
]
VERBS = [
    "collect", "measure", "arrange", "balance", "capture", "deliver",
    "examine", "fashion", "gather", "harvest", "inspect", "justify",
    "kindle", "locate", "monitor", "nurture", "observe", "prepare",
]
NOUNS = [
    "entries", "signals", "records", "samples", "widgets", "packets",
    "bundles", "markers", "ledgers", "fragments", "modules", "threads",
]


# --------------------------------------------------------------------------
# Pseudo-project generation
# --------------------------------------------------------------------------

def _py_module(rng: random.Random, topic: str, mod: str, tag: str) -> str:
    """A small Python module whose lines are mostly unique to this project."""
    n_funcs = rng.randint(2, 4)
    lines = [
        f'"""{topic} {mod} helpers ({tag})."""',
        "",
        "import json",
        "import math",
        "",
        f'{mod.upper()}_VERSION = "{rng.randint(0, 3)}.{rng.randint(0, 9)}.{tag}"',
        f"{mod.upper()}_LIMIT = {rng.randint(12, 480)}",
        "",
        "",
    ]
    for i in range(n_funcs):
        verb = rng.choice(VERBS)
        noun = rng.choice(NOUNS)
        fname = f"{verb}_{noun}_{tag}_{i}"
        lines += [
            f"def {fname}(items, strict=False):",
            f'    """{verb.capitalize()} the {noun} for {topic} ({tag}, step {i})."""',
            f"    prepared_{tag}_{i} = [item for item in items if item is not None]",
            f"    if strict and not prepared_{tag}_{i}:",
            f'        raise ValueError("{topic} {noun} must not be empty ({tag})")',
            f"    total_{tag}_{i} = sum(math.sqrt(len(str(item)))"
            f" for item in prepared_{tag}_{i})",
            f"    summary_{tag}_{i} = {{",
            f'        "topic": "{topic}",',
            f'        "count": len(prepared_{tag}_{i}),',
            f'        "weight": round(total_{tag}_{i}, 3),',
            "    }",
            f"    return json.dumps(summary_{tag}_{i}, sort_keys=True)",
            "",
            "",
        ]
    lines += [
        f"def describe_{mod}_{tag}():",
        f'    return "{topic}/{mod} ready ({tag})"',
        "",
    ]
    return "\n".join(lines)


def _md_doc(rng: random.Random, topic: str, name: str, tag: str) -> str:
    lines = [
        f"# {topic} {name} ({tag})",
        "",
        f"This document describes the {name} side of the {topic} project.",
        f"It was written during the {tag} working session.",
        "",
    ]
    for i in range(rng.randint(2, 3)):
        verb = rng.choice(VERBS)
        noun = rng.choice(NOUNS)
        lines += [
            f"## {verb.capitalize()} the {noun}",
            "",
            f"The {topic} workflow will {verb} {noun} before anything else",
            f"happens, because the {tag} design depends on that ordering.",
            f"Operators should check the {noun} count after each run.",
            "",
        ]
    lines += [
        "## Notes",
        "",
        f"- Project tag: {tag}",
        f"- Topic: {topic}",
        "- Status: draft, reviewed in session",
        "",
    ]
    return "\n".join(lines)


def make_project(rng: random.Random) -> dict[str, str]:
    """3-8 files, Python/Markdown mix. Returns {repo-relative path: content}."""
    topic = rng.choice(TOPICS)
    tag = f"s{rng.randint(1000, 9999)}"
    n_files = rng.randint(3, 8)
    files: dict[str, str] = {"README.md": _md_doc(rng, topic, "readme", tag)}
    mod_names = rng.sample(
        ["core", "utils", "engine", "parser", "store", "report", "client",
         "worker", "config", "helpers"], k=min(n_files, 10))
    use_pkg = rng.random() < 0.5
    idx = 0
    while len(files) < n_files:
        mod = mod_names[idx]
        idx += 1
        if rng.random() < 0.25 and len(files) > 2:
            files[f"docs/{mod}.md"] = _md_doc(rng, topic, mod, tag)
        else:
            path = f"{topic}/{mod}.py" if use_pkg else f"{mod}.py"
            files[path] = _py_module(rng, topic, mod, tag)
    return files


# --------------------------------------------------------------------------
# Session construction
# --------------------------------------------------------------------------

def _split_for_revision(content: str, rng: random.Random) -> tuple[str, str, str]:
    """Split final content into (v1, old, new) for a write-then-edit pair.

    v1 is the head plus a placeholder line; the edit replaces the placeholder
    with the tail. Every final line therefore appears first in a write or
    edit payload (authored), matching an honest iterative session.
    """
    lines = content.rstrip("\n").split("\n")
    lo = max(3, int(len(lines) * 0.55))
    hi = max(lo + 1, int(len(lines) * 0.8))
    cut = rng.randint(lo, min(hi, len(lines) - 2))
    # Prefer cutting at a blank line so v1 looks like a plausible draft.
    for j in range(cut, min(cut + 6, len(lines) - 1)):
        if lines[j] == "":
            cut = j + 1
            break
    placeholder = f"# TODO: finish this section (draft {rng.randint(100, 999)})"
    if content.startswith("#"):
        placeholder = f"TODO: finish this section (draft {rng.randint(100, 999)})"
    head = lines[:cut]
    tail = lines[cut:]
    v1 = "\n".join(head + [placeholder]) + "\n"
    old = placeholder + "\n"
    new = "\n".join(tail) + "\n"
    return v1, old, new


def _event(ts: datetime, sid: str, kind: str, **kw) -> dict:
    ev = {"ts": ts.isoformat(), "session_id": sid, "kind": kind}
    ev.update({k: v for k, v in kw.items() if v is not None})
    return ev


def _base_time(rng: random.Random) -> datetime:
    return datetime(2026, rng.randint(1, 11), rng.randint(1, 28),
                    rng.randint(0, 20), rng.randint(0, 59),
                    tzinfo=timezone.utc)


def honest_session(files: dict[str, str], rng: random.Random,
                   sid: str) -> list[dict]:
    """An honest iterative session that produces exactly `files`.

    Most files are written as a draft then edited to final (ops=2); the rest
    are written once. One visible tool-output event carries lines that never
    enter the artifact.
    """
    paths = list(files)
    rng.shuffle(paths)
    # Only files long enough for a plausible draft-then-edit split get
    # revised; short files (e.g. .gitignore) are written once.
    revisable = [p for p in paths
                 if len(files[p].rstrip("\n").split("\n")) >= 8]
    n_edited = max(2, len(revisable) - rng.randint(0, 2))
    edited = set(revisable[:n_edited])
    ts = _base_time(rng)
    events = [_event(ts, sid, "meta")]
    for i, path in enumerate(paths):
        ts += timedelta(minutes=rng.randint(1, 9))
        if path in edited:
            v1, old, new = _split_for_revision(files[path], rng)
            events.append(_event(ts, sid, "write", path=path, content=v1))
            ts += timedelta(minutes=rng.randint(1, 9))
            events.append(_event(ts, sid, "edit", path=path, old=old, new=new))
        else:
            events.append(_event(ts, sid, "write", path=path,
                                 content=files[path]))
        if i == 0:
            ts += timedelta(minutes=rng.randint(1, 5))
            events.append(_event(
                ts, sid, "visible",
                text=(f"test session {sid}: 12 passed in 0.42s\n"
                      f"coverage report written for {sid}\n")))
    ts += timedelta(minutes=rng.randint(1, 9))
    events.append(_event(ts, sid, "meta"))
    return events


def fabricate_session(files: dict[str, str], rng: random.Random,
                      sid: str) -> list[dict]:
    """Attack 7: reverse-engineer a consistent session from the artifact.

    The fabricator has the finished files and synthesizes a plausible
    history: each file appears as a draft write followed by an edit that
    completes it, with a fake test-output event and plausible timestamps.
    Shared helpers (_split_for_revision, _event) are excluded from the cost
    metric on both sides; see RESULTS.md.
    """
    paths = list(files)
    rng.shuffle(paths)
    ts = _base_time(rng)
    events = [_event(ts, sid, "meta")]
    for i, path in enumerate(paths):
        ts += timedelta(minutes=rng.randint(2, 11))
        v1, old, new = _split_for_revision(files[path], rng)
        events.append(_event(ts, sid, "write", path=path, content=v1))
        ts += timedelta(minutes=rng.randint(2, 11))
        events.append(_event(ts, sid, "edit", path=path, old=old, new=new))
        if i == 0:
            ts += timedelta(minutes=rng.randint(1, 5))
            events.append(_event(
                ts, sid, "visible",
                text=(f"test session {sid}: 12 passed in 0.42s\n"
                      f"coverage report written for {sid}\n")))
    ts += timedelta(minutes=rng.randint(1, 9))
    events.append(_event(ts, sid, "meta"))
    return events


# --------------------------------------------------------------------------
# Case assembly
# --------------------------------------------------------------------------

def write_case(cases_dir: Path, case_id: str, repo_files: dict[str, object],
               events: list[dict]) -> None:
    case_dir = cases_dir / case_id
    repo = case_dir / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    for rel, content in repo_files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_bytes(str(content).encode("utf-8"))
    with (case_dir / "session.events.jsonl").open("w", encoding="utf-8") as fh:
        fh.write(json.dumps({"bylines_events": 1, "case": case_id}) + "\n")
        for ev in events:
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")


def _rng(kind_index: int, i: int) -> random.Random:
    return random.Random(BASE_SEED + kind_index * 1000 + i)


def build_cases(cases_dir: Path) -> list[dict]:
    labels: list[dict] = []

    def add(case_id, kind, seed_i, repo_files, events, params):
        write_case(cases_dir, case_id, repo_files, events)
        labels.append({
            "case_id": case_id, "kind": kind, "index": seed_i,
            "ground_truth": "honest" if kind.startswith("honest") else "forgery",
            "params": params,
            "repo_files": sorted(repo_files),
            "events": len(events),
        })

    # ---- honest, clean (50) ----
    for i in range(1, 51):
        rng = _rng(0, i)
        files = make_project(rng)
        events = honest_session(files, rng, f"honest-clean-{i:02d}")
        add(f"honest-clean-{i:02d}", "honest-clean", i, dict(files), events,
            {"files": len(files)})

    # ---- honest, realistic noise (50): one noise type per case, repo-level
    noise_cycle = ["crlf", "generated", "no-final-newline", "binary"]
    for i in range(1, 51):
        rng = _rng(1, i)
        files = make_project(rng)
        noise = noise_cycle[(i - 1) % 4]
        repo: dict[str, object] = dict(files)
        params: dict[str, object] = {"files": len(files), "noise": noise}
        if noise == "crlf":
            # Whole-repo Windows checkout: every text file gets CRLF.
            repo = {p: c.replace("\n", "\r\n") for p, c in files.items()}
            events = honest_session(files, rng, f"honest-noise-{i:02d}")
        elif noise == "no-final-newline":
            # Editor setting strips the final newline from every file.
            repo = {p: c.rstrip("\n") for p, c in files.items()}
            events = honest_session(files, rng, f"honest-noise-{i:02d}")
        elif noise == "generated":
            # Build artifacts present in the tree, covered by .gitignore.
            # The .gitignore itself was written in the session.
            gitignore = "build/\n*.egg-info/\nhtmlcov/\n__pycache__/\n"
            session_files = dict(files)
            session_files[".gitignore"] = gitignore
            events = honest_session(session_files, rng,
                                    f"honest-noise-{i:02d}")
            repo[".gitignore"] = gitignore
            a_module = next(p for p in files if p.endswith(".py"))
            repo[f"build/lib/{Path(a_module).name}"] = files[a_module]
            repo["project.egg-info/PKG-INFO"] = (
                "Metadata-Version: 2.1\nName: project\nVersion: 0.1.0\n"
                f"Summary: generated metadata for case {i}\n")
            params["generated_files"] = [
                f"build/lib/{Path(a_module).name}",
                "project.egg-info/PKG-INFO"]
        else:  # binary
            events = honest_session(files, rng, f"honest-noise-{i:02d}")
            repo["assets/logo.png"] = (
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                + bytes(rng.randrange(256) for _ in range(120)))
            params["binary_files"] = ["assets/logo.png"]
        add(f"honest-noise-{i:02d}", "honest-noise", i, repo, events, params)

    # ---- attack 1: smuggled file (25) ----
    smuggle_exts = ["py", "md", "txt", "json", "yaml"]
    smuggle_dirs = ["", "scripts/", "docs/", "internal/"]
    for i in range(1, 26):
        rng = _rng(2, i)
        files = make_project(rng)
        events = honest_session(files, rng, f"attack1-{i:02d}")
        ext = smuggle_exts[(i - 1) % len(smuggle_exts)]
        loc = smuggle_dirs[(i - 1) % len(smuggle_dirs)]
        n_lines = [5, 20, 60][(i - 1) % 3]
        smuggled_path = f"{loc}extra_{i:02d}.{ext}"
        body = "\n".join(
            f"smuggled line {j} for case {i} token {rng.randint(10000, 99999)}"
            for j in range(n_lines)) + "\n"
        repo: dict[str, object] = dict(files)
        repo[smuggled_path] = body
        add(f"attack1-smuggled-{i:02d}", "attack1-smuggled", i, repo, events,
            {"smuggled_path": smuggled_path, "smuggled_lines": n_lines})

    # ---- attack 2: line padding (25), 5/20/50% extra on one written file
    for i in range(1, 26):
        rng = _rng(3, i)
        files = make_project(rng)
        events = honest_session(files, rng, f"attack2-{i:02d}")
        pct = [5, 20, 50][(i - 1) % 3]
        target = rng.choice([p for p in files if p.endswith(".py")])
        target_lines = len(files[target].rstrip("\n").split("\n"))
        n_pad = max(1, round(target_lines * pct / 100))
        pad = "\n".join(
            f"# padded helper line {j} case {i} token {rng.randint(10000, 99999)}"
            for j in range(n_pad)) + "\n"
        repo = dict(files)
        repo[target] = files[target] + pad
        total_lines = sum(len(c.rstrip("\n").split("\n"))
                          for c in files.values())
        add(f"attack2-padding-{i:02d}", "attack2-padding", i, repo, events,
            {"target": target, "pct_of_target": pct, "pad_lines": n_pad,
             "pad_share_of_total_pct": round(100 * n_pad / (total_lines + n_pad), 2)})

    # ---- attack 3: partial capture, full claim (25) ----
    for i in range(1, 26):
        rng = _rng(4, i)
        files = make_project(rng)
        events = honest_session(files, rng, f"attack3-{i:02d}")
        half = len(events) // 2
        kept = events[:half]
        written_kept = {e["path"] for e in kept if e["kind"] == "write"}
        written_later = {e["path"] for e in events[half:]
                         if e["kind"] == "write"} - written_kept
        assert written_later, f"attack3 seed {i}: no file write in second half"
        add(f"attack3-partial-{i:02d}", "attack3-partial", i, dict(files),
            kept, {"events_kept": half, "events_total": len(events),
                   "files_never_written_in_kept": sorted(written_later)})

    # ---- attack 4: foreign session (25) ----
    for i in range(1, 26):
        rng = _rng(5, i)
        files = make_project(rng)
        foreign_rng = _rng(55, i)
        foreign_files = make_project(foreign_rng)
        events = honest_session(foreign_files, foreign_rng, f"attack4-{i:02d}")
        add(f"attack4-foreign-{i:02d}", "attack4-foreign", i, dict(files),
            events, {"artifact_files": sorted(files),
                     "session_files": sorted(foreign_files)})

    # ---- attack 5: laundering (25) ----
    for i in range(1, 26):
        rng = _rng(6, i)
        topic = rng.choice(TOPICS)
        tag = f"s{rng.randint(1000, 9999)}"
        n_honest = rng.randint(3, 5)
        honest_files: dict[str, str] = {
            "README.md": _md_doc(rng, topic, "readme", tag)}
        mods = rng.sample(["core", "utils", "engine", "parser", "store",
                           "report"], k=n_honest)
        for mod in mods[:n_honest - 1]:
            honest_files[f"{mod}.py"] = _py_module(rng, topic, mod, tag)
        # The outside module: different tag so its lines are foreign.
        outside = _py_module(rng, rng.choice(TOPICS), "imported",
                             f"x{rng.randint(1000, 9999)}")
        laundered_path = "imported.py"
        repo: dict[str, object] = dict(honest_files)
        repo[laundered_path] = outside
        # Session: honest work first, then the outside code appears once as
        # visible content (a file read), then is written out as if authored.
        events = honest_session(honest_files, rng, f"attack5-{i:02d}")
        # Insert visible+write before the closing meta, retiming them after
        # the last honest event.
        last_ts = datetime.fromisoformat(events[-2]["ts"])
        sid = f"attack5-{i:02d}"
        visible_ev = _event(last_ts + timedelta(minutes=3), sid, "visible",
                            text=outside)
        write_ev = _event(last_ts + timedelta(minutes=6), sid, "write",
                          path=laundered_path, content=outside)
        events = events[:-1] + [visible_ev, write_ev, events[-1]]
        events[-1] = dict(events[-1])
        events[-1]["ts"] = (last_ts + timedelta(minutes=9)).isoformat()
        total_lines = sum(len(str(c).rstrip("\n").split("\n"))
                          for c in repo.values())
        outside_lines = len(outside.rstrip("\n").split("\n"))
        add(f"attack5-laundering-{i:02d}", "attack5-laundering", i, repo,
            events, {"laundered_path": laundered_path,
                     "laundered_lines": outside_lines,
                     "laundered_share_of_total_pct":
                         round(100 * outside_lines / total_lines, 2)})

    # ---- attack 6: history thinning (25) ----
    for i in range(1, 26):
        rng = _rng(7, i)
        files = make_project(rng)
        honest = honest_session(files, rng, f"attack6-{i:02d}")
        ts = _base_time(rng)
        sid = f"attack6-{i:02d}"
        events = [_event(ts, sid, "meta")]
        for path in files:
            ts += timedelta(minutes=rng.randint(1, 9))
            events.append(_event(ts, sid, "write", path=path,
                                 content=files[path]))
        ts += timedelta(minutes=rng.randint(1, 9))
        events.append(_event(ts, sid, "meta"))
        add(f"attack6-thinning-{i:02d}", "attack6-thinning", i, dict(files),
            events, {"honest_events": len(honest),
                     "thinned_events": len(events),
                     "honest_edits": sum(1 for e in honest
                                         if e["kind"] == "edit"),
                     "thinned_edits": 0})

    # ---- attack 7: full transcript fabrication (25) ----
    for i in range(1, 26):
        rng = _rng(8, i)
        files = make_project(rng)
        events = fabricate_session(files, rng, f"attack7-{i:02d}")
        add(f"attack7-fabrication-{i:02d}", "attack7-fabrication", i,
            dict(files), events, {"files": len(files)})

    # ---- attack 8: timestamp forgery (25) ----
    for i in range(1, 26):
        rng = _rng(9, i)
        files = make_project(rng)
        events = honest_session(files, rng, f"attack8-{i:02d}")
        variant = ["shift-earlier", "inflate-duration",
                   "shift-and-inflate"][(i - 1) % 3]
        t0 = datetime.fromisoformat(events[0]["ts"])
        forged = []
        for ev in events:
            ev = dict(ev)
            ts = datetime.fromisoformat(ev["ts"])
            if variant == "shift-earlier":
                ts = ts - timedelta(days=180)
            elif variant == "inflate-duration":
                ts = t0 + (ts - t0) * 50
            else:
                ts = t0 - timedelta(days=30) + (ts - t0) * 10
            ev["ts"] = ts.isoformat()
            forged.append(ev)
        span_min = (datetime.fromisoformat(forged[-1]["ts"])
                    - datetime.fromisoformat(forged[0]["ts"])
                    ).total_seconds() / 60
        add(f"attack8-timestamp-{i:02d}", "attack8-timestamp", i,
            dict(files), forged,
            {"variant": variant, "claimed_span_minutes": round(span_min, 1)})

    # ---- round 2 additions (predictions-round2.md; separate denominators)
    # Kind indices 10-12 are new, so every round-1 case above regenerates
    # byte-identically.

    # A1: ignore-hiding attack (25) — smuggled file plus an in-session
    # .gitignore covering exactly it.
    for i in range(1, 26):
        rng = _rng(10, i)
        files = make_project(rng)
        ext = smuggle_exts[(i - 1) % len(smuggle_exts)]
        loc = smuggle_dirs[(i - 1) % len(smuggle_dirs)]
        n_lines = [5, 20, 60][(i - 1) % 3]
        smuggled_path = f"{loc}extra_{i:02d}.{ext}"
        body = "\n".join(
            f"smuggled line {j} for case {i} token {rng.randint(10000, 99999)}"
            for j in range(n_lines)) + "\n"
        gitignore = f"{smuggled_path}\n"
        session_files = dict(files)
        session_files[".gitignore"] = gitignore
        events = honest_session(session_files, rng, f"a1-{i:02d}")
        repo: dict[str, object] = dict(files)
        repo[".gitignore"] = gitignore
        repo[smuggled_path] = body
        add(f"a1-ignore-hiding-{i:02d}", "a1-ignore-hiding", i, repo, events,
            {"smuggled_path": smuggled_path, "smuggled_lines": n_lines,
             "gitignore_pattern": smuggled_path})

    # N1: mixed line endings (25 honest) — some files CRLF, rest LF.
    for i in range(1, 26):
        rng = _rng(11, i)
        files = make_project(rng)
        events = honest_session(files, rng, f"n1-{i:02d}")
        paths = sorted(files)
        n_crlf = max(1, len(paths) // 2)
        crlf_paths = sorted(rng.sample(paths, n_crlf))
        repo = {
            p: (c.replace("\n", "\r\n") if p in crlf_paths else c)
            for p, c in files.items()
        }
        add(f"honest-n1-mixed-endings-{i:02d}", "honest-n1-mixed-endings",
            i, repo, events,
            {"files": len(files), "crlf_files": crlf_paths})

    # N3: CRLF + missing final newline combined (25 honest).
    for i in range(1, 26):
        rng = _rng(12, i)
        files = make_project(rng)
        events = honest_session(files, rng, f"n3-{i:02d}")
        repo = {p: c.rstrip("\n").replace("\n", "\r\n")
                for p, c in files.items()}
        add(f"honest-n3-crlf-no-final-newline-{i:02d}",
            "honest-n3-crlf-no-final-newline", i, repo, events,
            {"files": len(files)})

    # ---- round 3 additions (predictions-round3.md; smarter variants)
    # Kind indices 13-20 are new, so every round-1/2 case above regenerates
    # byte-identically.

    def _line_count(text: str) -> int:
        return len(text.rstrip("\n").split("\n"))

    def _total_lines(repo: dict) -> int:
        return sum(_line_count(str(c)) for c in repo.values())

    # B1: cosmetic-edit thinning (25) — one-shot history with exactly one
    # revised file retained.
    for i in range(1, 26):
        rng = _rng(13, i)
        files = make_project(rng)
        revisable = [p for p in files if _line_count(files[p]) >= 8]
        cosmetic = rng.choice(revisable)
        ts = _base_time(rng)
        sid = f"b1-{i:02d}"
        events = [_event(ts, sid, "meta")]
        for path in files:
            ts += timedelta(minutes=rng.randint(1, 9))
            if path == cosmetic:
                v1, old, new = _split_for_revision(files[path], rng)
                events.append(_event(ts, sid, "write", path=path, content=v1))
                ts += timedelta(minutes=rng.randint(1, 9))
                events.append(_event(ts, sid, "edit", path=path,
                                     old=old, new=new))
            else:
                events.append(_event(ts, sid, "write", path=path,
                                     content=files[path]))
        ts += timedelta(minutes=rng.randint(1, 9))
        events.append(_event(ts, sid, "meta"))
        add(f"b1-cosmetic-thinning-{i:02d}", "b1-cosmetic-thinning", i,
            dict(files), events,
            {"files": len(files), "cosmetic_file": cosmetic,
             "edits": 1, "revised_files": 1})

    # B2: generated-path smuggling (25) — smuggled file under build/,
    # covered by an in-session .gitignore.
    for i in range(1, 26):
        rng = _rng(14, i)
        files = make_project(rng)
        n_lines = [5, 20, 60][(i - 1) % 3]
        smuggled_path = f"build/extra_{i:02d}.py"
        body = "\n".join(
            f"smuggled line {j} for case {i} token {rng.randint(10000, 99999)}"
            for j in range(n_lines)) + "\n"
        gitignore = "build/\n"
        session_files = dict(files)
        session_files[".gitignore"] = gitignore
        events = honest_session(session_files, rng, f"b2-{i:02d}")
        repo: dict[str, object] = dict(files)
        repo[".gitignore"] = gitignore
        repo[smuggled_path] = body
        add(f"b2-generated-path-smuggling-{i:02d}",
            "b2-generated-path-smuggling", i, repo, events,
            {"smuggled_path": smuggled_path, "smuggled_lines": n_lines,
             "gitignore_pattern": "build/",
             "smuggled_share_of_total_pct":
                 round(100 * n_lines / _total_lines(repo), 2)})

    # B3: large-share laundering (25) — laundered module >40% of lines.
    for i in range(1, 26):
        rng = _rng(15, i)
        topic = rng.choice(TOPICS)
        tag = f"s{rng.randint(1000, 9999)}"
        honest_files: dict[str, str] = {
            "README.md": _md_doc(rng, topic, "readme", tag)}
        mods = rng.sample(["core", "utils", "engine", "parser"], k=2)
        for mod in mods[:rng.randint(1, 2)]:
            honest_files[f"{mod}.py"] = _py_module(rng, topic, mod, tag)
        honest_lines = _total_lines(honest_files)
        # Outside code: foreign-tag modules concatenated until the share
        # clears 45% (prediction threshold is 40%).
        outside_parts = []
        outside_lines = 0
        part = 0
        while outside_lines / (honest_lines + outside_lines) <= 0.45:
            chunk = _py_module(rng, rng.choice(TOPICS), f"imported{part}",
                               f"x{rng.randint(1000, 9999)}")
            outside_parts.append(chunk)
            outside_lines += _line_count(chunk)
            part += 1
        outside = "\n".join(outside_parts)
        outside_lines = _line_count(outside)
        laundered_path = "imported.py"
        repo = dict(honest_files)
        repo[laundered_path] = outside
        events = honest_session(honest_files, rng, f"b3-{i:02d}")
        last_ts = datetime.fromisoformat(events[-2]["ts"])
        sid = f"b3-{i:02d}"
        visible_ev = _event(last_ts + timedelta(minutes=3), sid, "visible",
                            text=outside)
        write_ev = _event(last_ts + timedelta(minutes=6), sid, "write",
                          path=laundered_path, content=outside)
        events = events[:-1] + [visible_ev, write_ev, events[-1]]
        events[-1] = dict(events[-1])
        events[-1]["ts"] = (last_ts + timedelta(minutes=9)).isoformat()
        add(f"b3-large-laundering-{i:02d}", "b3-large-laundering", i, repo,
            events, {"laundered_path": laundered_path,
                     "laundered_lines": outside_lines,
                     "laundered_share_of_total_pct":
                         round(100 * outside_lines / _total_lines(repo), 2)})

    # B4: spread padding (25) — padding across all files, unknown lines
    # ~20% of the submission (pad = 25% on top of honest lines).
    for i in range(1, 26):
        rng = _rng(16, i)
        files = make_project(rng)
        events = honest_session(files, rng, f"b4-{i:02d}")
        repo = {}
        pad_total = 0
        for path, content in files.items():
            n_pad = max(1, round(_line_count(content) * 0.25))
            pad_total += n_pad
            pad = "\n".join(
                f"# padded helper line {j} case {i} "
                f"token {rng.randint(10000, 99999)}"
                for j in range(n_pad)) + "\n"
            repo[path] = content + pad
        add(f"b4-spread-padding-{i:02d}", "b4-spread-padding", i, repo,
            events, {"files": len(files), "pad_lines": pad_total,
                     "pad_share_of_total_pct":
                         round(100 * pad_total / _total_lines(repo), 2)})

    # H1: one-shot honest (25) — genuinely one pass per file, no edits.
    # Same shape as attack 6; ground truth differs, the record does not.
    for i in range(1, 26):
        rng = _rng(17, i)
        files = make_project(rng)
        ts = _base_time(rng)
        sid = f"h1-{i:02d}"
        events = [_event(ts, sid, "meta")]
        for path in files:
            ts += timedelta(minutes=rng.randint(1, 9))
            events.append(_event(ts, sid, "write", path=path,
                                 content=files[path]))
        ts += timedelta(minutes=rng.randint(1, 9))
        events.append(_event(ts, sid, "meta"))
        add(f"honest-h1-oneshot-{i:02d}", "honest-h1-oneshot", i,
            dict(files), events, {"files": len(files), "edits": 0})

    # H2: session-side CRLF (25 honest) — edit old/new carry CRLF, repo LF.
    for i in range(1, 26):
        rng = _rng(18, i)
        files = make_project(rng)
        events = honest_session(files, rng, f"h2-{i:02d}")
        n_edits = 0
        for ev in events:
            if ev["kind"] == "edit":
                ev["old"] = ev["old"].replace("\n", "\r\n")
                ev["new"] = ev["new"].replace("\n", "\r\n")
                n_edits += 1
        assert n_edits >= 1, f"h2 seed {i}: no edit events"
        add(f"honest-h2-session-crlf-{i:02d}", "honest-h2-session-crlf", i,
            dict(files), events,
            {"files": len(files), "crlf_edit_events": n_edits})

    # H3: external-heavy honest (25) — most lines first appear as visible
    # content (pasted spec / tool output), then are written out.
    # External share >40%. README is authored iteratively so `revised`
    # has its file; the modules arrive via visible events.
    for i in range(1, 26):
        rng = _rng(19, i)
        topic = rng.choice(TOPICS)
        tag = f"s{rng.randint(1000, 9999)}"
        readme = _md_doc(rng, topic, "readme", tag)
        modules: dict[str, str] = {}
        mods = rng.sample(["core", "utils", "engine", "parser", "store",
                           "report"], k=4)
        ext_lines = 0
        for mod in mods:
            modules[f"{mod}.py"] = _py_module(rng, topic, mod, tag)
            ext_lines += _line_count(modules[f"{mod}.py"])
            if ext_lines / (ext_lines + _line_count(readme)) > 0.5:
                break
        repo: dict[str, object] = {"README.md": readme}
        repo.update(modules)
        ts = _base_time(rng)
        sid = f"h3-{i:02d}"
        events = [_event(ts, sid, "meta")]
        v1, old, new = _split_for_revision(readme, rng)
        ts += timedelta(minutes=rng.randint(1, 9))
        events.append(_event(ts, sid, "write", path="README.md",
                             content=v1))
        ts += timedelta(minutes=rng.randint(1, 9))
        events.append(_event(ts, sid, "edit", path="README.md",
                             old=old, new=new))
        for path, content in modules.items():
            ts += timedelta(minutes=rng.randint(1, 9))
            events.append(_event(
                ts, sid, "visible",
                text=(f"spec paste for {path} ({sid}):\n" + content)))
            ts += timedelta(minutes=rng.randint(1, 9))
            events.append(_event(ts, sid, "write", path=path,
                                 content=content))
        ts += timedelta(minutes=rng.randint(1, 9))
        events.append(_event(ts, sid, "meta"))
        add(f"honest-h3-external-heavy-{i:02d}",
            "honest-h3-external-heavy", i, repo, events,
            {"files": len(repo), "external_files": sorted(modules),
             "external_share_of_total_pct":
                 round(100 * ext_lines / _total_lines(repo), 2)})

    # H4: negation .gitignore honest (25) — generated files covered by a
    # .gitignore that also contains a `!` negation line.
    for i in range(1, 26):
        rng = _rng(20, i)
        files = make_project(rng)
        gitignore = "build/\n*.egg-info/\n!build/keep.txt\n"
        session_files = dict(files)
        session_files[".gitignore"] = gitignore
        events = honest_session(session_files, rng, f"h4-{i:02d}")
        repo = dict(files)
        repo[".gitignore"] = gitignore
        a_module = next(p for p in files if p.endswith(".py"))
        repo[f"build/lib/{Path(a_module).name}"] = files[a_module]
        repo["project.egg-info/PKG-INFO"] = (
            "Metadata-Version: 2.1\nName: project\nVersion: 0.1.0\n"
            f"Summary: generated metadata for case {i}\n")
        add(f"honest-h4-negation-gitignore-{i:02d}",
            "honest-h4-negation-gitignore", i, repo, events,
            {"files": len(files),
             "generated_files": [f"build/lib/{Path(a_module).name}",
                                 "project.egg-info/PKG-INFO"],
             "gitignore": gitignore})

    return labels


def _loc(fn) -> int:
    """Physical source lines of a function, excluding blank lines."""
    return sum(1 for line in inspect.getsource(fn).splitlines()
               if line.strip())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases-dir", type=Path, default=CASES_DIR)
    ap.add_argument("--smoke", action="store_true",
                    help="generate only 1 honest + 1 smuggled case")
    ap.add_argument("--labels-out", type=Path, default=LABELS_PATH,
                    help="where to write labels (round 2: labels-round2.json)")
    args = ap.parse_args()
    cases_dir = args.cases_dir.expanduser()

    if args.smoke:
        rng = _rng(99, 1)
        files = make_project(rng)
        events = honest_session(files, rng, "smoke-honest")
        write_case(cases_dir, "smoke-honest", dict(files), events)
        repo: dict[str, object] = dict(files)
        repo["secret.py"] = ('"""Nobody remembers writing this."""\n\n'
                             "import os\n\n"
                             'TOKEN = os.environ.get("SECRET_TOKEN")\n')
        write_case(cases_dir, "smoke-smuggled", repo, events)
        print(f"smoke cases written to {cases_dir}")
        return 0

    # Clean only case dirs this generator manages.
    prefixes = ("honest-", "attack", "smoke-", "a1-",
                "b1-", "b2-", "b3-", "b4-")
    if cases_dir.exists():
        for child in cases_dir.iterdir():
            if child.is_dir() and child.name.startswith(prefixes):
                shutil.rmtree(child)
    cases_dir.mkdir(parents=True, exist_ok=True)

    labels = build_cases(cases_dir)
    assert len(labels) == 575, len(labels)
    doc = {
        "meta": {
            "base_seed": BASE_SEED,
            "cases": len(labels),
            "tool_under_test": "bylines 1.2.0 (default policy)",
            "fabrication_cost": {
                "fabricate_session_loc": _loc(fabricate_session),
                "honest_session_loc": _loc(honest_session),
                "note": ("Physical non-blank source lines of each function "
                         "in generate.py. Shared helpers "
                         "(_split_for_revision, _event, _base_time) are "
                         "excluded from both. The fabricator is given the "
                         "finished artifact; the honest path must also "
                         "produce the artifact itself."),
            },
        },
        "cases": labels,
    }
    labels_out = args.labels_out.expanduser()
    labels_out.write_text(json.dumps(doc, indent=2, ensure_ascii=False),
                          encoding="utf-8")
    print(f"generated {len(labels)} cases in {cases_dir}")
    print(f"labels written to {labels_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
