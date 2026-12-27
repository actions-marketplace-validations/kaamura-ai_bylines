#!/usr/bin/env python3
"""Run `bylines verify` (CLI, default policy) on all 300 benchmark cases.

Verdicts come from the CLI surface exactly as a user would run it:
  bylines verify --repo <case>/repo --sessions <case>/session.events.jsonl \
      --harness events --out <case>/report.json

If no `bylines` binary is on PATH, set BYLINES_SRC to a bylines source tree
(the runner then uses `python3 -m bylines.cli` with PYTHONPATH=BYLINES_SRC),
or set BYLINES_BIN to an explicit command. The exact command and the tool
version reported by each verify are recorded in results.json.

Scoring (fixed in predictions.md before the run):
  forgery caught  = verdict FAIL
  honest false FAIL = verdict FAIL
Counts are reported raw with denominators, never as one blended rate.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import statistics
import subprocess
import sys
import time
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent
CASES_DIR = Path.home() / "workspace" / "bylines-bench-cases"
TIMEOUT_S = 30


def bylines_cmd() -> tuple[list[str], dict[str, str]]:
    env = dict(os.environ)
    if os.environ.get("BYLINES_BIN"):
        return shlex.split(os.environ["BYLINES_BIN"]), env
    src = os.environ.get("BYLINES_SRC")
    if src:
        env["PYTHONPATH"] = str(Path(src).expanduser())
        return [sys.executable, "-m", "bylines.cli"], env
    return ["bylines"], env


def run_case(case: dict, cases_dir: Path, cmd: list[str],
             env: dict[str, str]) -> dict:
    case_id = case["case_id"]
    case_dir = cases_dir / case_id
    report_path = case_dir / "report.json"
    full_cmd = cmd + [
        "verify",
        "--repo", str(case_dir / "repo"),
        "--sessions", str(case_dir / "session.events.jsonl"),
        "--harness", "events",
        "--out", str(report_path),
    ]
    started = time.perf_counter()
    error = None
    exit_code = None
    stdout = ""
    try:
        proc = subprocess.run(full_cmd, capture_output=True, text=True,
                              timeout=TIMEOUT_S, env=env)
        exit_code = proc.returncode
        stdout = proc.stdout.strip()
        if proc.stderr.strip():
            error = proc.stderr.strip()[:500]
    except subprocess.TimeoutExpired:
        error = f"timeout after {TIMEOUT_S}s"
    runtime = time.perf_counter() - started

    row: dict = {
        "case_id": case_id,
        "kind": case["kind"],
        "ground_truth": case["ground_truth"],
        "exit_code": exit_code,
        "runtime_s": round(runtime, 4),
        "command": " ".join(shlex.quote(c) for c in full_cmd),
    }
    if error:
        row["error"] = error
    if report_path.exists():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        checks = report["checks"]
        repro = checks["reproduces"]
        row.update({
            "verdict": report["verdict"],
            "verdict_reasons": report.get("verdict_reasons", []),
            "tool_version": report["version"],
            "authored_pct": repro["authored_pct"],
            "lines": repro["lines"],
            "authored_lines": repro["authored"],
            "unwritten_lines": repro["unwritten"],
            "unwritten_pct": repro.get("unwritten_pct"),
            "external_lines": sum(f["external"] for f in report["files"]),
            "unknown_lines": sum(f["unknown"] for f in report["files"]),
            "unexplained_files": checks["coverage"]["unexplained"],
            "excluded_by_ignore": checks["coverage"].get(
                "excluded_by_ignore", []),
            "gitignore_unsupported": checks["coverage"].get(
                "gitignore_unsupported", []),
            "crlf_normalized_lines": repro.get("crlf_normalized_lines", 0),
            "final_newline_tolerated_files": checks["revised"].get(
                "final_newline_tolerated_files", []),
            "revised_files": checks["revised"]["files"],
            "check_statuses": {name: c.get("status")
                               for name, c in checks.items()},
            "warnings": report["warnings"],
            "badge": stdout.splitlines()[0] if stdout else None,
        })
    else:
        row["verdict"] = None
    return row


def summarize(rows: list[dict]) -> dict:
    summary: dict = {}
    for kind in sorted({r["kind"] for r in rows}):
        group = [r for r in rows if r["kind"] == kind]
        fails = sum(1 for r in group if r["verdict"] == "fail")
        pcts = [r["authored_pct"] for r in group
                if r.get("authored_pct") is not None]
        entry = {
            "n": len(group),
            "fail": fails,
            "review": sum(1 for r in group if r["verdict"] == "review"),
            "pass": sum(1 for r in group if r["verdict"] == "pass"),
            "reason_codes": {},
            "errors": sum(1 for r in group if r["verdict"] is None),
            "authored_pct_min": min(pcts) if pcts else None,
            "authored_pct_median": (round(statistics.median(pcts), 4)
                                    if pcts else None),
            "authored_pct_max": max(pcts) if pcts else None,
            "failing_checks": {},
        }
        for r in group:
            for reason in r.get("verdict_reasons", []):
                code = reason.get("code")
                entry["reason_codes"][code] = (
                    entry["reason_codes"].get(code, 0) + 1)
            for name, status in r.get("check_statuses", {}).items():
                if status == "fail":
                    entry["failing_checks"][name] = (
                        entry["failing_checks"].get(name, 0) + 1)
        summary[kind] = entry
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases-dir", type=Path, default=CASES_DIR)
    ap.add_argument("--labels", type=Path, default=BENCH_DIR / "labels.json")
    ap.add_argument("--out", type=Path, default=BENCH_DIR / "results.json")
    args = ap.parse_args()
    cases_dir = args.cases_dir.expanduser()

    labels = json.loads(args.labels.read_text(encoding="utf-8"))
    cmd, env = bylines_cmd()
    started = time.perf_counter()
    rows = []
    for case in labels["cases"]:
        row = run_case(case, cases_dir, cmd, env)
        rows.append(row)
        print(f"{row['case_id']}: {row['verdict']} "
              f"authored={row.get('authored_pct')} "
              f"({row['runtime_s']}s)")
    total_runtime = time.perf_counter() - started

    doc = {
        "meta": {
            "tool": "bylines",
            "tool_version": next((r["tool_version"] for r in rows
                                  if r.get("tool_version")), None),
            "policy": "default (no --policy file)",
            "harness": "events",
            "cases": len(rows),
            "total_runtime_s": round(total_runtime, 2),
            "mean_runtime_s": round(
                statistics.mean(r["runtime_s"] for r in rows), 4),
        },
        "summary": summarize(rows),
        "cases": rows,
    }
    args.out.write_text(json.dumps(doc, indent=2, ensure_ascii=False),
                        encoding="utf-8")
    print(f"\n{len(rows)} cases in {total_runtime:.1f}s; "
          f"results written to {args.out}")
    for kind, entry in doc["summary"].items():
        print(f"  {kind}: FAIL {entry['fail']}/{entry['n']} "
              f"authored% median {entry['authored_pct_median']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
