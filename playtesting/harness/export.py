"""Render the repository's Markdown evidence from the public dashboard reports."""
import argparse
from collections import Counter
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ASSETS = BASE.parent / "server/dashboard/public/playtesting"


def links(report, shots, prefix):
    directory = f"{prefix}server/dashboard/public/playtesting/{report['id']}"
    for shot in shots:
        caption = report["captures"][shot]
        yield f"- [{caption}]({directory}/{shot}.png)"


def ledger(report):
    findings = report["issues"]
    counts = Counter(issue["severity"] for issue in findings)
    yield "# Open playtest findings\n"
    yield f"{report['dateLabel']} · ROM {report['version']} · `{report['commit']}`\n"
    yield " · ".join(f"**P{i}** {counts[f'P{i}']}" for i in range(4)) + "\n"
    yield "P0 covers data loss or blocked play, P1 a major failure, P2 gameplay or usability and P3 polish. These are observations on the tested build. None was fixed during playtesting.\n"
    for issue in findings:
        yield f"- [{issue['severity']} · {issue['id']}](#{issue['id'].lower()}) {issue['title']}"
    for issue in findings:
        yield f"\n## {issue['id']}\n"
        yield f"**{issue['severity']} · {issue['title']}**\n"
        yield f"- Build `{report['commit']}`"
        for field in ["system", "hero", "zone", "frequency"]:
            yield f"- **{field.title()}** {issue[field]}"
        yield "\n### Reproduce\n"
        for i, step in enumerate(issue["steps"], 1):
            yield f"{i}. {step}"
        for field, label in [("expected", "Expected"), ("actual", "Observed"),
                             ("cause", "Likely cause"), ("fix", "Recommendation")]:
            yield f"\n**{label}** {issue[field]}"
        yield "\n### Evidence\n"
        yield from links(report, issue["shots"], "../")
        yield f"\n```text\n{issue['log']}\n```"


def session_notes(report, session, categories):
    yield f"# {session['title']}\n"
    yield f"{session['actor']} · {session.get('date', report['date'])} · ROM {report['version']} · `{report['commit']}`\n"
    yield session["note"] + "\n"
    yield "| Category | /10 | Reason |"
    yield "| --- | ---: | --- |"
    for name, (score, reason) in zip(categories, session["scores"], strict=True):
        value = "N/A" if score is None else str(score)
        yield f"| {name} | {value} | {reason.replace('|', '&#124;')} |"
    yield "\n## Captures\n"
    yield from links(report, [session["shot"], *session.get("more", [])], "../../")
    yield "\n[All sessions](README.md) · [Findings](../BUGS.md) · [Coverage](../COVERAGE.md)"


def sessions_index(reports):
    yield "# Play sessions\n"
    yield "These scorecards cover actual emulator play. HTTP measurements appear separately in [coverage](../COVERAGE.md). Each score is out of ten. N/A indicates unavailable or untested evidence."
    for report in reports:
        yield f"\n## {report['dateLabel']} · {report['title']}\n"
        yield f"ROM {report['version']} · `{report['commit']}`\n"
        for followup in (False, True):
            rows = [s for s in report["sessions"] if bool(s.get("followup")) == followup]
            if followup and rows:
                yield "\n### Follow-up outside the opening route\n"
            for s in rows:
                yield f"- [{s['title']}]({report['id']}-{s['id']}.md) · {s['actor']}"


def pages(data):
    reports = data["reports"]
    yield BASE / "BUGS.md", ledger(reports[0])
    yield BASE / "sessions/README.md", sessions_index(reports)
    for report in reports:
        for session in report["sessions"]:
            path = BASE / "sessions" / f"{report['id']}-{session['id']}.md"
            yield path, session_notes(report, session, data["categories"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail on stale Markdown without writing")
    args = parser.parse_args()
    mismatched = []
    for path, lines in pages(json.loads((ASSETS / "reports.json").read_text())):
        contents = "\n".join(lines) + "\n"
        if path.is_file() and path.read_text() == contents:
            continue
        if args.check:
            mismatched.append(str(path.relative_to(BASE)))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(contents)
    if mismatched:
        raise SystemExit("Run playtesting/harness/export.py to refresh " + ", ".join(mismatched))


if __name__ == "__main__":
    main()
