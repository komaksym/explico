"""Sorting (3Blue1Brown geometric System View) look: registration, CLI, SVG primitives, and transitions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from prc.cli import build_parser
from prc.explainer.themes import LOOKS, look
from prc.tones import SORTING, TONES, key_pairs


def _sorting_board() -> tuple[dict[str, Any], dict[str, Any]]:
    """Minimal System View board with pipeline, gate/check, and error/bin groups + an arrow."""
    m: dict[str, Any] = {
        "pr": "acme/demo#42",
        "url": "https://github.com/acme/demo/pull/42",
        "title": "Add structured error sorting",
        "author": "alice",
        "base_sha": "1111111111111111111111111111111111111111",
        "head_sha": "2222222222222222222222222222222222222222",
        "brief": {
            "files": [{"path": "loader.py", "kind": "code", "added": 4, "removed": 1}],
            "checks": [],
            "mismatches": [],
            "look_first": [],
        },
        "files": [
            {
                "path": "loader.py",
                "kind": "code",
                "status": "modified",
                "language": "python",
                "added": 4,
                "removed": 1,
                "hunks": [
                    {
                        "old_start": 1,
                        "new_start": 1,
                        "lines": [
                            {"op": "+", "old": None, "new": 1, "text": "def load_file():"},
                            {"op": "+", "old": None, "new": 2, "text": "def check_jobs():"},
                            {
                                "op": "+",
                                "old": None,
                                "new": 3,
                                "text": "class ReadError(Exception):",
                            },
                            {"op": "+", "old": None, "new": 4, "text": "    pass"},
                        ],
                    }
                ],
            }
        ],
        "symbols": [],
        "edges": [],
    }
    board: dict[str, Any] = {
        "name": "sorting-test",
        "scenes": [
            {
                "type": "title",
                "kicker": "Merged pull request",
                "say": ["This change routes loader failures into typed error bins."],
            },
            {
                "type": "groups",
                "groups": [
                    {
                        "id": "g_pipe",
                        "title": "compose loader",
                        "sub": "loader.py: reads the stack file",
                        "col": 0,
                        "row": True,
                        "items": [{"id": "i_load", "text": "load_file"}],
                    },
                    {
                        "id": "g_gate",
                        "title": "init job check",
                        "sub": "loader.py: checks each job",
                        "col": 1,
                        "row": True,
                        "items": [{"id": "i_chk", "text": "check_jobs"}],
                    },
                    {
                        "id": "g_bin",
                        "title": "compose errors",
                        "sub": "loader.py: typed error bin",
                        "col": 2,
                        "row": True,
                        "items": [
                            {
                                "id": "i_err",
                                "text": "ReadError",
                                "kind": "slot",
                                "label": "added by this PR",
                            },
                        ],
                    },
                ],
                "cite": [
                    {"line": "loader.py:1", "match": "def load_file"},
                    {"line": "loader.py:2", "match": "def check_jobs"},
                    {"line": "loader.py:3", "match": "class ReadError"},
                ],
                "say": ["The loader checks each job and routes failures to the error bin."],
                "cues": [
                    {
                        "at": "checks each job",
                        "do": "arrow",
                        "from": "g_pipe",
                        "to": "g_gate",
                        "label": "checks init jobs",
                    },
                    {
                        "at": "routes failures",
                        "do": "arrow",
                        "from": "g_gate",
                        "to": "g_bin",
                        "label": "returns one type",
                    },
                    {"at": "error bin", "do": "fill", "ids": ["i_err"]},
                ],
            },
        ],
    }
    return m, board


def test_authored_diagram_routes_and_copies_only_selected_blocks(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from prc.explainer.check import verify_board
    from prc.explainer.page import render_page
    from prc.explainer.render import render
    from prc.explainer.voice import NoneBackend

    m, board = _sorting_board()
    scene = board["scenes"][1]
    scene["diagram"] = {
        "heading": "Which jobs run?",
        "parts": [
            {"kind": "streams", "x": 140, "y": 510, "colors": ["blue", "gold", "green", "text"]},
            {"kind": "chip", "x": 890, "y": 510, "label": "Join", "color": "gold"},
            {"kind": "flow", "path": "M1010 510H1240", "at": "checks each job"},
            {
                "kind": "selection",
                "x": 1300,
                "y": 360,
                "count": 5,
                "selected": [1, 3],
                "copy": 1.5,
                "label": "Pages",
                "target": "Retry",
            },
            {"kind": "label", "x": 950, "y": 800, "text": "Slow path", "at": "routes failures"},
        ],
    }
    render(board, m, verify_board(board, m), tmp_path, NoneBackend(), None, keys_only=True)
    render_page(board, m, tmp_path, board["duration"], has_video=False)
    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto((tmp_path / "player.html").as_uri())
        page.wait_for_function("window.ready === true")
        page.evaluate("seek(window.BOARD.scenes[1].start + 1)")
        diagram = page.locator(".scene").nth(1)
        labels = diagram.text_content() or ""
        assert "Which jobs run?" in labels
        assert "compose loader" not in labels
        slow = diagram.get_by_text("Slow path")
        opacity = "el => getComputedStyle(el.parentNode).opacity"
        assert slow.evaluate(opacity) == "0"
        tokens = diagram.locator("[data-sorting-token]")
        positions = """els => els.filter(e => Number(e.getAttribute('opacity')) > 0)
            .map(e => e.getBoundingClientRect().x)"""
        first = tokens.evaluate_all(positions)
        assert len(first) >= 4
        page.evaluate("seek(window.BOARD.scenes[1].start + 2.4)")
        assert tokens.evaluate_all(positions) != first
        page.evaluate("seek(window.BOARD.scenes[1].fade[0] - 0.1)")
        assert slow.evaluate(opacity) == "1"
        copies = diagram.locator("rect").evaluate_all(
            """els => els.filter(e => e.getBoundingClientRect().y > 570
                && +e.getAttribute('fill-opacity') > .5).map(e => e.getBoundingClientRect().x)"""
        )
        assert copies == [1380, 1540]
        page.screenshot(path=tmp_path / "diagram.png")
        page.evaluate("seek(window.BOARD.scenes[1].start + 1)")
        assert tokens.evaluate_all(positions) == first
        assert slow.evaluate(opacity) == "0"
        page.goto((tmp_path / "page.html").as_uri())
        page.locator("#next").click()
        assert page.locator("#scale").get_by_text("Which jobs run?").is_visible()
        page.get_by_text("View diff · load_file", exact=True).click(timeout=2000)
        assert "def load_file()" in page.locator("#panel-diff .hk-hit").inner_text()
        page.screenshot(path=tmp_path / "diagram-source.png")
        browser.close()


def test_sorting_look_registered_and_accepted_by_cli() -> None:
    assert "sorting" in LOOKS
    theme = look("sorting")
    assert theme.ink == "sorting"
    assert theme.color_scheme == "dark"
    css = theme.css()
    assert "--prc-look: sorting" in css
    assert "#000000" in css

    pairs = key_pairs("sorting")
    assert [c for _, c in pairs] == [SORTING[tone] for tone in TONES]

    args = build_parser().parse_args(["explain", "--source", "fixture:shop"])
    assert args.look == "sorting"

    explicit_dark = build_parser().parse_args(
        ["explain", "--source", "fixture:shop", "--look", "dark"]
    )
    assert explicit_dark.look == "dark"

    preview_args = build_parser().parse_args(["board", "preview", "board.json"])
    assert preview_args.look == "sorting"


def test_sorting_renders_geometric_primitives_and_seek_safe_tokens(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from prc.explainer.check import verify_board
    from prc.explainer.page import render_page
    from prc.explainer.render import render
    from prc.explainer.voice import NoneBackend

    m, board = _sorting_board()
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True, look_name="sorting")
    render_page(board, m, tmp_path, board["duration"], has_video=False, look_name="sorting")

    scene1 = board["scenes"][1]
    t_mid = (scene1["start"] + scene1["end"]) / 2
    t_later = min(scene1["end"] - 0.5, t_mid + 0.6)

    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto((tmp_path / "player.html").as_uri())
        page.wait_for_function("window.ready === true")

        bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
        assert bg == "rgb(0, 0, 0)"

        # Verify zero overlap across the scene 0 -> scene 1 transition boundary.
        cut = float(scene1["start"])
        both = []
        for k in range(31):
            t = cut - 0.6 + k * 0.04
            shown = page.evaluate(
                f"seek({t}), [...document.querySelectorAll('.scene')]"
                ".map(s => parseFloat(s.style.opacity) || 0).filter(o => o > 0.02).length"
            )
            if shown > 1:
                both.append(round(t, 2))
        assert both == [], f"two scenes visible at once under sorting look at {both}"

        # Inspect geometric SVG primitives in System View scene 1.
        shapes = page.evaluate(
            f"""seek({t_mid}), ({{
                rects: document.querySelectorAll('[data-sorting-shape="node"] rect').length,
                diamonds: document.querySelectorAll('[data-sorting-shape="diamond"] polygon').length,
                bins_path: document.querySelectorAll('[data-sorting-shape="bin"] path').length,
                bins_ellipse: document.querySelectorAll('[data-sorting-shape="bin"] ellipse').length,
                tokens: document.querySelectorAll('[data-sorting-token="1"]').length,
            }})"""
        )
        assert shapes["rects"] >= 1
        assert shapes["diamonds"] >= 1
        assert shapes["bins_path"] >= 1
        assert shapes["bins_ellipse"] >= 1
        assert shapes["tokens"] >= 1

        # Verify seek-safe animated token motion: moves between t_mid and t_later, returns identically on re-seek.
        pos_a = page.evaluate(
            f"seek({t_mid}), [...document.querySelectorAll('[data-sorting-token=\"1\"]')].map(e => e.getAttribute('transform'))"
        )
        pos_b = page.evaluate(
            f"seek({t_later}), [...document.querySelectorAll('[data-sorting-token=\"1\"]')].map(e => e.getAttribute('transform'))"
        )
        pos_a_again = page.evaluate(
            f"seek({t_mid}), [...document.querySelectorAll('[data-sorting-token=\"1\"]')].map(e => e.getAttribute('transform'))"
        )
        assert pos_a != pos_b, "sorting tokens did not move along edges over time"
        assert pos_a == pos_a_again, "sorting token position is not deterministic on reverse seek"

        # Verify page.html keeps GitHub receipt links clickable.
        page.goto((tmp_path / "page.html").as_uri())
        page.locator("#next").click()
        page.wait_for_selector("#receipts a[href^='https://github.com/']")
        hrefs = page.evaluate(
            "[...document.querySelectorAll('#receipts a')].map(a => a.getAttribute('href'))"
        )
        assert len(hrefs) == 3
        assert all(h and h.startswith("https://github.com/acme/demo/") for h in hrefs)
        browser.close()


def test_system_view_uses_short_labels_and_keeps_interactive_sources(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from prc.explainer.check import verify_board
    from prc.explainer.page import render_page
    from prc.explainer.render import render
    from prc.explainer.voice import NoneBackend

    m, board = _sorting_board()
    scene = board["scenes"][1]
    scene["groups"][0]["title"] = "Checkpoint"
    scene["groups"][2]["items"][0].pop("kind")
    scene["cues"].pop()
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), keys_only=True)
    render_page(board, m, tmp_path, board["duration"], has_video=False)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto((tmp_path / "player.html").as_uri())
        page.evaluate("seek(window.BOARD.duration - 0.6)")
        assert page.locator(".scene:visible").get_by_text("Checkpoint", exact=True).is_visible()
        assert "loader.py" not in page.locator(".scene:visible").inner_text()
        assert not page.locator(".efoot").inner_text()
        page.goto((tmp_path / "page.html").as_uri())
        page.locator("#next").click()
        assert page.locator("#scale .pg-hit").count() == 3
        assert page.locator("#scale .pg-hit").all_text_contents() == [
            "View diff · load_file",
            "View diff · check_jobs",
            "View diff · ReadError",
        ]
        page.locator("#scale .pg-hit").first.click()
        assert page.locator("#panel-diff .hk-hit").count() == 1
        browser.close()


def test_dark_look_remains_unchanged_without_sorting_svg_layer(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from prc.explainer.check import verify_board
    from prc.explainer.render import render
    from prc.explainer.voice import NoneBackend

    m, board = _sorting_board()
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True, look_name="dark")

    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto((tmp_path / "player.html").as_uri())
        page.wait_for_function("window.ready === true")
        counts = page.evaluate(
            """({
                layers: document.querySelectorAll('.sort-layer').length,
                tokens: document.querySelectorAll('[data-sorting-token]').length,
            })"""
        )
        browser.close()
    assert counts == {"layers": 0, "tokens": 0}


def test_sorting_look_recorded_in_board_json_roundtrip(tmp_path: Path) -> None:
    m, board = _sorting_board()
    board_path = tmp_path / "board.json"
    map_path = tmp_path / "map.json"
    board_path.write_text(json.dumps(board))
    map_path.write_text(json.dumps(m))
    from prc.explainer.render import render_board
    from prc.explainer.voice import NoneBackend

    rendered = render_board(
        board_path, map_path, tmp_path / "out", NoneBackend(), look_name="sorting"
    )
    assert rendered.duration > 0
    assert "--prc-look: sorting" in (tmp_path / "out" / "player.html").read_text()


def test_sorting_kinetic_motion_and_label_clearance_are_seek_safe(tmp_path: Path) -> None:
    """Verify draw-on, spotlight, 3-token stream, port pulse, emblem spin, bin drop, and label clearance."""
    from playwright.sync_api import sync_playwright

    from prc.explainer.check import verify_board
    from prc.explainer.render import render
    from prc.explainer.voice import NoneBackend

    m, board = _sorting_board()
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True, look_name="sorting")

    scene1 = board["scenes"][1]
    start = float(scene1["start"])
    cues = scene1["cues"]
    arrow_t = float(cues[0]["t"])
    fill_t = float(cues[2]["t"])
    t_draw_a = start + 0.35
    t_draw_b = start + 0.55
    t_active_a = arrow_t + 0.6
    t_active_b = arrow_t + 0.9
    t_drop_mid = fill_t + 0.18
    t_drop_end = fill_t + 0.7

    snapshot_js = """(t) => {
        seek(t);
        const nodes = [...document.querySelectorAll('.sort-node')].map(n => ({
            shape: n.dataset.sortingShape,
            active: n.dataset.sortingActive,
            draw: n.dataset.sortingDraw,
            opacity: n.getAttribute('opacity'),
            transform: n.getAttribute('transform'),
            haloOpacity: n.querySelector('.sort-halo')?.getAttribute('opacity') || null,
            haloWidth: n.querySelector('.sort-halo')?.getAttribute('stroke-width') || null,
            dashoffset: n.querySelector('.sort-rect,.sort-diamond,.sort-bin-body')?.getAttribute('stroke-dashoffset') || null,
        }));
        const tokens = [...document.querySelectorAll('[data-sorting-token="1"]')].map(e => ({
            transform: e.getAttribute('transform'),
            opacity: e.getAttribute('opacity'),
        }));
        const rings = [...document.querySelectorAll('[data-sorting-port-ring="1"]')].map(e => ({
            r: e.getAttribute('r'),
            opacity: e.getAttribute('opacity'),
        }));
        const flows = [...document.querySelectorAll('.sort-flow')].map(e => e.style.strokeDashoffset);
        const emblems = [...document.querySelectorAll('.sort-emblem')].map(e => e.getAttribute('transform'));
        const binPill = document.querySelector('[data-id="i_err"]');
        const binSlot = binPill ? { transform: binPill.style.transform, opacity: binPill.style.opacity } : null;
        return { nodes, tokens, rings, flows, emblems, binSlot };
    }"""

    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto((tmp_path / "player.html").as_uri())
        page.wait_for_function("window.ready === true")

        # 1. Draw-on stroke-dashoffset progresses smoothly over the first ~0.6s of the scene.
        s_draw_a = page.evaluate(f"({snapshot_js})({t_draw_a})")
        s_draw_b = page.evaluate(f"({snapshot_js})({t_draw_b})")
        offsets_a = [float(n["dashoffset"] or 0) for n in s_draw_a["nodes"]]
        offsets_b = [float(n["dashoffset"] or 0) for n in s_draw_b["nodes"]]
        assert any(o > 0 for o in offsets_a), f"expected non-zero draw-on dashoffset at {t_draw_a}"
        assert offsets_a != offsets_b, "draw-on dashoffset did not advance across t"

        # 2. Active edges stream 3 tokens each, advance flow dashoffset, pulse port rings,
        #    spotlight active nodes (halo + scale lift + dim non-active sibling), and rotate diamond emblem.
        s_act_a = page.evaluate(f"({snapshot_js})({t_active_a})")
        s_act_b = page.evaluate(f"({snapshot_js})({t_active_b})")
        assert len(s_act_a["tokens"]) == 6, (
            f"expected 3 tokens per edge (6 total), got {len(s_act_a['tokens'])}"
        )
        assert s_act_a["tokens"] != s_act_b["tokens"], "multi-token stream did not move"
        assert s_act_a["flows"] != s_act_b["flows"], "edge flow dashoffset did not advance"
        assert s_act_a["rings"] != s_act_b["rings"], "receiving port rings did not pulse"
        assert s_act_a["emblems"] != s_act_b["emblems"], "diamond emblem did not rotate/pulse"

        active_nodes = [n for n in s_act_a["nodes"] if n["active"] == "1"]
        inactive_nodes = [n for n in s_act_a["nodes"] if n["active"] == "0"]
        assert active_nodes and inactive_nodes, "expected active spotlight and dimmed sibling nodes"
        assert any("scale(1.025" in (n["transform"] or "") for n in active_nodes)
        assert any(float(n["haloOpacity"] or 0) > 0.1 for n in active_nodes)
        assert all(float(n["opacity"] or 1) < 0.7 for n in inactive_nodes)

        # 3. Cylinder/bin slot slides smoothly downward into place on fill.
        s_drop_mid = page.evaluate(f"({snapshot_js})({t_drop_mid})")
        s_drop_end = page.evaluate(f"({snapshot_js})({t_drop_end})")
        assert s_drop_mid["binSlot"] != s_drop_end["binSlot"], "bin slot did not animate on fill"
        assert "translateY(-" in (s_drop_mid["binSlot"]["transform"] or "")
        assert "translateY(0px)" in (s_drop_end["binSlot"]["transform"] or "")

        # 4. Reverse-seek reproduces identical DOM/SVG attributes.
        s_act_a_again = page.evaluate(f"({snapshot_js})({t_active_a})")
        s_draw_a_again = page.evaluate(f"({snapshot_js})({t_draw_a})")
        assert s_act_a == s_act_a_again, "active motion state is not deterministic on reverse seek"
        assert s_draw_a == s_draw_a_again, "draw-on state is not deterministic on reverse seek"

        # 5. Edge-label pills clear adjacent group box borders (including diamond flare)
        #    and never wrap into cramped 3-4 line vertical towers.
        label_check = page.evaluate(
            f"""(() => {{
                seek({t_drop_end});
                const grps = [...document.querySelectorAll('.grp')].filter(e => parseFloat(getComputedStyle(e).opacity) > 0.05)
                    .map(e => {{
                        const r = e.getBoundingClientRect();
                        const flare = e.dataset.sortingShape === 'diamond' ? 8 : 0;
                        return {{ id: e.dataset.id, left: r.left - flare, right: r.right + flare, top: r.top, bottom: r.bottom }};
                    }});
                const labels = [...document.querySelectorAll('.galabel')].filter(e => parseFloat(getComputedStyle(e).opacity) > 0.05)
                    .map(e => ({{ text: e.textContent, r: e.getBoundingClientRect() }}));
                const hits = [];
                const cramped = [];
                for (const l of labels) {{
                    if (l.r.height > 58) cramped.push({{ label: l.text, h: Math.round(l.r.height), w: Math.round(l.r.width) }});
                    for (const g of grps) {{
                        const ox = Math.min(l.r.right, g.right) - Math.max(l.r.left, g.left);
                        const oy = Math.min(l.r.bottom, g.bottom) - Math.max(l.r.top, g.top);
                        if (ox > 1 && oy > 1) hits.push({{ label: l.text, group: g.id, ox: Math.round(ox), oy: Math.round(oy) }});
                    }}
                }}
                return {{ hits, cramped }};
            }})()"""
        )
        assert label_check["hits"] == [], (
            f"edge-label pills overlap group boxes: {label_check['hits']}"
        )
        assert label_check["cramped"] == [], (
            f"edge-label pills wrapped too narrowly: {label_check['cramped']}"
        )
        browser.close()


def _render_group_shapes(
    tmp_path: Path,
    name: str,
    groups: list[dict[str, Any]],
    cues: list[dict[str, Any]],
) -> dict[str, str]:
    from playwright.sync_api import sync_playwright

    from prc.explainer.check import verify_board
    from prc.explainer.render import render
    from prc.explainer.voice import NoneBackend

    m, base_board = _sorting_board()
    board = {
        "name": name,
        "scenes": [
            base_board["scenes"][0],
            {
                "type": "groups",
                "groups": groups,
                "cite": base_board["scenes"][1]["cite"],
                "say": ["The first stage passes work to the second and then to the third."],
                "cues": cues,
            },
        ],
    }
    facts = verify_board(board, m)
    out = tmp_path / name
    render(board, m, facts, out, NoneBackend(), None, keys_only=True, look_name="sorting")
    scene1 = board["scenes"][1]
    t_mid = (float(scene1["start"]) + float(scene1["end"])) / 2

    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto((out / "player.html").as_uri())
        page.wait_for_function("window.ready === true")
        result: dict[str, str] = page.evaluate(
            f"""seek({t_mid}), Object.fromEntries(
                [...document.querySelectorAll('.grp')].map(el => [el.dataset.id, el.dataset.sortingShape || ''])
            )"""
        )
        browser.close()
    return result


def test_sorting_shape_keywords_topology_and_explicit_override(tmp_path: Path) -> None:
    # 1. hono#5687-style group titles map to diamond + bin, never collapsing to all node.
    hono_shapes = _render_group_shapes(
        tmp_path,
        "hono-keywords",
        groups=[
            {
                "id": "g_val",
                "title": "validator",
                "sub": "loader.py: validates input",
                "col": 0,
                "row": True,
                "items": [{"id": "i_v", "text": "load_file"}],
            },
            {
                "id": "g_hdl",
                "title": "defineHandler",
                "sub": "loader.py: defines handler",
                "col": 1,
                "row": True,
                "items": [{"id": "i_h", "text": "check_jobs"}],
            },
            {
                "id": "g_tgt",
                "title": "request targets",
                "sub": "loader.py: collected targets",
                "col": 2,
                "row": True,
                "items": [{"id": "i_t", "text": "ReadError"}],
            },
        ],
        cues=[
            {"at": "passes work", "do": "arrow", "from": "g_val", "to": "g_hdl"},
            {"at": "to the third", "do": "arrow", "from": "g_hdl", "to": "g_tgt"},
        ],
    )
    assert hono_shapes == {"g_val": "diamond", "g_hdl": "diamond", "g_tgt": "bin"}

    # 2. Arbitrary non-keyword names get node -> diamond -> bin via structural topology fallback.
    topo_shapes = _render_group_shapes(
        tmp_path,
        "topology-fallback",
        groups=[
            {
                "id": "g_a",
                "title": "alpha",
                "sub": "loader.py: first stage",
                "col": 0,
                "row": True,
                "items": [{"id": "i_a", "text": "load_file"}],
            },
            {
                "id": "g_b",
                "title": "beta",
                "sub": "loader.py: middle stage",
                "col": 1,
                "row": True,
                "items": [{"id": "i_b", "text": "check_jobs"}],
            },
            {
                "id": "g_c",
                "title": "gamma",
                "sub": "loader.py: final stage",
                "col": 2,
                "row": True,
                "items": [{"id": "i_c", "text": "ReadError"}],
            },
        ],
        cues=[
            {"at": "passes work", "do": "arrow", "from": "g_a", "to": "g_b"},
            {"at": "to the third", "do": "arrow", "from": "g_b", "to": "g_c"},
        ],
    )
    assert topo_shapes == {"g_a": "node", "g_b": "diamond", "g_c": "bin"}

    # 3. Explicit g.shape overrides both keyword matching and structural topology.
    override_shapes = _render_group_shapes(
        tmp_path,
        "explicit-override",
        groups=[
            {
                "id": "g_1",
                "title": "validator",
                "sub": "loader.py: forced bin",
                "col": 0,
                "shape": "bin",
                "row": True,
                "items": [{"id": "i_1", "text": "load_file"}],
            },
            {
                "id": "g_2",
                "title": "error store",
                "sub": "loader.py: forced node",
                "col": 1,
                "shape": "node",
                "row": True,
                "items": [{"id": "i_2", "text": "check_jobs"}],
            },
            {
                "id": "g_3",
                "title": "gamma",
                "sub": "loader.py: forced diamond",
                "col": 2,
                "shape": "diamond",
                "row": True,
                "items": [{"id": "i_3", "text": "ReadError"}],
            },
        ],
        cues=[
            {"at": "passes work", "do": "arrow", "from": "g_1", "to": "g_2"},
            {"at": "to the third", "do": "arrow", "from": "g_2", "to": "g_3"},
        ],
    )
    assert override_shapes == {"g_1": "bin", "g_2": "node", "g_3": "diamond"}


def test_sorting_graph_nodes_classify_gate_and_bin_shapes(tmp_path: Path) -> None:
    """MAKERS.graph passes {title, shape} to sortShapeOf so gate/bin nodes don't collapse to node."""
    from playwright.sync_api import sync_playwright

    from prc.explainer.check import verify_board
    from prc.explainer.render import render
    from prc.explainer.voice import NoneBackend

    m, _ = _sorting_board()
    m["symbols"] = [
        {
            "id": "s_load",
            "qualname": "load_file",
            "path": "loader.py",
            "status": "added",
            "span": [1, 1],
        },
        {
            "id": "s_check",
            "qualname": "open check",
            "path": "loader.py",
            "status": "added",
            "span": [2, 2],
        },
        {
            "id": "s_store",
            "qualname": "error store",
            "path": "loader.py",
            "status": "added",
            "span": [3, 4],
        },
    ]
    m["edges"] = [
        {"source": "s_load", "target": "s_check", "status": "added"},
        {"source": "s_check", "target": "s_store", "status": "added"},
    ]
    board: dict[str, Any] = {
        "name": "sorting-graph-shapes",
        "scenes": [
            {
                "type": "title",
                "kicker": "Merged pull request",
                "say": ["Graph nodes classify into sorting primitives."],
            },
            {
                "type": "graph",
                "nodes": ["s_load", "s_check", "s_store"],
                "edges": [["s_load", "s_check"], ["s_check", "s_store"]],
                "cite": [{"line": "loader.py:1", "match": "def load_file"}],
                "say": ["Loader feeds open check and routes into error store."],
                "cues": [
                    {"at": "Loader", "do": "show", "ids": ["s_load", "s_check", "s_store"]},
                    {
                        "at": "routes into",
                        "do": "draw",
                        "edges": [["s_load", "s_check"], ["s_check", "s_store"]],
                    },
                ],
            },
        ],
    }

    facts = verify_board(board, m)
    out = tmp_path / "graph-shapes"
    render(board, m, facts, out, NoneBackend(), None, keys_only=True)
    scene1 = board["scenes"][1]
    t_mid = (scene1["start"] + scene1["end"]) / 2

    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto((out / "player.html").as_uri())
        page.wait_for_function("window.ready === true")
        result = page.evaluate(
            f"""seek({t_mid}), Object.fromEntries(
                [...document.querySelectorAll('g[data-sorting-shape]')].map(g => [
                    (g.querySelector('text.nlabel')?.textContent || '').trim(),
                    {{
                        shape: g.dataset.sortingShape,
                        hasPolygon: !!g.querySelector('polygon'),
                        hasPath: !!g.querySelector('path'),
                        hasEllipse: !!g.querySelector('ellipse'),
                        hasRect: !!g.querySelector('rect'),
                    }}
                ])
            )"""
        )
        browser.close()

    assert result["load_file"]["shape"] == "node"
    assert result["load_file"]["hasRect"] is True
    assert result["open check"]["shape"] == "diamond"
    assert result["open check"]["hasPolygon"] is True
    assert result["error store"]["shape"] == "bin"
    assert result["error store"]["hasPath"] is True
    assert result["error store"]["hasEllipse"] is True
