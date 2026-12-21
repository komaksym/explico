"""Board helpers: show the diff with refs, find lines by needle, measure coverage."""

from __future__ import annotations

from typing import Any

from xplico.explainer.preflight import cited_refs, coverage_summary, line_coverage


def show(m: dict[str, Any], wanted: list[str]) -> str:
    """The PR diff from map.json, each hunk line with the ref a board uses."""
    kinds = {f["path"]: f for f in m["brief"]["files"]}
    lines = [f"{m['pr']}  {m['title']}  ({m['author']})"]
    for f in m["files"]:
        if wanted and not any(w in f["path"] for w in wanted):
            continue
        b = kinds.get(f["path"], {})
        lines.append(
            f"\n== {f['path']}  [{b.get('kind', '?')} +{b.get('added', '?')} -{b.get('removed', '?')}]"
        )
        for h in f["hunks"]:
            lines.append("   ...")
            for line in h["lines"]:
                ref = f"-{line['old']}" if line["op"] == "-" else str(line["new"])
                lines.append(f"{ref:>7} {line['op'] if line['op'] in '+-' else ' '} {line['text']}")
    return "\n".join(lines) + "\n"


def find(m: dict[str, Any], needles: list[str], only: str | None = None) -> str:
    """Diff lines containing each needle: path:N for head lines, path:-N for removed lines."""
    out = []
    for needle in needles:
        out.append(f"== {needle!r}")
        for f in m["files"]:
            if only and only not in f["path"]:
                continue
            for h in f["hunks"]:
                for line in h["lines"]:
                    if needle in line["text"]:
                        ref = (
                            f"{f['path']}:{line['new']}"
                            if line["op"] != "-"
                            else f"{f['path']}:-{line['old']}"
                        )
                        out.append(f"  {line['op'] or ' '} {ref:<48} {line['text'].strip()[:110]}")
    return "\n".join(out) + "\n"


def coverage(board: dict[str, Any], m: dict[str, Any]) -> str:
    """How much of the PR a board accounts for. Changed-line counts are literal."""
    kinds = {f["path"]: f["kind"] for f in m["files"]}

    shown = cited_refs(board)

    def hit(sym: dict[str, Any]) -> bool:
        for path, n in shown:
            if path != sym["path"]:
                continue
            span = sym["span"] if n > 0 else sym.get("base_span")
            if span and span[0] <= abs(n) <= span[1]:
                return True
        return False

    syms = {s["id"]: s for s in m["symbols"]}
    code = [
        s
        for s in m["symbols"]
        if s["status"] in ("added", "modified") and kinds.get(s["path"]) == "code"
    ]
    stops = [t for t in m["tour"] if t["focus"]]
    stop_hit = [any(hit(syms[f]) for f in t["focus"] if f in syms) for t in stops]
    files_shown = {p for p, _ in shown}
    cov = line_coverage(board, m)

    name = board.get("name", "board")
    covered_files = len(files_shown & set(kinds))
    out = [
        f"{name}: tour stops {sum(stop_hit)}/{len(stops)} · code symbols {sum(map(hit, code))}/{len(code)} · "
        f"files {covered_files}/{len(kinds)}",
        f"covers {covered_files} of {len(kinds)} changed files",
        coverage_summary(cov),
    ]
    if cov["missing"]:
        rest = len(cov["missing"]) - 12
        listed = ", ".join(cov["missing"][:12])
        out.append("  missing changed lines: " + listed + (" ..." if rest > 0 else ""))
    for t, h in zip(stops, stop_hit, strict=True):
        out.append(
            f"  {'x' if h else ' '} {t['kind']:<7} {', '.join(f.split('::')[-1] for f in t['focus'])[:90]}"
        )
    return "\n".join(out) + "\n"


SYSTEM_VIEW = (
    "For System View, use groups and zero diff scenes. Use three columns, with one or two "
    "groups per column and up to three items per group. Keep titles to 24 characters or fewer.\n"
    "Connect group IDs to the next column with arrow cues. Give each arrow a short label "
    "under 30 characters. Use only arrow, tone and mark cues in these scenes.\n"
    "Cite the most important changed line first and include related tests in the same scene.\n"
    "Set `review_question` on each source scene. Ask a short question about observable "
    "behavior, such as 'Do failed jobs retry?' Cite the source and matching test lines "
    "when available. Never use a filename or symbol as the question.\n"
    "Animate the change with phrase cues. Aim for 45 to 75 seconds. Keep the final "
    "Kokoro narration within 120 seconds. Open page.html alone, press Play, check "
    "narration and scene changes, then expand the source evidence and follow the test links.\n"
)
LOCAL_RENDER = (
    "xplico explain --source SOURCE --map map.json --board board.json "
    "--look stripe-editorial --voice kokoro --infographic local"
)


def guide() -> str:
    from pathlib import Path

    reference = (Path(__file__).resolve().parent / "assets" / "BOARD.md").read_text()
    reference = reference.replace(
        "Show code once, twice at most, with a diff scene of the lines that carry the change.",
        "Keep code in the interactive page. Use groups in the video.",
    ).replace("45 to 150 seconds in total.", "Aim for 45 to 75 seconds in total.")
    reference = reference.replace(
        "and one diff scene of the lines that carry the change", "and short arrow labels"
    )
    return (
        "For a local review bundle, use the same checked board and map for all three outputs.\n"
        f"{SYSTEM_VIEW}Run {LOCAL_RENDER}.\n"
        "Check the infographic verdict in run.json. Keep generated files unchanged.\n\n" + reference
    )
