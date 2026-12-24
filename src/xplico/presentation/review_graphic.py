"""Draw a local editorial review poster from the checked board and PR map."""

from __future__ import annotations

import html
import re
from itertools import pairwise
from pathlib import Path
from typing import Any

from xplico.explainer.review import Review, Stop
from xplico.fonts import FONT_WAIT_JS, font_face_css, font_license_notice
from xplico.presentation import card
from xplico.presentation.infographic import BriefLine, InfographicBrief, Relation
from xplico.styles import STRIPE_EDITORIAL as _S

DISCLOSURE = "Generated locally by Xplico"

_Prompt = tuple[str, str, int | None, tuple[tuple[str, int], ...]]

_GLYPHS = (
    '<svg viewBox="0 0 64 64" aria-hidden="true"><g fill="none" stroke="currentColor" '
    'stroke-width="3" stroke-linecap="round"><path d="M9 16h23M9 32h23M9 48h23"/>'
    '<circle cx="47" cy="32" r="8"/><path d="M32 16l7 9M32 48l7-9"/></g></svg>',
    '<svg viewBox="0 0 64 64" aria-hidden="true"><g fill="none" stroke="currentColor" '
    'stroke-width="3"><rect x="8" y="14" width="30" height="36" rx="7"/>'
    '<rect x="26" y="14" width="30" height="36" rx="7"/><path d="M20 26h30M20 38h30"/></g></svg>',
    '<svg viewBox="0 0 64 64" aria-hidden="true"><g fill="none" stroke="currentColor" '
    'stroke-width="3"><rect x="8" y="8" width="20" height="20" rx="5"/>'
    '<rect x="36" y="8" width="20" height="20" rx="5"/><rect x="8" y="36" width="20" '
    'height="20" rx="5"/><rect x="36" y="36" width="20" height="20" rx="5"/>'
    '<path d="M28 18h8M18 28v8M46 28v8M28 46h8"/></g></svg>',
)


def _comparison(nodes: list[dict[str, Any]]) -> bool:
    """True when the first two groups are a before/after comparison, not a step chain."""

    if len(nodes) < 2:
        return False

    def named(group: dict[str, Any], word: str) -> bool:
        text = f"{group.get('id', '')} {group.get('title', '')}"
        return re.search(rf"\b{word}\b", text, re.IGNORECASE) is not None

    if named(nodes[0], "before") and named(nodes[1], "after"):
        return True
    return nodes[0].get("tone") == "problem" and nodes[1].get("tone") == "change"


def _example(board: dict[str, Any]) -> tuple[list[dict[str, Any]], tuple[Relation, ...]]:
    scenes = [s for s in board["scenes"] if s.get("groups")]
    if not scenes:
        return [], ()
    scene = next(
        (s for s in scenes if s["groups"][0].get("sub", "").lower().startswith("after ")),
        scenes[0],
    )
    groups = {g["id"]: g for g in scene["groups"]}
    owners = {item["id"]: g["id"] for g in groups.values() for item in g.get("items", [])}
    path: list[str] = []
    for cue in scene.get("cues", []):
        if cue.get("do") not in ("arrow", "fly"):
            continue
        a, b = (owners.get(cue[k], cue[k]) for k in ("from", "to"))
        if a not in groups or b not in groups or a == b or b in path:
            continue
        if not path:
            path.append(a)
        if path[-1] == a:
            path.append(b)
        if len(path) == 3:
            break
    if not path:
        return list(groups.values())[:3], ()
    nodes = [groups[key] for key in path]
    links: tuple[Relation, ...]
    if _comparison(nodes):
        # A before/after pair is compared across a divider; a trailing proof
        # strip is not the next sequential step.
        links = (Relation(nodes[0]["title"], nodes[1]["title"], "flow"),)
    else:
        links = tuple(Relation(a["title"], b["title"], "flow") for a, b in pairwise(nodes))
    return nodes, links


def _delta(file: dict[str, Any], op: str) -> int:
    value = file.get("added" if op == "+" else "removed")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return sum(
        1
        for hunk in file.get("hunks", [])
        if isinstance(hunk, dict)
        for row in hunk.get("lines", [])
        if isinstance(row, dict) and row.get("op") == op and str(row.get("text", "")).strip()
    )


def _stats_line(m: dict[str, Any]) -> str:
    raw = m.get("files", [])
    if not isinstance(raw, list):
        return ""
    files = [file for file in raw if isinstance(file, dict)]
    if not files:
        return ""
    count = len(files)
    added = sum(_delta(file, "+") for file in files)
    removed = sum(_delta(file, "-") for file in files)
    return (
        f"{count} changed {'file' if count == 1 else 'files'} · "
        f"{added} {'line' if added == 1 else 'lines'} added · "
        f"{removed} {'line' if removed == 1 else 'lines'} removed"
    )


def _changed_refs(m: dict[str, Any]) -> set[tuple[str, int]]:
    changed: set[tuple[str, int]] = set()
    for file in m.get("files", []):
        if not isinstance(file, dict) or not isinstance(file.get("path"), str):
            continue
        for hunk in file.get("hunks", []):
            if not isinstance(hunk, dict):
                continue
            for row in hunk.get("lines", []):
                if not isinstance(row, dict) or row.get("op") not in ("+", "-"):
                    continue
                if not str(row.get("text", "")).strip():
                    continue
                value = row.get("old") if row["op"] == "-" else row.get("new")
                if isinstance(value, int) and not isinstance(value, bool):
                    changed.add((file["path"], -value if row["op"] == "-" else value))
    return changed


def _ref(value: Any) -> tuple[str, int] | None:
    if not isinstance(value, str) or ":" not in value:
        return None
    path, _, number = value.rpartition(":")
    try:
        line = int(number)
    except ValueError:
        return None
    return (path, line) if path else None


def _scene_refs(scene: dict[str, Any]) -> list[tuple[str, int]]:
    refs: list[tuple[str, int]] = []

    def add(value: Any) -> None:
        found = _ref(value)
        if found is not None and found not in refs:
            refs.append(found)

    cites = scene.get("cite", [])
    if isinstance(cites, list):
        for cite in cites:
            if isinstance(cite, dict):
                add(cite.get("line"))
    items = scene.get("items", [])
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict):
                add(item.get("cite"))
    if scene.get("type") == "diff" and isinstance(scene.get("file"), str):
        rows = scene.get("rows") or []
        if isinstance(rows, list) and rows:
            for row in rows:
                if isinstance(row, dict) and "text" in row and "ref" in row:
                    add(f"{scene['file']}:{row['ref']}")
        else:
            for row in scene.get("lines", []) or []:
                value = row.get("ref") if isinstance(row, dict) else row
                if value is not None:
                    add(f"{scene['file']}:{value}")
    return refs


def _scene_evidence(
    scene: dict[str, Any],
    changed: set[tuple[str, int]],
    kinds: dict[str, str],
    stop: Stop | None,
) -> tuple[str, int] | None:
    refs = _scene_refs(scene)
    if stop is not None and stop.path not in {path for path, _ in refs}:
        return (stop.path, stop.line)
    changed_refs = [ref for ref in refs if ref in changed]
    candidates = (
        changed_refs
        if scene.get("type") == "list"
        else [ref for ref in changed_refs if kinds.get(ref[0]) != "test"] or changed_refs
    )
    if candidates:
        return candidates[0]
    if stop is not None:
        return (stop.path, stop.line)
    return None


def _question(scene: dict[str, Any], index: int, path: str) -> str:
    raw = scene.get("review_question")
    question = raw.strip() if isinstance(raw, str) else ""
    if (
        not question.endswith("?")
        or len(question.split()) < 3
        or question.lower().startswith(("verify ", "trace ", "inspect "))
    ):
        raise ValueError(
            f"Scene {index + 1} needs a review_question about observable behavior "
            f"for {path}, such as 'Do failed jobs retry?'"
        )
    return question


def _display_path(path: str, files: list[dict[str, Any]]) -> str:
    parts = [part for part in path.split("/") if part]
    if not parts:
        return path
    all_paths = [str(item.get("path", "")) for item in files]
    for depth in range(1, len(parts) + 1):
        suffix = "/".join(parts[-depth:])
        matches = [other for other in all_paths if other == suffix or other.endswith("/" + suffix)]
        if len(matches) <= 1:
            return suffix
    return path


def _evidence_text(
    path: str, line: int | None, tests: tuple[tuple[str, int], ...], files: list[dict[str, Any]]
) -> str:
    if line is None:
        return path
    text = f"{_display_path(path, files)}:{abs(line)}"
    if line < 0:
        text = "base " + text
    if tests:
        test, test_line = tests[0]
        text += f"  with  {_display_path(test, files)}:{test_line}"
    return text


def brief(m: dict[str, Any], board: dict[str, Any], review: Review) -> InfographicBrief:
    title = card.headline(m, board).replace("`", "")
    lines = [BriefLine("headline", title)]
    stats = _stats_line(m)
    if stats:
        lines.append(BriefLine("subtitle", stats))
    groups, links = _example(board)
    comparison = _comparison(groups)
    if groups:
        legend = (
            "Before and after"
            if comparison
            else ("One path through the change" if links else "What changes")
        )
        lines.append(BriefLine("legend", legend))
        for group in groups:
            lines.append(BriefLine("node", group["title"]))
            detail = group["sub"]
            items = group.get("items", [])
            if (
                group is groups[0]
                and len(items) == 1
                and items[0].get("text")
                and items[0].get("ground") == items[0].get("text")
            ):
                detail = items[0]["text"]
            lines.append(BriefLine("item", detail))
    lines.append(BriefLine("label", "Where to review"))

    raw_files = m.get("files", [])
    files = (
        [file for file in raw_files if isinstance(file, dict)]
        if isinstance(raw_files, list)
        else []
    )
    kinds = {str(file.get("path", "")): str(file.get("kind", "")) for file in files}
    changed = _changed_refs(m)
    scenes = board.get("scenes", [])
    if not isinstance(scenes, list):
        scenes = []
    stops = {stop.scene: stop for stop in review.stops}

    questions: list[_Prompt] = []
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict) or "review_question" not in scene:
            continue
        stop = stops.get(index)
        evidence = _scene_evidence(scene, changed, kinds, stop)
        if evidence is None:
            continue
        path, line = evidence
        tests = stop.tests if stop is not None and stop.path == path and stop.line == line else ()
        question = _question(scene, index, path)
        questions.append((question, path, line, tests))

    entries: list[_Prompt] = list(questions[:3])
    for action, evidence_path, evidence_line, evidence_tests in entries:
        lines.extend(
            (
                BriefLine("panel", action),
                BriefLine(
                    "row", _evidence_text(evidence_path, evidence_line, evidence_tests, files)
                ),
            )
        )
    if not entries:
        lines.append(BriefLine("chip", "No changed source lines cited"))
    lines.extend((BriefLine("footer", review.coverage), BriefLine("note", DISCLOSURE)))
    layout = "binary-comparison" if comparison else "structural-breakdown"
    return InfographicBrief(title, tuple(lines), links, mode="review", layout=layout)


def _evidence(text: str) -> str:
    return html.escape(" ".join(text.split()))


_DIGITS = re.compile(r"\d+")


def _numbers(text: str) -> str:
    return _DIGITS.sub(r'<span class="num">\g<0></span>', text)


def _pct(part: int, total: int) -> str:
    return "0.0%" if total <= 0 else f"{part * 100 / total:.1f}%"


def _stats_html(escaped: str) -> str:
    pieces: list[str] = []
    for segment in escaped.split(" · "):
        low = segment.lower()
        role = "add" if "added" in low else "del" if "removed" in low else "files"
        pieces.append(f'<span class="stat {role}">{_numbers(segment)}</span>')
    return '<p class="stats">' + ' <span class="sep">·</span> '.join(pieces) + "</p>"


def _connector(arrow: bool) -> str:
    kind = "connector arrow" if arrow else "connector plain"
    return f'<div class="{kind}" aria-hidden="true"><i></i></div>'


def render_html(info: InfographicBrief) -> str:
    """The Stripe Editorial poster source for one review infographic."""

    def labels(role: str) -> list[str]:
        return [html.escape(line.text) for line in info.lines if line.role == role]

    def single(role: str) -> str:
        return labels(role)[0]

    subtitles = labels("subtitle")
    subtitle_raw = subtitles[0] if subtitles else ""
    stats_html = _stats_html(subtitle_raw) if subtitle_raw else ""

    ratio_html = ""
    match_added = re.search(r"(\d+)\s+lines?\s+added", subtitle_raw)
    match_removed = re.search(r"(\d+)\s+lines?\s+removed", subtitle_raw)
    if match_added and match_removed:
        added, removed = int(match_added.group(1)), int(match_removed.group(1))
        total = added + removed
        if total > 0:
            ratio_html = (
                '<div class="ratio" aria-hidden="true">'
                f'<i class="add" style="width:{_pct(added, total)}"></i>'
                f'<i class="del" style="width:{_pct(removed, total)}"></i>'
                "</div>"
            )

    nodes = labels("node")
    raw_nodes = [line.text for line in info.lines if line.role == "node"]
    items = labels("item")
    relations = {(r.source, r.target) for r in info.relations}
    comparison = info.layout == "binary-comparison" and len(nodes) >= 2

    def layer(index: int, name: str, detail: str, extra: str = "") -> str:
        tone = "tone-blue" if index % 2 == 0 else "tone-violet"
        style = " literal" if "=" in detail else ""
        glyph = _GLYPHS[index % len(_GLYPHS)]
        return (
            f'<article class="layer {tone}{extra}"><div class="layer-copy">'
            f'<strong>{name}</strong><p class="detail{style}">{detail}</p></div>'
            f"{glyph}</article>"
        )

    structure_html = ""
    if nodes:
        if comparison:
            linked = (raw_nodes[0], raw_nodes[1]) in relations
            mark = (
                '<div class="compare-mark arrow" aria-hidden="true"><i></i></div>'
                if linked
                else '<div class="compare-mark" aria-hidden="true"></div>'
            )
            pair = (
                layer(0, nodes[0], items[0], " compare-card")
                + mark
                + layer(1, nodes[1], items[1], " compare-card")
            )
            strips = "".join(
                layer(index, name, detail, " compare-strip")
                for index, (name, detail) in enumerate(
                    zip(nodes[2:], items[2:], strict=True), start=2
                )
            )
            structure_html = (
                '<section class="structure compare">'
                f'<h2 class="legend">{single("legend")}</h2>'
                f'<div class="compare n{len(nodes)}">'
                f'<div class="compare-pair">{pair}</div>{strips}</div></section>'
            )
        else:
            layers: list[str] = []
            for index, (name, detail) in enumerate(zip(nodes, items, strict=True)):
                layers.append(layer(index, name, detail))
                if index + 1 < len(nodes):
                    arrow = (raw_nodes[index], raw_nodes[index + 1]) in relations
                    layers.append(_connector(arrow))
            structure_html = (
                '<section class="structure">'
                f'<h2 class="legend">{single("legend")}</h2>'
                f'<div class="stack n{len(nodes)}">' + "".join(layers) + "</div></section>"
            )

    panels = labels("panel")
    rows = [line.text for line in info.lines if line.role == "row"]
    evidence_html = "".join(
        f'<article class="evidence"><b>{action}</b><code>{_evidence(evidence)}</code></article>'
        for action, evidence in zip(panels, rows, strict=True)
    )
    chips = labels("chip")
    chip_html = f'<p class="chip">{chips[0]}</p>' if chips else ""
    list_html = f'<div class="evidence-list n{len(panels)}">{evidence_html}</div>' if panels else ""
    review_html = (
        '<section class="review">'
        f'<h2 class="label">{single("label")}</h2>'
        f"{list_html}{chip_html}</section>"
    )

    footer_raw = single("footer")
    cover = re.search(r"(\d+)\s+of\s+(\d+)", footer_raw)
    cover_pct = _pct(int(cover.group(1)), int(cover.group(2))) if cover else "0.0%"
    footer_html = (
        f'<footer><div class="coverage-bar" aria-hidden="true"><i style="width:{cover_pct}">'
        f'</i></div>{_numbers(footer_raw)}<span class="disclosure">{single("note")}</span></footer>'
    )
    solo = " solo" if not nodes else ""
    content = (
        '<div class="poster">'
        f'<header class="masthead"><div class="brandline" aria-hidden="true"></div>'
        f'<div class="title-stage"><h1>{single("headline")}</h1></div>'
        f"{stats_html}{ratio_html}</header>"
        f'<main class="body{solo}">{structure_html}{review_html}</main>'
        f"{footer_html}</div>"
    )
    return (
        f"""<!doctype html><meta charset="utf-8"><style>{font_face_css()}{_S.css_root_block()}
            * {{ box-sizing:border-box; margin:0; padding:0 }}
            html, body {{ width:1920px; height:1080px }}
            body {{ background:{_S.canvas_soft}; color:{_S.ink}; font:400 26px/1.3 var(--sans);
              font-feature-settings:"ss01"; font-variant-ligatures:none }}
            .poster {{ position:relative; width:1920px; height:1080px; overflow:hidden;
              padding:46px 74px 126px; display:flex; flex-direction:column; background:{_S.canvas_soft} }}
            .masthead {{ flex:none; display:block }}
            .brandline {{ display:flex; align-items:center; gap:14px; height:10px; margin-bottom:16px }}
            .brandline:before {{ content:""; width:62px; height:5px; border-radius:3px;
              background:{_S.primary}; flex:none }}
            .brandline:after {{ content:""; flex:1; height:1px; background:{_S.hairline} }}
            .title-stage {{ height:140px; display:flex; align-items:center }}
            h1 {{ font: 300 62px/1.07 var(--sans); letter-spacing:-0.025em; color:{_S.ink};
              width:100%; max-width:1500px; text-wrap:balance; overflow-wrap:break-word }}
            .stats {{ display:flex; align-items:center; gap:10px; height:44px; margin-top:12px;
              white-space:nowrap; font:600 27px/1.2 var(--sans); color:{_S.ink_2} }}
            .stats .stat {{ display:inline-block; padding:7px 16px; line-height:1.2;
              border-radius:999px }}
            .stats .files {{ background:{_S.part_blue_soft}; color:{_S.part_blue} }}
            .stats .add {{ background:{_S.add_bg}; color:{_S.add_ink} }}
            .stats .del {{ background:{_S.del_bg}; color:{_S.del_ink} }}
            .stats .sep {{ color:{_S.ink_mute}; font-weight:400 }}
            .stats .num {{ font-weight:600 }}
            .ratio {{ display:flex; width:100%; max-width:660px; height:8px; margin-top:14px;
              border-radius:999px; overflow:hidden; background:{_S.hairline} }}
            .ratio .add {{ display:block; height:100%; background:{_S.add_ink} }}
            .ratio .del {{ display:block; height:100%; background:{_S.del_ink} }}
            .body {{ flex:1; min-height:0; display:grid; grid-template-columns:1.08fr 0.92fr;
              column-gap:58px; margin-top:22px }}
            .body.solo {{ grid-template-columns:1fr }}
            .structure {{ display:flex; flex-direction:column; min-height:0; min-width:0 }}
            .structure .legend {{ display:flex; align-items:center; gap:12px; height:28px;
              font:600 20px/1.2 var(--sans); color:{_S.primary}; margin-bottom:14px;
              white-space:nowrap }}
            .structure .legend:before {{ content:""; width:26px; height:3px; border-radius:2px;
              background:{_S.primary}; flex:none }}
            .stack {{ flex:1; min-height:0; display:flex; flex-direction:column }}
            .layer {{ flex:1; min-height:0; display:flex; align-items:center; gap:28px;
              padding:22px 34px 22px 36px; border-radius:18px; border:3px solid {_S.part_blue};
              background:{_S.part_blue_soft} }}
            .layer.tone-violet {{ border-color:{_S.primary}; background:{_S.canvas} }}
            .layer-copy {{ flex:1; min-width:0 }}
            .layer strong {{ display:block; font:600 40px/1.12 var(--sans); color:{_S.ink};
              height:50px; white-space:nowrap }}
            .layer p {{ display:block; font:400 27px/1.25 var(--sans); color:{_S.ink_2};
              height:38px; white-space:nowrap; margin-top:4px }}
            .layer p.literal {{ font:500 27px/1.25 var(--mono) }}
            .layer svg {{ flex:none; width:68px; height:68px; color:{_S.hairline_strong} }}
            .connector {{ position:relative; flex:none; height:46px }}
            .connector i {{ position:absolute; left:48px; top:-3px; bottom:-3px; width:5px;
              background:{_S.hairline_strong} }}
            .connector.arrow i {{ background:{_S.primary} }}
            .connector.arrow i:after {{ content:""; position:absolute; left:-7.5px; bottom:-2px;
              border-left:10px solid transparent; border-right:10px solid transparent;
              border-top:14px solid {_S.primary} }}
            .compare {{ flex:1; min-height:0; display:flex; flex-direction:column; gap:18px }}
            .compare-pair {{ flex:1.35; min-height:0; display:grid;
              grid-template-columns:minmax(0, 1fr) 62px minmax(0, 1fr); align-items:stretch }}
            .compare-mark {{ position:relative; display:flex; align-items:center;
              justify-content:center }}
            .compare-mark:not(.arrow):before {{ content:""; width:1px; height:72%;
              background:{_S.hairline_strong} }}
            .compare-mark.arrow i {{ position:absolute; left:-8px; right:-8px; top:50%;
              height:5px; transform:translateY(-50%); background:{_S.primary} }}
            .compare-mark.arrow i:after {{ content:""; position:absolute; right:0; top:-5px;
              border-left:12px solid {_S.primary}; border-top:7.5px solid transparent;
              border-bottom:7.5px solid transparent }}
            .compare-card {{ flex-direction:column; align-items:flex-start;
              justify-content:center; gap:10px; padding:26px 28px; min-width:0 }}
            .compare-card svg {{ display:none }}
            .compare-card strong {{ height:auto; font:600 36px/1.12 var(--sans);
              white-space:normal; overflow-wrap:break-word }}
            .compare-card p {{ height:auto; font:400 25px/1.3 var(--sans);
              white-space:normal; overflow-wrap:break-word }}
            .compare-strip {{ flex:0.65; min-height:0 }}
            .review {{ display:flex; flex-direction:column; min-height:0; min-width:0 }}
            .review .label {{ display:flex; align-items:center; gap:12px; height:36px;
              font:600 29px/1.2 var(--sans); color:{_S.ink}; margin-bottom:16px;
              white-space:nowrap }}
            .review .label:before {{ content:""; width:5px; height:28px; border-radius:3px;
              background:{_S.primary}; flex:none }}
            .evidence-list {{ flex:1; min-height:0; display:grid; grid-auto-rows:minmax(0, 1fr);
              gap:16px }}
            .evidence {{ position:relative; min-height:0; display:flex; flex-direction:column;
              justify-content:center; gap:18px; padding:22px 24px 20px 30px;
              background:{_S.canvas}; border:1.5px solid {_S.hairline_strong};
              border-radius:16px; overflow:hidden }}
            .evidence:before {{ content:""; position:absolute; left:0; top:22px; bottom:22px;
              width:5px; border-radius:0 3px 3px 0; background:{_S.primary} }}
            .evidence b {{ display:block; font:500 25px/1.3 var(--mono); color:{_S.ink};
              height:66px; white-space:normal; overflow-wrap:break-word }}
            .evidence code {{ display:block; font:400 22px/1.3 var(--mono);
              color:{_S.part_blue}; background:{_S.part_blue_soft}; border-radius:8px;
              padding:6px 12px; width:fit-content; max-width:100%; height:36px;
              white-space:nowrap }}
            .chip {{ font:500 25px/1.3 var(--mono); color:{_S.ink_2}; background:{_S.canvas};
              border:1.5px solid {_S.hairline_strong}; border-radius:16px; padding:26px 30px;
              height:84px; white-space:nowrap }}
            footer {{ position:absolute; left:0; right:0; bottom:0; height:110px;
              padding:38px 74px 0; background:{_S.canvas}; border-top:1px solid {_S.hairline};
              font:400 27px/1.2 var(--sans); color:{_S.ink_2}; white-space:nowrap }}
            .coverage-bar {{ position:absolute; left:0; right:0; top:0; height:5px;
              background:{_S.hairline} }}
            .coverage-bar i {{ display:block; height:100%; background:{_S.primary} }}
            .disclosure {{ position:absolute; right:74px; top:38px; font:400 24px/1.2 var(--sans);
              color:{_S.ink_mute}; white-space:nowrap }}
            footer .num {{ font-size:35px; color:{_S.ink} }}
            .num {{ color:inherit; font-family:var(--mono); font-size:inherit; font-variant-numeric: slashed-zero }}
            h1, h2, .literal, b, code {{ font-variant-ligatures:none }}
        </style>"""
        + font_license_notice()
        + content
    )


def draw(info: InfographicBrief, path: Path) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.set_content(render_html(info))
        page.evaluate(FONT_WAIT_JS)
        page.evaluate(
            """() => {
          const fit = (selector, floor) => {
            for (const e of document.querySelectorAll(selector)) {
              let size = parseFloat(getComputedStyle(e).fontSize);
              while (
                (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1) &&
                size > floor
              ) {
                size -= 1;
                e.style.fontSize = size + 'px';
              }
            }
          };
          for (const e of document.querySelectorAll('h1')) {
            const limit = e.parentElement ? e.parentElement.clientHeight : 140;
            let size = parseFloat(getComputedStyle(e).fontSize);
            while (
              (e.getBoundingClientRect().height > limit + 0.5 ||
                e.scrollWidth > e.clientWidth + 1) &&
              size > 26
            ) {
              size -= 1;
              e.style.fontSize = size + 'px';
            }
          }
          fit('.stats', 16);
          fit('.layer strong', 22);
          fit('.layer p', 15);
          fit('.evidence b', 14);
          fit('.evidence code', 12);
          fit('.chip', 14);
          fit('.disclosure', 16);
        }"""
        )
        page.screenshot(path=str(path))
        browser.close()
