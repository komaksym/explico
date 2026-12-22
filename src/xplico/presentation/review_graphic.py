"""Draw an example from the checked board and point reviewers to the diff."""

from __future__ import annotations

import html
import re
from itertools import pairwise
from pathlib import Path
from typing import Any

from xplico.explainer.review import Review
from xplico.fonts import FONT_WAIT_JS, font_face_css, font_license_notice
from xplico.presentation import card
from xplico.presentation.infographic import BriefLine, InfographicBrief, Relation
from xplico.styles import STRIPE_EDITORIAL as _S

DISCLOSURE = "Generated locally by Xplico"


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
    return html.escape(" ".join(text.split()))


_DIGITS = re.compile(r"\d+")


def _numbers(text: str) -> str:
    return _DIGITS.sub(r'<span class="num">\g<0></span>', text)


def render_html(info: InfographicBrief) -> str:
    """The Stripe Editorial drawing source for one review infographic."""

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
    content += f"<footer>{_numbers(single('footer'))}<span>{single('note')}</span></footer>"
    return (
        f"""<!doctype html><meta charset="utf-8"><style>{font_face_css()}{_S.css_root_block()}
            * {{ box-sizing:border-box; margin:0 }}
            body {{ background:{_S.canvas_soft}; color:{_S.ink}; font:400 34px/1.32 var(--sans); font-feature-settings:"ss01"; font-variant-ligatures:none; padding:60px 94px }}
            h1 {{ font:300 64px/1.12 var(--sans); height:148px; text-wrap:balance }}
            h2 {{ font:500 34px var(--sans); color:{_S.primary}; margin:18px 0 25px }}
            main {{ display:flex; align-items:center; margin-bottom:55px }}
            section {{ flex:1; min-width:0; text-align:center; border:5px solid {_S.part_blue};
              background:{_S.part_blue_soft}; padding:34px 14px; border-radius:18px }}
            section:nth-child(3) {{ border-color:{_S.primary}; background:{_S.canvas} }}
            strong {{ display:block; font-size:42px; font-weight:600; margin-bottom:16px }}
            p {{ color:{_S.ink_2}; font-size:33px; font-weight:400 }}
            .literal {{ font:500 40px var(--mono); font-variant-numeric: slashed-zero }}
            i, main>div {{ width:128px }}
            i {{ height:6px; background:{_S.primary}; position:relative }}
            i:after {{ content:""; position:absolute; right:0; top:-11px;
              border:14px solid transparent; border-left:24px solid {_S.primary}; border-right:0 }}
            article {{ height:101px; border-top:2px solid {_S.hairline_strong}; align-items:center;
              display:grid; grid-template-columns:45% 55% }}
            b {{ padding-right:25px; font:500 37px var(--mono); font-variant-numeric: slashed-zero }}
            code {{ font:400 40px var(--mono); color:{_S.part_blue}; text-align:right; font-variant-numeric: slashed-zero }}
            h1, h2, .literal, b, code {{ font-variant-ligatures:none }}
            footer {{ position:absolute; bottom:0; left:0; right:0; padding:37px 94px;
              display:flex; justify-content:space-between; color:{_S.ink_2};
              font-family:var(--sans); font-weight:400; font-size:32px;
              font-variant-numeric:tabular-nums;
              background:{_S.canvas}; border-top:1px solid {_S.hairline} }}
            span {{ color:{_S.ink_mute}; font-size:30px }}
            .num {{ color:inherit; font-family:var(--mono); font-size:inherit; font-variant-numeric: slashed-zero }}
            strong, p, b, code {{ white-space:nowrap; min-width:0 }}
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
        page.evaluate("""() => {
          for (const e of document.querySelectorAll('h1, strong, p, b, code')) {
            while ((e.scrollWidth > e.clientWidth || e.scrollHeight > e.clientHeight)
                   && parseFloat(getComputedStyle(e).fontSize) > 20)
              e.style.fontSize = (parseFloat(getComputedStyle(e).fontSize) - 1) + 'px';
          }
        }""")
        page.screenshot(path=str(path))
        browser.close()
