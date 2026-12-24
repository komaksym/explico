"""Regression tests for mobile page reflow, the readable infographic dialog and the desktop strip."""

from __future__ import annotations

import json
import re
import struct
import zlib
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / "tests/data/explainer/maps/pr12.json"


def _png(width: int, height: int) -> bytes:
    rgb = bytes((246, 249, 252))
    raw = b"".join(b"\x00" + rgb * width for _ in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def _six_scene_board() -> tuple[dict[str, Any], dict[str, Any]]:
    m: dict[str, Any] = json.loads(MAP.read_text())
    picks: list[tuple[str, int, str]] = []
    for f in (f for f in m["files"] if f["path"].startswith("src/")):
        for h in f["hunks"]:
            for ln in h["lines"]:
                words = re.findall(r"[A-Za-z_][A-Za-z_0-9]{5,}", ln["text"])
                if ln["op"] == "+" and words and all(words[0] != p[2] for p in picks):
                    picks.append((f["path"], ln["new"], words[0]))
                if len(picks) == 2:
                    break
            if len(picks) == 2:
                break
        if len(picks) == 2:
            break
    (pa, na, wa), (pb, nb, wb) = picks
    f = next(f for f in m["files"] if f["hunks"] and f["path"].startswith("src/"))
    line = next(ln for ln in f["hunks"][0]["lines"] if ln["op"] == "+")
    board: dict[str, Any] = {
        "scenes": [
            {"type": "title", "say": ["A small change lands."], "cues": []},
            {
                "type": "groups",
                "groups": [
                    {
                        "id": "g0",
                        "title": "Source",
                        "sub": "before the run",
                        "col": 0,
                        "row": True,
                        "items": [{"id": "a0", "text": wa, "line": f"{pa}:{na}"}],
                    },
                    {
                        "id": "g1",
                        "title": "Target",
                        "sub": "before the run",
                        "col": 1,
                        "row": True,
                        "items": [{"id": "a1", "text": wb, "line": f"{pb}:{nb}"}],
                    },
                ],
                "cite": [
                    {"line": f"{pa}:{na}", "match": wa},
                    {"line": f"{pb}:{nb}", "match": wb},
                ],
                "say": ["The first name now feeds the second name in this change."],
                "cues": [
                    {"at": [0, 0.0], "do": "show", "ids": ["g0", "g1"], "step": 0.3},
                    {"at": [0, 0.2], "do": "arrow", "from": "a0", "to": "a1", "label": "feeds"},
                    {"at": [0, 0.3], "do": "mark", "id": "g1", "text": "✓", "tone": "good"},
                    {
                        "at": [0, 0.4],
                        "do": "note",
                        "id": "a0",
                        "text": "first name",
                        "tone": "info",
                    },
                ],
                "hold": 1,
            },
            {
                "type": "diff",
                "file": f["path"],
                "label": "The change, line for line",
                "lines": [str(line["new"])],
                "rows": [
                    {"ref": str(line["new"]), "op": "+", "num": line["new"], "text": line["text"]}
                ],
                "say": ["The diff adds one line."],
                "cues": [{"at": [0, 0.0], "do": "step", "n": 1}],
            },
            {
                "type": "list",
                "big": "{tests_added}",
                "label": "new tests",
                "tone": "good",
                "mark": "✓",
                "code": True,
                "items": [{"text": wa, "cite": f"{pa}:{na}"}],
                "say": ["One new test guards the no-code path."],
                "cues": [{"at": [0, 0.1], "do": "items", "step": 0.3}],
            },
            {
                "type": "stats",
                "cards": [
                    {"value": "{tests_added}", "label": "new tests", "tone": "good"},
                    {"value": "{changed}", "label": "changed functions", "tone": "blue"},
                ],
                "cues": [
                    {"at": "new test pins", "do": "card", "i": 0},
                    {"at": "carry it", "do": "card", "i": 1},
                ],
                "say": ["One new test pins the behavior.", "Changed functions carry it."],
                "cite": [{"line": f"{pa}:{na}", "match": wa}],
            },
            {
                "type": "outro",
                "l1": "A small change lands at checkout.",
                "l2": "Start review in the changed file.",
                "fine": "Every changed line is linked.",
                "say": ["That is the change, quoted from the diff."],
                "cues": [
                    {"at": [0, 0.0], "do": "l1"},
                    {"at": [0, 0.5], "do": "l2"},
                    {"at": [0, 0.9], "do": "cmd"},
                ],
            },
        ]
    }
    return board, m


@pytest.fixture(scope="module")
def page_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend

    out = tmp_path_factory.mktemp("mobile-reflow")
    board, m = _six_scene_board()
    facts = verify_board(board, m)
    rendered = render(board, m, facts, out, NoneBackend(), None, keys_only=True)
    render_page(board, m, out, rendered.duration, has_video=False, infographic=_png(1920, 1080))
    return out


def _launch(browser: Any) -> Any:
    return browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")


def _watch_errors(page: Any) -> None:
    page.add_init_script(
        "window.__pgErrors = [];"
        "window.addEventListener('error', e => window.__pgErrors.push(String(e.message)));"
        "window.addEventListener('unhandledrejection',"
        " e => window.__pgErrors.push(String(e.reason)));"
    )


def _errors(page: Any) -> list[str]:
    return page.evaluate("window.__pgErrors || []")  # type: ignore[no-any-return]


_VISIBLE_TEXT = """() => {
  const stage = document.querySelector('#stage');
  const sr = stage.getBoundingClientRect();
  const bad = [], clipped = [];
  const walker = document.createTreeWalker(stage, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walker.nextNode())) {
    if (!node.nodeValue || !node.nodeValue.trim()) continue;
    const el = node.parentElement;
    if (!el || el.closest('.pg-ghost')) continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) continue;
    let scale = 1;
    for (let a = el; a && a !== document.body; a = a.parentElement) {
      const t = getComputedStyle(a).transform;
      if (t && t !== 'none') {
        const m = t.match(/matrix\\(([^)]+)\\)/);
        if (m) { const v = m[1].split(',').map(Number); scale *= Math.hypot(v[0], v[1]); }
      }
    }
    const size = parseFloat(cs.fontSize) * scale;
    const text = node.nodeValue.trim().slice(0, 48);
    if (size < 12.9) bad.push({text, cls: String(el.className).slice(0, 48), size});
    if (r.right > sr.right + 1 || r.left < sr.left - 1) {
      clipped.push({text, cls: String(el.className).slice(0, 48), left: r.left, right: r.right});
    }
  }
  return {
    bad, clipped, docWidth: document.documentElement.scrollWidth,
    stage: {x: sr.x, y: sr.y, w: sr.width, h: sr.height, right: sr.right, bottom: sr.bottom},
  };
}"""


def _font(page: Any, selector: str) -> float:
    return float(
        page.locator(selector).first.evaluate("el => parseFloat(getComputedStyle(el).fontSize)")
    )


def test_mobile_each_scene_reflows_with_readable_text_and_keeps_hit_targets(
    page_dir: Path,
) -> None:
    """390px: every scene shows real readable text, no clipping, plus working hunk targets."""
    pw = pytest.importorskip("playwright.sync_api")
    page_path = page_dir / "page.html"
    with pw.sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True, args=["--mute-audio"])
        page = _launch(browser)
        _watch_errors(page)
        page.goto(page_path.as_uri())
        page.wait_for_function("window.xplicoPage !== undefined")
        kinds = page.evaluate("window.XPLICO.board.scenes.map(s => s.type)")
        assert kinds == ["title", "groups", "diff", "list", "stats", "outro"]
        for i, kind in enumerate(kinds):
            page.evaluate("i => window.xplicoPage.show(i)", i)
            page.wait_for_timeout(220)
            report = page.evaluate(_VISIBLE_TEXT)
            assert report["docWidth"] <= 390, (kind, report["docWidth"])
            assert report["stage"]["x"] >= 0 and report["stage"]["right"] <= 390, kind
            assert report["stage"]["h"] >= 160, (kind, report["stage"])
            assert report["bad"] == [], f"{kind}: text under 13px: {report['bad'][:4]}"
            assert report["clipped"] == [], f"{kind}: text spills stage: {report['clipped'][:4]}"
            if kind == "title":
                assert _font(page, "#scale .ptitle") >= 24
                assert _font(page, "#scale .meta") >= 14
                assert _font(page, "#scale .ckey") >= 13
            elif kind == "groups":
                assert _font(page, "#scale .grp .gt") >= 13
                assert _font(page, "#scale .grp .gs") >= 15
                assert _font(page, "#scale .pill") >= 14
                hits = page.locator("#scale .pill.pg-hit")
                assert hits.count() == 2
                for k in range(hits.count()):
                    box = hits.nth(k).bounding_box()
                    assert box and box["height"] >= 32, box
                hits.first.click()
                page.wait_for_selector("#panel:not([hidden])")
                assert path_started(page.locator("#panel-title").inner_text(), "src/")
                page.keyboard.press("Escape")
                page.wait_for_selector("#panel", state="hidden")
                assert page.evaluate(
                    "document.activeElement === document.querySelector('#scale .pill.pg-hit')"
                )
            elif kind == "diff":
                assert _font(page, "#scale .drow") >= 13.9
                assert _font(page, "#scale .drow .ln") >= 12.9
                assert _font(page, "#scale .dpath") >= 13
                assert _font(page, "#scale .dlabel") >= 15
                overflow = page.evaluate(
                    """() => [...document.querySelectorAll('#scale .drow .tx')]
                        .filter(t => t.scrollWidth > t.clientWidth + 1).length"""
                )
                assert overflow == 0
                page.locator("#scale .drow.pg-hit").first.click()
                page.wait_for_selector("#panel:not([hidden])")
                assert path_started(page.locator("#panel-title").inner_text(), "src/")
                page.keyboard.press("Escape")
                page.wait_for_selector("#panel", state="hidden")
            elif kind == "list":
                assert page.locator("#hint").inner_text() == "Click a list item to open its hunk."
                assert _font(page, "#scale .list .item") >= 15
                assert _font(page, "#scale .list .item .c") >= 13
                assert _font(page, "#scale .list .item code") >= 14
                page.locator("#scale .item.pg-hit").first.click()
                page.wait_for_selector("#panel:not([hidden])")
                assert path_started(page.locator("#panel-title").inner_text(), "src/")
                page.keyboard.press("Escape")
                page.wait_for_selector("#panel", state="hidden")
            elif kind == "stats":
                assert _font(page, "#scale .stat .v") >= 32
                assert _font(page, "#scale .stat .l") >= 14
            elif kind == "outro":
                assert _font(page, "#scale .outro .l1") >= 18
                assert _font(page, "#scale .outro .l2") >= 14
                assert _font(page, "#scale .outro .cmd") >= 13
                assert _font(page, "#scale .outro .fine") >= 13
        assert _errors(page) == []
        page.close()
        browser.close()


def path_started(text: str, prefix: str) -> bool:
    return text.startswith(prefix)


def test_infographic_dialog_zooms_and_pans_on_mobile_and_desktop(page_dir: Path) -> None:
    pw = pytest.importorskip("playwright.sync_api")
    page_path = page_dir / "page.html"
    with pw.sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True, args=["--mute-audio"])
        for width, height, mobile in [(390, 844, True), (1440, 900, False)]:
            page = browser.new_page(viewport={"width": width, "height": height})
            _watch_errors(page)
            page.goto(page_path.as_uri())
            page.wait_for_function("window.xplicoPage !== undefined")
            page.locator("#info-open").click()
            page.wait_for_function("document.querySelector('#info').open")
            image = page.locator("#info img")
            view = page.locator("#info-view")
            base = image.evaluate("el => el.getBoundingClientRect().width")
            box = view.evaluate(
                "el => ({w: el.clientWidth, h: el.clientHeight, sw: el.scrollWidth})"
            )
            if mobile:
                assert base >= 960, (width, base)
                assert base > box["w"], "mobile infographic should open readable, not fit tiny"
                assert box["sw"] > box["w"], "zoomable/scrollable image needs overflow"
            else:
                assert base >= 1100, (width, base)
                assert base <= box["w"] + 1 and base <= box["h"] * 16 / 9 + 2
            page.locator("#info-zoom-in").click()
            zoomed = image.evaluate("el => el.getBoundingClientRect().width")
            assert zoomed > base * 1.1, (width, base, zoomed)
            page.locator("#info-view").evaluate("el => { el.scrollLeft = 0; el.scrollTop = 0; }")
            bounds = view.bounding_box()
            assert bounds is not None
            x0, y0 = bounds["x"] + bounds["width"] / 2, bounds["y"] + bounds["height"] / 2
            page.mouse.move(x0, y0)
            page.mouse.down()
            page.mouse.move(x0 - 120, y0 - 70, steps=6)
            page.mouse.up()
            scrolled = view.evaluate("el => ({x: el.scrollLeft, y: el.scrollTop})")
            assert scrolled["x"] > 30, (width, scrolled)
            if mobile:
                page.locator("#info-fit").click()
                fit = image.evaluate("el => el.getBoundingClientRect().width")
                fb = view.evaluate("el => ({w: el.clientWidth, h: el.clientHeight})")
                assert fit <= fb["w"] + 1 and fit * 9 / 16 <= fb["h"] + 2
            page.locator("#info-close").click()
            page.wait_for_function("!document.querySelector('#info').open")
            page.locator("#info-open").click()
            page.wait_for_function("document.querySelector('#info').open")
            page.keyboard.press("Escape")
            page.wait_for_function("!document.querySelector('#info').open")
            assert _errors(page) == []
            page.close()
        browser.close()


def test_desktop_keeps_scaled_canvas_and_full_strip_with_review_above_fold(
    page_dir: Path,
) -> None:
    """Desktop leads with the split source review; the scaled canvas and two-row strip
    still fit one viewport once the walkthrough is in view."""
    pw = pytest.importorskip("playwright.sync_api")
    page_path = page_dir / "page.html"
    with pw.sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True, args=["--mute-audio"])
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        _watch_errors(page)
        page.goto(page_path.as_uri())
        page.wait_for_function("window.xplicoPage !== undefined")
        page.wait_for_timeout(250)
        first_view = page.evaluate(
            """() => {
              const review = document.querySelector('#priorities').getBoundingClientRect();
              const left = document.querySelector('#priorities .pg-pane-left').getBoundingClientRect();
              const right = document.querySelector('#priorities .pg-pane-right').getBoundingClientRect();
              const stage = document.querySelector('#stage').getBoundingClientRect();
              return {reviewTop: review.top, reviewBottom: review.bottom,
                sideBySide: right.left >= left.right - 1,
                reviewAboveStage: review.top < stage.top,
                docWidth: document.documentElement.scrollWidth};
            }"""
        )
        assert first_view["docWidth"] == 1440
        assert first_view["reviewAboveStage"], first_view
        assert first_view["sideBySide"], first_view
        assert first_view["reviewTop"] < 900, first_view

        page.evaluate("document.querySelector('#stage').scrollIntoView({block: 'start'})")
        page.wait_for_timeout(100)
        layout = page.evaluate(
            """() => {
              const stage = document.querySelector('#stage').getBoundingClientRect();
              const scale = document.querySelector('#scale');
              const cs = getComputedStyle(scale);
              const strip = [...document.querySelectorAll('#strip button')]
                .map(b => b.getBoundingClientRect());
              return {
                ratio: stage.height / stage.width,
                scaleWidth: cs.width, scalePosition: cs.position, transform: cs.transform,
                docWidth: document.documentElement.scrollWidth,
                stripBottom: Math.max(...strip.map(r => r.bottom)),
                stripRows: new Set(strip.map(r => Math.round(r.top))).size,
              };
            }"""
        )
        assert layout["docWidth"] == 1440
        assert abs(layout["ratio"] - 9 / 16) < 0.02, layout
        assert layout["scaleWidth"] == "1920px", layout
        assert layout["scalePosition"] == "absolute", layout
        assert layout["transform"] not in ("none", ""), layout
        assert layout["stripBottom"] <= 900, layout
        assert layout["stripRows"] == 2, layout
        kinds = page.evaluate("window.XPLICO.board.scenes.map(s => s.type)")
        for i, kind in enumerate(kinds):
            page.evaluate("i => window.xplicoPage.show(i)", i)
            page.wait_for_timeout(120)
            if kind == "list":
                assert page.locator("#hint").inner_text() == "Click a list item to open its hunk."
            elif kind == "diff":
                assert page.locator("#hint").inner_text() == "Click a code line to open its hunk."
            elif kind == "groups":
                assert page.locator("#hint").inner_text() == "Click a box to open its hunk."
        assert _errors(page) == []
        page.close()
        browser.close()


def test_mobile_reflow_keeps_cues_in_their_group_card_or_pill(page_dir: Path) -> None:
    """390/719: marks, notes and arrow labels stay with the group or pill they describe."""
    pw = pytest.importorskip("playwright.sync_api")
    page_path = page_dir / "page.html"
    with pw.sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True, args=["--mute-audio"])
        for width, height in [(390, 844), (719, 900)]:
            page = browser.new_page(
                viewport={"width": width, "height": height}, reduced_motion="reduce"
            )
            _watch_errors(page)
            page.goto(page_path.as_uri())
            page.wait_for_function("window.xplicoPage !== undefined")
            page.evaluate("window.xplicoPage.show(1)")
            page.wait_for_timeout(200)
            report = page.evaluate(
                """() => {
                  const stage = document.querySelector('#stage');
                  const sr = stage.getBoundingClientRect();
                  const wraps = [...document.querySelectorAll('#scale .pg-mgroup')].map(w => ({
                    ids: [...w.querySelectorAll('.grp[data-id], .pill[data-id]')].map(x => x.dataset.id),
                    marks: [...w.querySelectorAll('.gmark')].map(x => x.textContent.trim()),
                    notes: [...w.querySelectorAll('.gnote')].map(x => x.textContent.trim()),
                    labels: [...w.querySelectorAll('.galabel')].map(x => x.textContent.trim()),
                  }));
                  const callouts = [...document.querySelectorAll('#scale .gmark, #scale .gnote, #scale .galabel')]
                    .map(el => {
                      const cs = getComputedStyle(el);
                      const r = el.getBoundingClientRect();
                      return {
                        cls: String(el.className),
                        text: el.textContent.trim(),
                        inCard: !!el.closest('.pg-mgroup'),
                        visible: cs.display !== 'none' && cs.visibility !== 'hidden'
                          && parseFloat(cs.opacity) > 0.05 && r.width > 1 && r.height > 1,
                        inside: r.left >= sr.left - 1 && r.right <= sr.right + 1
                          && r.top >= sr.top - 1 && r.bottom <= sr.bottom + 1,
                      };
                    });
                  return {wraps, callouts};
                }"""
            )
            g0 = next(w for w in report["wraps"] if "a0" in w["ids"])
            g1 = next(w for w in report["wraps"] if "g1" in w["ids"])
            assert "✓" in g1["marks"], report
            assert "first name" in g0["notes"], report
            assert "feeds" in g0["labels"], report
            assert report["callouts"], report
            assert all(c["inCard"] and c["visible"] and c["inside"] for c in report["callouts"]), (
                report
            )
            assert _errors(page) == []
            page.close()
        browser.close()


def test_mobile_reflow_hides_sorting_geometry_layer_and_keeps_desktop_layer(
    tmp_path: Path,
) -> None:
    """The sorting-look SVG sits in 1920x1080 coordinates, so reflow hides it behind cards."""
    pw = pytest.importorskip("playwright.sync_api")
    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend

    board, m = _six_scene_board()
    facts = verify_board(board, m)
    rendered = render(
        board, m, facts, tmp_path, NoneBackend(), None, keys_only=True, look_name="sorting"
    )
    render_page(
        board,
        m,
        tmp_path,
        rendered.duration,
        has_video=False,
        infographic=_png(1920, 1080),
        look_name="sorting",
    )
    page_path = tmp_path / "page.html"
    with pw.sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True, args=["--mute-audio"])
        for width, height in [(390, 844), (719, 900), (1440, 900)]:
            page = browser.new_page(
                viewport={"width": width, "height": height}, reduced_motion="reduce"
            )
            _watch_errors(page)
            page.goto(page_path.as_uri())
            page.wait_for_function("window.xplicoPage !== undefined")
            page.evaluate("window.xplicoPage.show(1)")
            page.wait_for_timeout(200)
            report = page.evaluate(
                """() => {
                  const layer = document.querySelector('#scale .sort-layer');
                  const card = document.querySelector('#scale .pg-mgroup');
                  const cs = card ? getComputedStyle(card) : null;
                  return {
                    hasLayer: !!layer,
                    layerDisplay: layer ? getComputedStyle(layer).display : null,
                    cards: document.querySelectorAll('#scale .pg-mgroup').length,
                    cardBg: cs ? cs.backgroundColor : null,
                    cardBorder: cs ? cs.borderTopWidth : null,
                    docWidth: document.documentElement.scrollWidth,
                  };
                }"""
            )
            assert report["hasLayer"] and report["cards"] == 2, report
            if width <= 900:
                assert report["layerDisplay"] == "none", (width, report)
                assert report["cardBg"] not in (None, "rgba(0, 0, 0, 0)", "transparent"), report
                assert report["cardBorder"] not in (None, "0px"), report
            else:
                assert report["layerDisplay"] != "none", report
            assert report["docWidth"] <= width, (width, report)
            assert _errors(page) == []
            page.close()
        browser.close()
