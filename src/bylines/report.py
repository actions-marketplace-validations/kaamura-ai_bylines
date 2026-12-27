"""Human-readable Markdown rendering of a report.json."""

from __future__ import annotations


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def badge_line(report: dict) -> str:
    checks = report["checks"]
    repro = checks.get("reproduces", {})
    parts = [f"authored {_pct(repro.get('authored_pct', 0.0))}"]
    if checks.get("in_window", {}).get("status") == "pass":
        parts.append("in-window")
    revised = checks.get("revised", {}).get("files", [])
    if revised:
        parts.append(f"revised x{len(revised)}")
    verdict = {"pass": "verified", "review": "REVIEW"}.get(
        report["verdict"], "FAILED")
    return f"bylines: {verdict} — " + ", ".join(parts)


def render_md(report: dict) -> str:
    checks = report["checks"]
    lines: list[str] = []
    lines.append("# bylines verification report")
    lines.append("")
    lines.append(f"**Verdict: {report['verdict'].upper()}**")
    lines.append("")
    lines.append(f"`{badge_line(report)}`")
    lines.append("")
    lines.append(f"- Repo: `{report['repo']['path']}`"
                 + (f" @ `{report['repo']['commit']}`"
                    if report["repo"].get("commit") else ""))
    inp = report["inputs"]
    lines.append(f"- Sessions: {len(inp['sessions'])} file(s), "
                 f"{inp['events_total']} events, "
                 f"{inp.get('ts_min') or '?'} .. {inp.get('ts_max') or '?'}")
    lines.append(f"- Harness: {inp['harness']}"
                 + (f" (anchor: `{inp['anchor']}`)" if inp.get("anchor") else ""))
    lines.append("")
    reasons = report.get("verdict_reasons") or []
    if reasons:
        lines.append("## Why this verdict")
        lines.append("")
        for reason in reasons[:3]:
            lines.append(f"- **{reason['severity'].upper()}"
                         f"[{reason['code']}]** {reason['message']}")
            for item in reason.get("items", [])[:5]:
                where = item.get("path") or ""
                if item.get("line"):
                    where += f":{item['line']}"
                text = item.get("text") or ""
                lines.append(f"  - `{where}`"
                             + (f" {text}" if text else ""))
            if reason.get("more"):
                lines.append(f"  - ... and {reason['more']} more")
        if len(reasons) > 3:
            lines.append(f"- ... and {len(reasons) - 3} more reason(s) "
                         "in report.json")
        lines.append("")
    lines.append("## Checks")
    lines.append("")
    lines.append("| check | status | detail |")
    lines.append("|---|---|---|")
    for name, chk in checks.items():
        detail = ""
        if name == "reproduces":
            detail = (f"authored {_pct(chk.get('authored_pct', 0))} "
                      f"(min {_pct(chk.get('authored_min', 0))}), "
                      f"unwritten {_pct(chk.get('unwritten_pct', 0))} "
                      f"(max {_pct(chk.get('unwritten_max', 0))})")
            if chk.get("crlf_normalized_lines"):
                detail += (f", {chk['crlf_normalized_lines']} CRLF line(s) "
                           "normalized")
        elif name == "in_window":
            detail = (f"{chk.get('violations', 0)} violation(s) / "
                      f"{chk.get('events', 0)} events"
                      if chk.get("status") != "skipped" else "no window in policy")
        elif name == "revised":
            detail = f"{len(chk.get('files', []))} file(s) revised"
            if chk.get("written_files"):
                detail += (f" of {chk['written_files']} written "
                           f"({chk.get('revised_ratio', 0) * 100:.0f}%)")
            if chk.get("final_newline_tolerated_files"):
                detail += (f", final-newline difference tolerated in "
                           f"{len(chk['final_newline_tolerated_files'])} "
                           "file(s)")
        elif name == "coverage":
            detail = f"{len(chk.get('unexplained', []))} unexplained file(s)"
            if chk.get("excluded_by_ignore"):
                detail += (f", {len(chk['excluded_by_ignore'])} excluded "
                           "by .gitignore (named in report.json)")
            if chk.get("gitignore_unsupported"):
                detail += (f", {len(chk['gitignore_unsupported'])} "
                           "unsupported .gitignore line(s) (excluded "
                           "nothing)")
        elif name == "chain":
            detail = chk.get("note", "")
        lines.append(f"| {name} | {chk.get('status')} | {detail} |")
    lines.append("")
    lines.append("## Files (counted)")
    lines.append("")
    lines.append("| file | lines | authored | external | unknown | replay | ops |")
    lines.append("|---|---:|---:|---:|---:|---|---:|")
    rows = sorted(report.get("files", []), key=lambda r: -r["lines"])
    for r in rows[:50]:
        lines.append(f"| {r['path']} | {r['lines']} | {r['authored']} | "
                     f"{r['external']} | {r['unknown']} | {r['replay_match']} | "
                     f"{r['ops']} |")
    if len(rows) > 50:
        lines.append(f"| ... | {len(rows) - 50} more files | | | | | |")
    lines.append("")
    lines.append("## What this proves — and what it does not")
    lines.append("")
    lines.append("This report proves internal consistency: the supplied "
                 "transcripts reproduce the supplied artifact under the "
                 "supplied policy, and anyone can re-run the verification to "
                 "get the same verdict. It does not prove the transcripts are "
                 "authentic, that a human was present, or that timestamps are "
                 "true. Forgery is possible — it is just no longer free.")
    lines.append("")
    return "\n".join(lines)
