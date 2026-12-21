"""Unified Stripe Editorial style contract across current Xplico artifacts."""

from __future__ import annotations

import inspect
from pathlib import Path
from typing import Any

import pytest

from map_sample import shop_map
from xplico.explainer import render as explainer_render
from xplico.explainer.check import verify_board
from xplico.explainer.page import render_page
from xplico.explainer.themes import LOOKS, look
from xplico.explainer.voice import NoneBackend
from xplico.identity import to_jsonable
from xplico.presentation import comment, review_graphic
from xplico.presentation.infographic import BriefLine, InfographicBrief, Relation, gate
from xplico.styles import (
    CSS_TOKENS,
    STRIPE_EDITORIAL,
    EditorialPalette,
    select_infographic_layout,
)
from xplico.tones import key_pairs

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src" / "xplico" / "explainer" / "assets"

CANONICAL_TOKENS = (
    "#ffffff",
    "#f6f9fc",
    "#e3e8ee",
    "#cbd5e1",
    "#0a2540",
    "#273951",
    "#596980",
    "#635bff",
    "#533afd",
    "#0b4f8a",
    "#f0f7ff",
    "#0f6938",
    "#eefaf3",
    "#b42334",
    "#fdf1f2",
    "#0a6640",
    "#9a3412",
    "#5a6c84",
    "Plus Jakarta Sans",
    "JetBrains Mono",
)

STALE_DARK_TOKENS = (
    "#0E1320",
    "#121828",
    "#0A0F1A",
    "#ECEFF4",
    "#F0AC5F",
    "#E69F00",
    "#58C4DD",
    "#56B4E9",
    "#83C167",
    "#009E73",
    "#FC6255",
    "#D55E00",
    "#08090c",
    "#0e1015",
)


def _tiny() -> tuple[dict[str, Any], dict[str, Any]]:
    path = "src/oracle.py"
    lines = ["if status == 404:", '    return "not_found"', '    log("404")']
    m: dict[str, Any] = {
        "pr": "o/r#1",
        "title": "Handle a missing reference",
        "author": "ann",
        "base_sha": "1" * 40,
        "head_sha": "2" * 40,
        "files": [
            {
                "path": path,
                "kind": "code",
                "status": "modified",
                "added": 3,
                "removed": 0,
                "hunks": [
                    {
                        "old_start": 1,
                        "new_start": 1,
                        "lines": [
                            {"op": "+", "new": n + 1, "old": None, "text": text}
                            for n, text in enumerate(lines)
                        ],
                    }
                ],
            }
        ],
        "symbols": [],
        "edges": [],
        "tour": [],
        "brief": {
            "files": [{"path": path, "kind": "code", "added": 3, "removed": 0}],
            "checks": [],
            "look_first": [],
            "mismatches": [],
        },
    }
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
                        "items": [{"id": "a0", "text": "404"}],
                    },
                    {
                        "id": "g1",
                        "title": "Target",
                        "sub": "after the run",
                        "col": 1,
                        "row": True,
                        "items": [{"id": "a1", "text": "not_found"}],
                    },
                ],
                "cite": [
                    {"line": path + ":1", "match": "404"},
                    {"line": path + ":2", "match": "not_found"},
                ],
                "say": ["A missing code now returns a named result."],
                "cues": [],
            },
        ]
    }
    return m, board


def _review_brief() -> InfographicBrief:
    return InfographicBrief(
        "Discount codes now apply at checkout, before tax.",
        (
            BriefLine("headline", "Discount codes now apply at checkout, before tax."),
            BriefLine("legend", "What changes"),
            BriefLine("node", "Cart"),
            BriefLine("item", "Subtotal only"),
            BriefLine("node", "Checkout"),
            BriefLine("item", "Discount then tax"),
            BriefLine("label", "Where to review"),
            BriefLine("panel", "Does checkout apply the code first?"),
            BriefLine("row", "cart.py:14"),
            BriefLine("footer", "Partial coverage · Scenes cite 2 of 3 changed files"),
            BriefLine("note", "Generated locally by Xplico"),
        ),
        (Relation("Cart", "Checkout", "flow"),),
        mode="review",
    )


def test_styles_module_exposes_canonical_stripe_editorial_tokens() -> None:
    assert isinstance(STRIPE_EDITORIAL, EditorialPalette)
    assert STRIPE_EDITORIAL.name == "stripe-editorial"
    assert STRIPE_EDITORIAL.color_scheme == "light"
    assert STRIPE_EDITORIAL.canvas == "#ffffff"
    assert STRIPE_EDITORIAL.canvas_soft == "#f6f9fc"
    assert STRIPE_EDITORIAL.hairline == "#e3e8ee"
    assert STRIPE_EDITORIAL.hairline_strong == "#cbd5e1"
    assert STRIPE_EDITORIAL.ink == "#0a2540"
    assert STRIPE_EDITORIAL.ink_2 == "#273951"
    assert STRIPE_EDITORIAL.ink_mute == "#596980"
    assert STRIPE_EDITORIAL.primary == "#635bff"
    assert STRIPE_EDITORIAL.primary_deep == "#533afd"
    assert STRIPE_EDITORIAL.primary_tint == "rgba(99, 91, 255, 0.08)"
    assert STRIPE_EDITORIAL.part_blue == "#0b4f8a"
    assert STRIPE_EDITORIAL.part_blue_soft == "#f0f7ff"
    assert STRIPE_EDITORIAL.add_ink == "#0f6938"
    assert STRIPE_EDITORIAL.add_bg == "#eefaf3"
    assert STRIPE_EDITORIAL.del_ink == "#b42334"
    assert STRIPE_EDITORIAL.del_bg == "#fdf1f2"
    assert "Plus Jakarta Sans" in STRIPE_EDITORIAL.sans
    assert "JetBrains Mono" in STRIPE_EDITORIAL.mono
    assert STRIPE_EDITORIAL.syntax.keyword == "#533afd"
    assert STRIPE_EDITORIAL.syntax.function == "#0b4f8a"
    assert STRIPE_EDITORIAL.syntax.string == "#0a6640"
    assert STRIPE_EDITORIAL.syntax.comment == "#5a6c84"
    assert STRIPE_EDITORIAL.syntax.number == "#9a3412"

    assert CSS_TOKENS["--canvas"] == "#ffffff"
    assert CSS_TOKENS["--ink"] == "#0a2540"
    assert CSS_TOKENS["--primary"] == "#635bff"
    root_block = STRIPE_EDITORIAL.css_root_block()
    assert ":root" in root_block
    assert "color-scheme: light;" in root_block
    assert "--canvas: #ffffff;" in root_block
    assert "--primary: #635bff;" in root_block
    payload = STRIPE_EDITORIAL.as_dict()
    assert payload["name"] == "stripe-editorial"
    assert payload["syntax"] == {
        "keyword": "#533afd",
        "function": "#0b4f8a",
        "string": "#0a6640",
        "comment": "#5a6c84",
        "number": "#9a3412",
    }


def test_select_infographic_layout_rules() -> None:
    assert select_infographic_layout() == "structural-breakdown"
    assert (
        select_infographic_layout(subsystem_count=4, file_count=18, single_axis=False)
        == "structural-breakdown"
    )
    assert (
        select_infographic_layout(subsystem_count=1, file_count=2, single_axis=True)
        == "binary-comparison"
    )
    assert (
        select_infographic_layout(subsystem_count=2, file_count=6, single_axis=True)
        == "binary-comparison"
    )
    assert (
        select_infographic_layout(subsystem_count=4, file_count=12, single_axis=True)
        == "structural-breakdown"
    )
    assert (
        select_infographic_layout(subsystem_count=5, file_count=20, comparison_mode=True)
        == "binary-comparison"
    )


def test_explain_render_page_and_preview_default_to_stripe_editorial(tmp_path: Path) -> None:
    from xplico.cli import build_parser

    m, board = _tiny()
    facts = verify_board(board, m)
    out = tmp_path / "default-look"
    explainer_render.render(board, m, facts, out, NoneBackend(), None, keys_only=True)
    duration = float(board["scenes"][-1]["end"])
    render_page(board, m, out, duration, has_video=False)
    player = (out / "player.html").read_text()
    page_html = (out / "page.html").read_text()
    for label, markup in (("player.html", player), ("page.html", page_html)):
        assert "--xplico-look: stripe-editorial" in markup, label
        for token in ("#ffffff", "#f6f9fc", "#0a2540", "#635bff"):
            assert token in markup, (label, token)
    assert "<meta name='color-scheme' content='light'>" in page_html

    explain_args = build_parser().parse_args(["explain", "--source", "fixture:shop"])
    assert explain_args.look == "stripe-editorial"
    preview_args = build_parser().parse_args(["board", "preview", "board.json"])
    assert preview_args.look == "stripe-editorial"


def test_editorial_look_is_registered_light_and_base_css_uses_stripe_tokens() -> None:
    theme = look("stripe-editorial")
    assert theme.label == "Stripe Editorial"
    assert theme.color_scheme == "light"
    assert theme.ink == "stripe-editorial"
    assert "--xplico-look: stripe-editorial" in theme.css()
    assert LOOKS["dark"].color_scheme == "dark"
    assert LOOKS["sorting"].color_scheme == "dark"

    engine = (ASSETS / "engine.css").read_text()
    page = (ASSETS / "page.css").read_text()
    for label, css in (("engine.css", engine), ("page.css", page)):
        for token in ("#ffffff", "#f6f9fc", "#e3e8ee", "#0a2540", "#596980", "#635bff"):
            assert token in css, f"missing {token!r} in {label}"
        for stale in ("#0E1320", "#121828", "#0E1015", "#ECEFF4", "#F0AC5F", "#58C4DD", "#FC6255"):
            assert stale not in css, f"stale dark token {stale!r} in {label}"
    for token in ("color-scheme: light", "Plus Jakarta Sans", "JetBrains Mono", "#533afd"):
        assert token in engine
    assert "--xplico-look" not in engine, "only the selected look theme writes the look marker"

    got = [color for _, color in key_pairs("stripe-editorial")]
    assert got == [
        STRIPE_EDITORIAL.del_ink,
        STRIPE_EDITORIAL.primary,
        STRIPE_EDITORIAL.part_blue,
        STRIPE_EDITORIAL.add_ink,
        STRIPE_EDITORIAL.ink_mute,
    ]


def test_player_and_page_use_stripe_editorial_tokens_and_light_scheme(
    tmp_path: Path,
) -> None:
    playwright = pytest.importorskip("playwright.sync_api")
    m, board = _tiny()
    facts = verify_board(board, m)
    out = tmp_path / "stripe"
    explainer_render.render(
        board,
        m,
        facts,
        out,
        NoneBackend(),
        None,
        keys_only=True,
        look_name="stripe-editorial",
    )
    duration = float(board["scenes"][-1]["end"])
    render_page(board, m, out, duration, has_video=False, look_name="stripe-editorial")
    player = (out / "player.html").read_text()
    page_html = (out / "page.html").read_text()

    for label, markup in (("player.html", player), ("page.html", page_html)):
        for token in CANONICAL_TOKENS:
            assert token in markup, f"missing {token!r} in {label}"
        for stale in STALE_DARK_TOKENS:
            assert stale not in markup, f"stale dark token {stale!r} in {label}"

    assert "window.BOARD" in player
    assert "window.XPLICO_KEY" in player
    assert "window.ready = true" in player
    assert "--xplico-look: stripe-editorial" in player
    assert "<meta name='color-scheme' content='light'>" in page_html
    assert "--xplico-look: stripe-editorial" in page_html

    with playwright.sync_playwright() as driver:
        try:
            browser = driver.chromium.launch()
        except Exception as error:  # noqa: BLE001
            pytest.skip(f"Chromium cannot launch here: {str(error).splitlines()[0]}")
        try:
            p1 = browser.new_page(viewport={"width": 1920, "height": 1080})
            p1.goto((out / "player.html").as_uri())
            p1.wait_for_function("window.ready === true", timeout=15000)
            p1_colors = p1.evaluate(
                """() => {
                  const body = getComputedStyle(document.body);
                  const root = getComputedStyle(document.documentElement);
                  const title = document.querySelector('.ptitle');
                  const kicker = document.querySelector('.kicker');
                  return {
                    bg: body.backgroundColor,
                    color: body.color,
                    title: title ? getComputedStyle(title).color : null,
                    kicker: kicker ? getComputedStyle(kicker).color : null,
                    bgVar: root.getPropertyValue('--xplico-bg').trim(),
                    textVar: root.getPropertyValue('--xplico-text').trim(),
                  };
                }"""
            )
            p2 = browser.new_page(viewport={"width": 1280, "height": 900})
            p2.goto((out / "page.html").as_uri())
            p2.wait_for_function("window.xplicoPage !== undefined", timeout=15000)
            p2.locator("#strip button").nth(1).click()
            p2.wait_for_function(
                "document.querySelectorAll('#scale .grp').length === 2", timeout=15000
            )
            p2_colors = p2.evaluate(
                """() => {
                  const body = getComputedStyle(document.body);
                  const root = getComputedStyle(document.documentElement);
                  const heading = document.querySelector('.pg-head h1');
                  const link = document.querySelector('.pg-head a');
                  const swatches = [...document.querySelectorAll('.pg-key-i i')]
                    .map(i => getComputedStyle(i).backgroundColor);
                  return {
                    bg: body.backgroundColor,
                    color: body.color,
                    heading: heading ? getComputedStyle(heading).color : null,
                    link: link ? getComputedStyle(link).color : null,
                    swatches,
                    bgVar: root.getPropertyValue('--xplico-bg').trim(),
                    textVar: root.getPropertyValue('--xplico-text').trim(),
                    primary: root.getPropertyValue('--primary').trim(),
                  };
                }"""
            )
        finally:
            browser.close()

    assert p1_colors["bg"] == "rgb(255, 255, 255)"
    assert p1_colors["color"] == "rgb(10, 37, 64)"
    assert p1_colors["title"] == "rgb(10, 37, 64)"
    assert p1_colors["kicker"] == "rgb(99, 91, 255)"
    assert p1_colors["bgVar"] == "#ffffff"
    assert p1_colors["textVar"] == "#0a2540"
    assert p2_colors["bg"] == "rgb(255, 255, 255)"
    assert p2_colors["color"] == "rgb(10, 37, 64)"
    assert p2_colors["heading"] == "rgb(10, 37, 64)"
    assert p2_colors["link"] == "rgb(99, 91, 255)"
    assert p2_colors["bgVar"] == "#ffffff"
    assert p2_colors["textVar"] == "#0a2540"
    assert p2_colors["primary"] == "#635bff"
    expected_swatches = [
        "rgb({}, {}, {})".format(*(int(color[i : i + 2], 16) for i in (1, 3, 5)))
        for _, color in key_pairs("stripe-editorial")
    ]
    assert p2_colors["swatches"] == expected_swatches


def test_video_render_requests_light_color_scheme() -> None:
    source = inspect.getsource(explainer_render._record_async)
    assert 'color_scheme="light"' in source
    assert 'color_scheme="dark"' not in source


def test_comment_and_review_graphic_use_stripe_editorial_palette(tmp_path: Path) -> None:
    m = dict(to_jsonable(shop_map()))
    text = comment.render_comment(m)
    block = comment.mermaid_block(m)
    assert comment.check_mermaid(block) == []
    for token in (
        STRIPE_EDITORIAL.add_bg,
        STRIPE_EDITORIAL.add_ink,
        STRIPE_EDITORIAL.del_bg,
        STRIPE_EDITORIAL.del_ink,
        STRIPE_EDITORIAL.ink,
        STRIPE_EDITORIAL.primary,
    ):
        assert token in text, f"missing {token!r} in comment.md"
    for old_dark in ("#3fd68a", "#f4676f", "#f2b33d", "#123626", "#3a2b10", "#3d1a1d", "#eceef3"):
        assert old_dark not in text, f"unexpected dark palette {old_dark!r} in comment.md"

    info = _review_brief()
    html = review_graphic.render_html(info)
    for token in (
        "#ffffff",
        "#f6f9fc",
        "#e3e8ee",
        "#0a2540",
        "#273951",
        "#596980",
        "#635bff",
        "#0b4f8a",
        "#0f6938",
        "#b42334",
        "#eefaf3",
        "#fdf1f2",
        "Plus Jakarta Sans",
        "JetBrains Mono",
    ):
        assert token in html, f"missing {token!r} in review infographic HTML"
    for old in ("#f6f9fa", "#10293e", "#106955", "#146865", "#245488", "#14384e", "#d5e7ee"):
        assert old not in html, f"unexpected legacy color {old!r} in review infographic HTML"
    png = tmp_path / "review.png"
    review_graphic.draw(info, png)
    assert png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert gate(png, info).verdict == "pass"


def test_sorting_and_dark_looks_keep_their_own_palette(tmp_path: Path) -> None:
    m, board = _tiny()
    facts = verify_board(board, m)
    explainer_render.render(
        board,
        m,
        facts,
        tmp_path / "prepared",
        NoneBackend(),
        None,
        keys_only=True,
        look_name="stripe-editorial",
    )
    duration = float(board["scenes"][-1]["end"])
    for name in ("sorting", "dark"):
        target = tmp_path / name
        render_page(board, m, target, duration, has_video=False, look_name=name)
        markup = (target / "page.html").read_text()
        assert f"--xplico-look: {name}" in markup
        assert markup.count(f"--xplico-look: {name}") == 1
    sorting = (tmp_path / "sorting" / "page.html").read_text()
    dark = (tmp_path / "dark" / "page.html").read_text()
    assert "#000000" in sorting
    assert "#0E1320" in dark
    assert "<meta name='color-scheme' content='dark'>" in sorting
    assert "<meta name='color-scheme' content='dark'>" in dark
