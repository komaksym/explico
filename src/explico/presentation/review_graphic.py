"""Draw an example from the checked board and point reviewers to the diff."""

from __future__ import annotations

import html
from itertools import pairwise
from pathlib import Path
from typing import Any

from explico.explainer.review import Review
from explico.presentation import card
from explico.presentation.infographic import BriefLine, InfographicBrief, Relation

DISCLOSURE = "Generated locally by Explico"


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
    links = tuple(Relation(a["title"], b["title"], "flow") for a, b in pairwise(nodes))
    return nodes, links


def brief(m: dict[str, Any], board: dict[str, Any], review: Review) -> InfographicBrief:
    title = card.headline(m, board).replace("`", "")
    lines = [BriefLine("headline", title)]
    groups, links = _example(board)
    if groups:
        lines.append(
            BriefLine("legend", "One path through the change" if links else "What changes")
        )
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
    risks = card.risky(m) or card.risky(m, {"files": m.get("files", [])})
    cited = {
        stop.path for stop in review.stops if board["scenes"][stop.scene].get("review_question")
    }
    uncited = [r for r in risks if r.path not in cited]
    prompts = [(f"Inspect {r.reason}", r.path) for r in uncited[:1]]
    system_view = not any(s.get("type") == "diff" for s in board["scenes"])
    for stop in sorted(review.stops, key=lambda s: not s.tests):
        if uncited and stop.path == uncited[0].path:
            continue
        scene = board["scenes"][stop.scene]
        evidence = f"{Path(stop.path).name}:{abs(stop.line)}"
        if stop.line < 0:
            evidence = "base " + evidence
        if stop.tests:
            test, line = stop.tests[0]
            evidence += f"  with  {Path(test).name}:{line}"
        question = scene.get("review_question")
        if not isinstance(question, str) or not question.strip():
            question = "" if system_view else "Does the change match the stated behavior?"
        question = question.strip()
        if (
            not question.endswith("?")
            or len(question.split()) < 3
            or question.lower().startswith(("verify ", "trace ", "inspect "))
        ):
            raise ValueError(
                f"Scene {stop.scene + 1} needs a review_question about observable behavior "
                f"for {stop.path}, such as 'Do failed jobs retry?'"
            )
        prompts.append((question, evidence))
        if len(prompts) == 3:
            break
    for action, evidence in prompts:
        lines.extend((BriefLine("panel", action), BriefLine("row", evidence)))
    if not review.stops:
        lines.append(BriefLine("chip", "No changed source lines cited"))
    lines.extend((BriefLine("footer", review.coverage), BriefLine("note", DISCLOSURE)))
    return InfographicBrief(title, tuple(lines), links, mode="review")


def _evidence(text: str) -> str:
    # Tesseract splits one unspaced path token mid-word ("workflows" as
    # "workf"/"lows") and reads it whole, if at all, at confidence 0 in some
    # modes; spaces around separators keep the gate's tokens while letting
    # each path segment read as its own word. The brief text is unchanged.
    for sep in ("/", ".", ":"):
        text = text.replace(sep, f" {sep} ")
    return html.escape(" ".join(text.split()))


def draw(info: InfographicBrief, path: Path) -> None:
    from playwright.sync_api import sync_playwright

    def labels(role: str) -> list[str]:
        return [html.escape(line.text) for line in info.lines if line.role == role]

    def single(role: str) -> str:
        return labels(role)[0]

    content = f"<h1>{single('headline')}</h1>"
    if labels("node"):
        content += f"<h2>{single('legend')}</h2><main>"
        for i, (name, detail) in enumerate(zip(labels("node"), labels("item"), strict=True)):
            if i:
                content += "<i></i>" if info.relations else "<div></div>"
            style = " class='literal'" if "=" in detail else ""
            content += f"<section><strong>{name}</strong><p{style}>{detail}</p></section>"
        content += "</main>"
    content += f"<h2>{single('label')}</h2>"
    rows = [line.text for line in info.lines if line.role == "row"]
    for action, evidence in zip(labels("panel"), rows, strict=True):
        content += f"<article><b>{action}</b><code>{_evidence(evidence)}</code></article>"
    if labels("chip"):
        content += f"<p>{single('chip')}</p>"
    content += f"<footer>{single('footer')}<span>{single('note')}</span></footer>"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.set_content(
            """<!doctype html><meta charset="utf-8"><style>
            * { box-sizing:border-box; margin:0 }
            body { background:#f6f9fa; color:#10293e; font:34px Arial,Helvetica,sans-serif; padding:60px 94px }
            h1 { font: bold 64px/1.12 Georgia,"Times New Roman",serif; height:148px; text-wrap:balance }
            h2 { font: bold 34px Arial,Helvetica,sans-serif; color:#106955; margin:18px 0 25px }
            main { display:flex; align-items:center; margin-bottom:55px }
            section { flex:1; min-width:0; text-align:center; border:5px solid #146865;
              background:#e4f4ef; padding:34px 14px; border-radius:18px }
            section:nth-child(3) { border-color:#245488; background:#e3effb }
            strong { display:block; font-size:42px; margin-bottom:16px }
            p { color:#284560; font-size:33px }
            .literal { font: bold 40px Menlo,"Courier New",monospace; font-variant-numeric: slashed-zero }
            i, main>div { width:128px }
            i { height:6px; background:#146865; position:relative }
            i:after { content:""; position:absolute; right:0; top:-11px;
              border:14px solid transparent; border-left:24px solid #146865; border-right:0 }
            article { height:101px; border-top:2px solid #b2c8ce; align-items:center;
              display:grid; grid-template-columns:45% 55% }
            b { padding-right:25px; font:37px Georgia,"Times New Roman",serif }
            code { font:40px Menlo,"Courier New",monospace; color:#214f7a; text-align:right }
            footer { position:absolute; bottom:0; left:0; right:0; padding:37px 94px;
              display:flex; justify-content:space-between; color:white; background:#14384e }
            span { color:#d5e7ee; font-size:30px }
            strong, p, b, code { white-space:nowrap; min-width:0 }
        </style>"""
            + content
        )
        page.evaluate("""() => {
          for (const e of document.querySelectorAll('h1, strong, p, b, code')) {
            while ((e.scrollWidth > e.clientWidth || e.scrollHeight > e.clientHeight)
                   && parseFloat(getComputedStyle(e).fontSize) > 20)
              e.style.fontSize = (parseFloat(getComputedStyle(e).fontSize) - 1) + 'px';
          }
        }""")
        page.screenshot(path=str(path))
        browser.close()
