"""Documented list.heading contract and legacy big/label precedence in the video engine."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from test_group_label_layout import _sample
from xplico.explainer.check import verify_board
from xplico.explainer.render import render
from xplico.explainer.voice import NoneBackend


def _list_board() -> tuple[dict[str, Any], dict[str, Any]]:
    m, board = _sample()
    path = "src/shop.py"
    title = board["scenes"][0]
    heading_only = {
        "type": "list",
        "heading": "What the new tests pin",
        "items": [{"id": "t1", "text": "empty_value", "cite": f"{path}:2"}],
        "cite": [{"line": f"{path}:2", "match": "empty_value = 0"}],
        "say": ["The tests pin empty values."],
        "cues": [{"at": [0, 0.2], "do": "items", "step": 0.2}],
    }
    big_label = {
        "type": "list",
        "heading": "Ignored heading",
        "big": "{tests_added}",
        "label": "new tests",
        "items": [{"id": "t2", "text": "empty_value", "cite": f"{path}:2"}],
        "cite": [{"line": f"{path}:2", "match": "empty_value = 0"}],
        "say": ["The tests pin empty values."],
        "cues": [{"at": [0, 0.2], "do": "items", "step": 0.2}],
    }
    empty = {
        "type": "list",
        "items": [{"id": "t3", "text": "empty_value", "cite": f"{path}:2"}],
        "cite": [{"line": f"{path}:2", "match": "empty_value = 0"}],
        "say": ["The tests pin empty values."],
        "cues": [{"at": [0, 0.2], "do": "items", "step": 0.2}],
    }
    return m, {"title": board["title"], "scenes": [title, heading_only, big_label, empty]}


def test_list_heading_contract_and_big_label_precedence(tmp_path: Path) -> None:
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

        def settled(index: int) -> str:
            page.evaluate(
                "t => seek(t)", page.evaluate("i => window.BOARD.scenes[i].end - 0.45", index)
            )
            return str(page.locator(".scene").nth(index).inner_text())

        heading_text = settled(1)
        assert "What the new tests pin" in heading_text
        assert "undefined" not in heading_text

        big_text = settled(2)
        assert "new tests" in big_text
        assert "Ignored heading" not in big_text
        assert "undefined" not in big_text
        assert page.locator(".scene").nth(2).locator(".list .big").inner_text() == "1"

        empty_text = settled(3)
        assert "empty_value" in empty_text
        assert "undefined" not in empty_text
        assert page.locator(".scene").nth(3).locator(".list .head").inner_text().strip() == ""
        browser.close()
