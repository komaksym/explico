"""Offline Stripe Editorial typography: bundled fonts, real loads, and review graphic."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from test_stripe_editorial_style import _review_brief, _tiny

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src" / "xplico" / "explainer" / "assets"
FONTS = ASSETS / "fonts"
FONT_FILES = {
    "Plus Jakarta Sans": "plus-jakarta-sans-latin.woff2",
    "JetBrains Mono": "jetbrains-mono-latin.woff2",
}
LICENSE_FILES = {
    "OFL-PlusJakartaSans.txt": "Copyright 2020 The Plus Jakarta Sans Project Authors",
    "OFL-JetBrainsMono.txt": "Copyright 2020 The JetBrains Mono Project Authors",
}


def test_offline_fonts_and_redistribution_licenses_are_bundled() -> None:
    for name in FONT_FILES.values():
        font = FONTS / name
        assert font.is_file(), f"missing bundled font {font}"
        data = font.read_bytes()
        assert data.startswith(b"wOF2"), f"{name} is not a WOFF2 font"
        assert len(data) > 10_000, f"{name} looks empty or truncated"

    for name, copyright_line in LICENSE_FILES.items():
        text = (FONTS / name).read_text(encoding="utf-8")
        assert copyright_line in text
        assert "SIL OPEN FONT LICENSE Version 1.1" in text


def test_font_face_css_embeds_both_fonts_without_network() -> None:
    from xplico.fonts import font_face_css

    css = font_face_css()
    assert css.count("@font-face") == 2
    assert 'font-family: "Plus Jakarta Sans"' in css
    assert 'font-family: "JetBrains Mono"' in css
    assert "font-weight: 200 800" in css
    assert "font-weight: 100 800" in css
    assert css.count("src: url(data:font/woff2;base64,") == 2
    assert "http://" not in css and "https://" not in css


def test_engine_css_uses_editorial_font_tokens_not_fallback_families() -> None:
    engine = (ASSETS / "engine.css").read_text()
    for stale in ("Charter", "Georgia", "system-ui", "Arial"):
        assert stale not in engine, f"stale fallback family {stale!r} in engine.css"
    kicker = re.search(r"\.kicker\s*\{([^}]*)\}", engine)
    assert kicker is not None
    assert "text-transform: uppercase" not in kicker.group(1)
    assert "letter-spacing: 0.22em" not in kicker.group(1)
    title = re.search(r"\.ptitle\s*\{([^}]*)\}", engine)
    assert title is not None
    assert "var(--sans)" in title.group(1)
    assert re.search(r"font:\s*300\s+", title.group(1))


def test_player_page_and_review_graphic_embed_offline_fonts(tmp_path: Path) -> None:
    from xplico.explainer import render as explainer_render
    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.voice import NoneBackend
    from xplico.presentation import review_graphic

    m, board = _tiny()
    facts = verify_board(board, m)
    out = tmp_path / "offline-typography"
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
    review_html = review_graphic.render_html(_review_brief())

    for label, markup in (
        ("player.html", (out / "player.html").read_text()),
        ("page.html", (out / "page.html").read_text()),
        ("review_graphic", review_html),
    ):
        assert "@font-face" in markup, label
        assert 'font-family: "Plus Jakarta Sans"' in markup, label
        assert 'font-family: "JetBrains Mono"' in markup, label
        assert "src: url(data:font/woff2;base64," in markup, label
        head = markup.split("</style>", 1)[0]
        assert "http://" not in head and "https://" not in head, label
        for notice in (
            "Copyright 2020 The Plus Jakarta Sans Project Authors",
            "Copyright 2020 The JetBrains Mono Project Authors",
            "SIL OPEN FONT LICENSE Version 1.1",
        ):
            assert notice in markup, (label, notice)
        for stale in ("Charter", "Georgia", "Times New Roman", "Arial", "Helvetica"):
            assert stale not in markup, (label, stale)

    h1 = re.search(r"h1\s*\{([^}]*)\}", review_html)
    assert h1 is not None
    assert "var(--sans)" in h1.group(1)
    assert re.search(r"font:\s*300\s+", h1.group(1))


def test_player_and_page_render_custom_loaded_fonts_offline(tmp_path: Path) -> None:
    playwright = pytest.importorskip("playwright.sync_api")
    from xplico.explainer import render as explainer_render
    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.voice import NoneBackend

    m, board = _tiny()
    facts = verify_board(board, m)
    out = tmp_path / "loaded-fonts"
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

    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        try:
            for name, ready in (
                ("player.html", "window.ready === true"),
                ("page.html", "window.xplicoPage !== undefined"),
            ):
                context = browser.new_context(viewport={"width": 1440, "height": 900}, offline=True)
                page = context.new_page()
                page.goto((out / name).as_uri())
                page.wait_for_function(ready, timeout=15000)
                page.evaluate("() => document.fonts.ready")
                if name == "player.html":
                    page.evaluate("() => window.seek(window.BOARD.scenes[0].end - 0.4)")
                cdp = context.new_cdp_session(page)
                cdp.send("DOM.enable")
                cdp.send("CSS.enable")
                root = cdp.send("DOM.getDocument", {"depth": -1})["root"]["nodeId"]

                if name == "player.html":
                    title_sel, mono_sel = ".ptitle span span", ".eheader"
                    expected = {"fontWeight": "300", "transform": "none"}
                    title = page.locator(".ptitle").evaluate(
                        "el => ({family: getComputedStyle(el).fontFamily, "
                        "weight: getComputedStyle(el).fontWeight})"
                    )
                    kicker = page.locator(".kicker").evaluate(
                        "el => getComputedStyle(el).textTransform"
                    )
                    assert expected["transform"] == kicker
                else:
                    title_sel, mono_sel = ".pg-head h1", ".pg-head code"
                    title = page.locator(".pg-head h1").evaluate(
                        "el => ({family: getComputedStyle(el).fontFamily, "
                        "weight: getComputedStyle(el).fontWeight, "
                        "size: getComputedStyle(el).fontSize})"
                    )
                    assert title["size"] == "38px"
                assert "Plus Jakarta Sans" in title["family"], (name, title)
                assert title["weight"] == "300", (name, title)

                for selector, family in (
                    (title_sel, "Plus Jakarta Sans"),
                    (mono_sel, "JetBrains Mono"),
                ):
                    node = cdp.send("DOM.querySelector", {"nodeId": root, "selector": selector})[
                        "nodeId"
                    ]
                    assert node, (name, selector)
                    fonts = cdp.send("CSS.getPlatformFontsForNode", {"nodeId": node})["fonts"]
                    assert any(
                        font["familyName"] == family and font["isCustomFont"] for font in fonts
                    ), (name, selector, fonts)

                loaded = page.evaluate(
                    "() => [...document.fonts].filter(f => f.status === 'loaded')"
                    ".map(f => f.family.replace(/['\\\"]/g, ''))"
                )
                assert "Plus Jakarta Sans" in loaded, (name, loaded)
                assert "JetBrains Mono" in loaded, (name, loaded)
                context.close()
        finally:
            browser.close()


def test_review_graphic_html_loads_custom_fonts_offline() -> None:
    playwright = pytest.importorskip("playwright.sync_api")
    from xplico.fonts import FONT_WAIT_JS
    from xplico.presentation import review_graphic

    html = review_graphic.render_html(_review_brief())
    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        try:
            context = browser.new_context(viewport={"width": 1920, "height": 1080}, offline=True)
            page = context.new_page()
            page.set_content(html)
            page.evaluate(FONT_WAIT_JS)
            cdp = context.new_cdp_session(page)
            cdp.send("DOM.enable")
            cdp.send("CSS.enable")
            root = cdp.send("DOM.getDocument", {"depth": -1})["root"]["nodeId"]
            for selector, family in (
                ("h1", "Plus Jakarta Sans"),
                ("b", "JetBrains Mono"),
                ("code", "JetBrains Mono"),
                ("footer", "Plus Jakarta Sans"),
            ):
                node = cdp.send("DOM.querySelector", {"nodeId": root, "selector": selector})[
                    "nodeId"
                ]
                assert node, selector
                fonts = cdp.send("CSS.getPlatformFontsForNode", {"nodeId": node})["fonts"]
                assert any(
                    font["familyName"] == family and font["isCustomFont"] for font in fonts
                ), (selector, fonts)
            heading = page.locator("h1").evaluate(
                "el => ({weight: getComputedStyle(el).fontWeight, "
                "family: getComputedStyle(el).fontFamily})"
            )
            assert heading["weight"] == "300", heading
            assert "Plus Jakarta Sans" in heading["family"], heading
            context.close()
        finally:
            browser.close()


def test_review_graphic_draw_uses_loaded_fonts_and_passes_ocr_gate(tmp_path: Path) -> None:
    from xplico.presentation import review_graphic
    from xplico.presentation.infographic import gate

    info = _review_brief()
    png = tmp_path / "offline-review.png"
    review_graphic.draw(info, png)
    assert png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert gate(png, info).verdict == "pass"


def test_font_license_notice_carries_both_complete_ofl_licenses() -> None:
    from xplico.fonts import font_license_notice

    notice = font_license_notice()
    assert notice.startswith('<template id="xplico-font-licenses">')
    assert notice.count("SIL OPEN FONT LICENSE Version 1.1") == 2
    assert "Copyright 2020 The Plus Jakarta Sans Project Authors" in notice
    assert "Copyright 2020 The JetBrains Mono Project Authors" in notice
    assert notice.count("TERMINATION") == 2


def test_review_graphic_footer_numbers_use_monospaced_slashed_zero() -> None:
    from test_stripe_editorial_style import _review_brief
    from xplico.presentation import review_graphic

    html = review_graphic.render_html(_review_brief())
    assert '<span class="num">2</span>' in html
    assert '<span class="num">3</span>' in html
    assert (
        ".num { color:inherit; font-family:var(--mono); font-size:inherit; "
        "font-variant-numeric: slashed-zero }"
    ) in html
    assert "h1, h2, .literal, b, code { font-variant-ligatures:none }" in html
    assert "letter-spacing:-0.03em; height:148px" not in html
