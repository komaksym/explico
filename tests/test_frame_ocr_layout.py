"""Decoded-frame layout regressions: list headers stay in the motion crop band
and group columns share one top edge so subtitles stay above the pill row."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from test_group_label_layout import _sample
from xplico.explainer.check import verify_board
from xplico.explainer.render import render
from xplico.explainer.voice import NoneBackend

PATH = "src/shop.py"


def _list_scenes() -> tuple[dict[str, Any], dict[str, Any]]:
    m, source = _sample()
    title = source["scenes"][0]

    def item(index: int, text: str) -> dict[str, Any]:
        return {"id": f"i{index}", "text": text, "cite": f"{PATH}:{index}"}

    heading_three = {
        "type": "list",
        "heading": "What the tests pin",
        "items": [
            item(1, "values = [1,,3]"),
            item(2, "empty_value = 0"),
            item(3, "return [1, 0, 3]"),
        ],
        "cite": [{"line": f"{PATH}:1", "match": "values = [1,,3]"}],
        "say": ["Three checks pin the conversion."],
        "cues": [{"at": [0, 0.2], "do": "items", "step": 0.2}],
    }
    big_three = {
        "type": "list",
        "heading": "Ignored heading",
        "big": "{tests_added}",
        "label": "new tests",
        "items": [
            item(4, "return (1, 0, 3)"),
            item(5, "qsa_paged_mqa_logits = score()"),
            item(6, "cudaGridDependency()"),
        ],
        "cite": [{"line": f"{PATH}:4", "match": "return (1, 0, 3)"}],
        "say": ["Three new tests cover the tuple path."],
        "cues": [{"at": [0, 0.2], "do": "items", "step": 0.2}],
    }
    heading_five = {
        "type": "list",
        "heading": "Tests updated for 3.11",
        "items": [
            item(7, "dtype: torch.dtype = dtype"),
            item(8, "tests_pin = empty_value"),
            item(9, "Custom host = spread update"),
            item(10, "should_isolate = true"),
            item(11, "Clear active state"),
        ],
        "cite": [{"line": f"{PATH}:7", "match": "dtype: torch.dtype = dtype"}],
        "say": ["Five rows fit at the top of the safe frame."],
        "cues": [{"at": [0, 0.2], "do": "items", "step": 0.2}],
    }
    board = {
        "title": source["title"],
        "review_question": source["review_question"],
        "scenes": [title, heading_three, big_three, heading_five],
    }
    return m, board


def test_list_headers_fit_the_decoded_heading_band(tmp_path: Path) -> None:
    playwright = pytest.importorskip("playwright.sync_api")
    m, board = _list_scenes()
    facts = verify_board(board, m)
    out = tmp_path / "lists"
    render(board, m, facts, out, NoneBackend(), None, keys_only=True, look_name="stripe-editorial")

    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto((out / "player.html").as_uri())
        page.wait_for_function("window.ready === true", timeout=20000)
        page.evaluate("() => document.fonts.ready")
        scenes = page.evaluate("""() => {
          const out = [];
          for (let i = 1; i < window.BOARD.scenes.length; i++) {
            const s = window.BOARD.scenes[i];
            const t = Math.max(s.start + 0.6, Math.min(s.end - 0.6, s.fade[0] - 0.15));
            seek(t);
            const scene = document.querySelectorAll('.scene')[i];
            const rect = (el) => {
              const r = el.getBoundingClientRect();
              return {left: r.left, top: r.top, right: r.right, bottom: r.bottom};
            };
            const list = scene.querySelector('.list');
            const head = list.querySelector('.head');
            const big = list.querySelector('.big');
            const label = list.querySelector('.lbl');
            out.push({
              i,
              cls: list.className,
              head: rect(head),
              big: big ? rect(big) : null,
              label: rect(label),
              text: head.innerText,
              color: getComputedStyle(label).color,
              headBottom: head.getBoundingClientRect().bottom,
            });
          }
          return out;
        }""")
        browser.close()

    assert [s["i"] for s in scenes] == [1, 2, 3]
    assert scenes[0]["text"].strip() == "What the tests pin"
    assert scenes[1]["text"].split() == ["1", "new", "tests"]
    assert scenes[2]["text"].strip() == "Tests updated for 3.11"
    for scene in scenes:
        assert "undefined" not in scene["text"].lower()
        # The offline MP4 check OCRs frame[120:340, 40:1600] for the heading.
        assert scene["head"]["top"] >= 120, scene
        assert scene["head"]["bottom"] <= 340, scene
        assert scene["label"]["left"] >= 40 and scene["label"]["right"] <= 1600, scene
        assert scene["label"]["top"] >= 120 and scene["label"]["bottom"] <= 340, scene
        if scene["big"] is not None:
            assert scene["big"]["left"] >= 40 and scene["big"]["right"] <= 1600, scene
            assert scene["big"]["top"] >= 120 and scene["big"]["bottom"] <= 340, scene
        assert scene["color"] == "rgb(10, 37, 64)", scene


def test_group_columns_share_one_top_and_pills_keep_a_consistent_surface(
    tmp_path: Path,
) -> None:
    playwright = pytest.importorskip("playwright.sync_api")
    m, board = _sample()
    facts = verify_board(board, m)
    out = tmp_path / "groups"
    render(board, m, facts, out, NoneBackend(), None, keys_only=True, look_name="stripe-editorial")

    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto((out / "player.html").as_uri())
        page.wait_for_function("window.ready === true", timeout=20000)
        page.evaluate("() => document.fonts.ready")
        state = page.evaluate("""() => {
          const s = window.BOARD.scenes[3];  // uneven-height three-column groups
          const t = Math.max(s.start + 0.6, Math.min(s.end - 0.6, s.fade[0] - 0.15));
          seek(t);
          const scene = document.querySelectorAll('.scene')[3];
          const rect = (el) => {
            const r = el.getBoundingClientRect();
            return {left: r.left, top: r.top, right: r.right, bottom: r.bottom};
          };
          const groups = [...scene.querySelectorAll('.grp')].map((el) => ({
            top: el.getBoundingClientRect().top,
            box: rect(el),
            title: rect(el.querySelector('.gt')),
            sub: rect(el.querySelector('.gs')),
          }));
          const labels = [...scene.querySelectorAll('.galabel')].map((el) => ({
            text: el.textContent,
            box: rect(el),
          }));
          const pills = [...scene.querySelectorAll('.pill:not(.fly)')].map((el) => ({
            box: rect(el),
            bg: getComputedStyle(el).backgroundColor,
            fill: getComputedStyle(el).backgroundImage,
          }));
          const sparse = window.BOARD.scenes[1];
          seek(Math.max(sparse.start + 0.6, Math.min(sparse.end - 0.6, sparse.fade[0] - 0.15)));
          const sparseScene = document.querySelectorAll('.scene')[1];
          const sparsePills = [...sparseScene.querySelectorAll('.pill:not(.fly)')].map((el) => ({
            bg: getComputedStyle(el).backgroundColor,
            fill: getComputedStyle(el).backgroundImage,
            border: getComputedStyle(el).borderColor,
          }));
          return {groups, labels, pills, sparsePills};
        }""")
        browser.close()

    assert len(state["groups"]) == 3
    tops = [g["top"] for g in state["groups"]]
    assert max(tops) - min(tops) <= 1, tops
    for group, group_pills in zip(
        state["groups"],
        [
            [
                p
                for p in state["pills"]
                if p["box"]["left"] >= g["box"]["left"] and p["box"]["right"] <= g["box"]["right"]
            ]
            for g in state["groups"]
        ],
        strict=True,
    ):
        assert group_pills, group
        first_pill = min(p["box"]["top"] for p in group_pills)
        assert group["sub"]["bottom"] <= first_pill - 15, (group, first_pill)
        assert group["title"]["top"] >= first_pill - 140, (group, first_pill)
        for label in state["labels"]:
            box = label["box"]
            assert (
                box["right"] <= group["box"]["left"]
                or box["left"] >= group["box"]["right"]
                or box["bottom"] <= group["box"]["top"]
                or box["top"] >= group["box"]["bottom"]
            ), (label, group)
    assert len({p["bg"] for p in state["pills"]}) == 1
    assert state["pills"][0]["bg"] == "rgb(230, 240, 255)"
    # Each pill takes its semantic tone over a pale base, so tone fills and borders agree.
    assert len({p["fill"] for p in state["pills"]}) == 3
    assert state["sparsePills"][0]["fill"] == (
        "linear-gradient(rgba(89, 105, 128, 0.118), rgba(89, 105, 128, 0.118))"
    )
    assert len({p["fill"] for p in state["sparsePills"]}) == 3
    assert len({p["border"] for p in state["sparsePills"]}) == 3
    for pill in state["sparsePills"]:
        assert pill["border"].replace("rgb(", "rgba(").replace(")", ", 0.118)") in pill["fill"]
