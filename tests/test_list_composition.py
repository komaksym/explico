"""Short proof lists use the optical-centre editorial layout; long lists stay readable."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from test_group_label_layout import _sample
from xplico.explainer.check import verify_board
from xplico.explainer.render import render
from xplico.explainer.voice import NoneBackend


def _list_board() -> tuple[dict[str, Any], dict[str, Any]]:
    m, source = _sample()
    path = "src/shop.py"
    title = source["scenes"][0]
    short = {
        "type": "list",
        "big": "{tests_added}",
        "label": "new tests",
        "tone": "good",
        "items": [
            {"id": "t1", "text": "empty_value", "cite": f"{path}:8", "tone": "proof"},
            {"id": "t2", "text": "empty_value", "cite": f"{path}:8", "tone": "proof"},
            {"id": "t3", "text": "empty_value", "cite": f"{path}:8", "tone": "change"},
        ],
        "cite": [{"line": f"{path}:8", "match": "tests_pin = empty_value"}],
        "say": ["Three checks pin empty values."],
        "cues": [{"at": [0, 0.15], "do": "items", "step": 0.2}],
    }
    long = {
        "type": "list",
        "heading": "Every edge case stays visible",
        "items": [
            {"id": f"e{i}", "text": "empty_value", "cite": f"{path}:8", "tone": "proof"}
            for i in range(14)
        ],
        "cite": [{"line": f"{path}:8", "match": "tests_pin = empty_value"}],
        "say": ["Fourteen checks pin empty values."],
        "cues": [{"at": [0, 0.1], "do": "items", "step": 0.1}],
    }
    return m, {"title": source["title"], "scenes": [title, short, long]}


def test_short_list_is_optically_centred_and_long_list_stays_in_frame(tmp_path: Path) -> None:
    playwright = pytest.importorskip("playwright.sync_api")
    m, board = _list_board()
    facts = verify_board(board, m)
    out = tmp_path / "lists"
    render(board, m, facts, out, NoneBackend(), None, keys_only=True, look_name="stripe-editorial")
    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto((out / "player.html").as_uri())
        page.wait_for_function("window.ready === true", timeout=20000)
        page.evaluate("() => document.fonts.ready")

        # Short three-item list: centred card stack, large heading and readable rows.
        page.evaluate("t => seek(t)", page.evaluate("() => window.BOARD.scenes[1].end - 0.45"))
        short = page.locator(".scene").nth(1)
        assert "featured" in (short.locator(".list").get_attribute("class") or "")
        style = short.locator(".list .item").first.evaluate(
            "el => ({font: parseFloat(getComputedStyle(el).fontSize), bg: getComputedStyle(el).backgroundColor, radius: getComputedStyle(el).borderRadius})"
        )
        assert style["font"] >= 34
        assert style["bg"] == "rgb(246, 249, 252)"
        assert style["radius"] == "16px"
        geometry = page.evaluate(
            """() => {
              const scene = document.querySelectorAll('.scene')[1];
              const list = scene.querySelector('.list').getBoundingClientRect();
              const head = scene.querySelector('.list .head').getBoundingClientRect();
              const rows = [...scene.querySelectorAll('.list .item')].map(e => e.getBoundingClientRect());
              return {
                list: {x: list.x, y: list.y, w: list.width, h: list.height},
                top: head.top, bottom: rows[rows.length - 1].bottom, count: rows.length,
                rowH: rows[0].height,
              };
            }"""
        )
        assert geometry["count"] == 3
        assert geometry["list"]["x"] == pytest.approx(280, abs=1)
        assert geometry["list"]["w"] == pytest.approx(1360, abs=1)
        assert geometry["rowH"] >= 80
        assert abs((geometry["top"] + geometry["bottom"]) / 2 - 479) <= 8

        # Long fourteen-item list falls back to compact rows, all inside the safe frame.
        page.evaluate("t => seek(t)", page.evaluate("() => window.BOARD.scenes[2].end - 0.45"))
        long = page.evaluate(
            """() => {
              const scene = document.querySelectorAll('.scene')[2];
              const list = scene.querySelector('.list');
              const lr = list.getBoundingClientRect();
              const rows = [...scene.querySelectorAll('.list .item')].map(e => {
                const r = e.getBoundingClientRect();
                return {l: r.left, r: r.right, t: r.top, b: r.bottom, op: getComputedStyle(e).opacity};
              });
              return {cls: list.className, l: lr.left, r: lr.right, t: lr.top, b: lr.bottom, rows};
            }"""
        )
        assert "compact" in long["cls"]
        assert len(long["rows"]) == 14
        assert all(float(row["op"]) > 0.9 for row in long["rows"])
        assert all(
            row["l"] >= 30 and row["r"] <= 1890 and row["t"] >= 96 and row["b"] <= 862
            for row in long["rows"]
        )
        browser.close()
