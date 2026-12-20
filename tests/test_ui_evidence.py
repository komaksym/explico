"""Prepared UI evidence, screens checks, and page and player rendering."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import pytest

# 1x1 PNG bytes (real image magic).
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("shot.svg", b'<svg xmlns="http://www.w3.org/2000/svg"/>'),
        ("shot.png", b'<svg xmlns="http://www.w3.org/2000/svg"/>'),
        ("shot.html", b"<html><title>Screenshot notes</title></html>"),
        ("shot.html", PNG),
    ],
)
def test_copy_shots_rejects_non_raster_evidence(tmp_path: Path, name: str, data: bytes) -> None:
    from explico.explainer.evidence import copy_shots

    prepared = tmp_path / "prepared"
    (prepared / "evidence").mkdir(parents=True)
    (prepared / "evidence" / name).write_bytes(data)
    image = {"path": name, "label": "After"}
    board = {"scenes": [{"type": "screens", "images": [image]}]}
    out = tmp_path / "out"

    with pytest.raises(ValueError, match="Expected a PNG, JPEG, GIF, or WebP screenshot") as exc:
        copy_shots(board, prepared, out)

    assert name in str(exc.value)
    assert "src" not in image
    assert not (out / "evidence" / name).exists()


def test_game_screens_and_stylesheets_count_as_ui() -> None:
    """Tuxemon #3610 changed only tuxemon/states/input.py, its player name screen."""
    from explico.explainer.evidence import is_ui_path

    for path in (
        "tuxemon/states/input.py",
        "game/screens/title.py",
        "app/scenes/battle.py",
        "src/menus/pause.py",
        "pkg/ui/panel.py",
        "tool/gui/main_window.py",
        "warehouse/static/sass/blocks/_footer.scss",
        "site/theme.less",
    ):
        assert is_ui_path(path), path
    for path in (
        "src/state.py",
        "pkg/build.py",
        "docs/guide.md",
        "tuxemon/event/actions/rename_player.py",
    ):
        assert not is_ui_path(path), path


def test_check_rejects_unknown_screens_path_and_missing_screens() -> None:
    import pytest

    from explico.explainer.check import verify_board

    m = json.loads(
        (Path(__file__).resolve().parents[1] / "tests/data/explainer/maps/pr12.json").read_text()
    )
    # Minimal board with a screens scene citing an unknown file.
    bad = {
        "scenes": [
            {
                "type": "title",
                "title": "A small change",
                "say": ["A small change lands."],
                "cues": [],
            },
            {
                "type": "screens",
                "images": [{"path": "evidence/nope.png", "label": "From the PR"}],
                "caption": "From the PR.",
                "source_url": "https://github.com/acme/shop/pull/12",
                "say": ["The screen shows the change."],
                "cues": [],
            },
        ]
    }
    evidence = {
        "ui_change": True,
        "reasons": ["a.html"],
        "shots": [
            {
                "path": "shot-0.png",
                "source": "pr-body",
                "source_url": "https://example.com/a.png",
                "caption": "From the PR",
            }
        ],
        "notice": None,
    }
    with pytest.raises(SystemExit) as e:
        verify_board(bad, m, evidence)
    assert "evidence.json" in str(e.value)
    # Board without screens but with shots must fail naming the kind.
    noscreens = {
        "scenes": [
            {
                "type": "title",
                "title": "A small change",
                "say": ["A small change lands."],
                "cues": [],
            }
        ]
    }
    with pytest.raises(SystemExit) as e2:
        verify_board(noscreens, m, evidence)
    assert "screens" in str(e2.value)


def test_before_and_after_shots_load_on_the_page_and_in_the_video_player(tmp_path: Path) -> None:
    """The real pipeline: verify, render (player), render_page; both images load in both."""
    from playwright.sync_api import sync_playwright

    from explico.explainer.check import verify_board
    from explico.explainer.page import render_page
    from explico.explainer.render import render
    from explico.explainer.voice import NoneBackend
    from test_explainer_page import _change

    m, board, _ = _change()
    prepared = tmp_path / "prepared"
    (prepared / "evidence").mkdir(parents=True)
    for name in ("shot-0.png", "shot-1.png"):
        (prepared / "evidence" / name).write_bytes(PNG)
    evidence = {
        "ui_change": True,
        "reasons": ["a.html"],
        "shots": [
            {
                "path": "shot-0.png",
                "source": "pr-body",
                "source_url": "https://example.com/a.png",
                "caption": "Before.",
            },
            {
                "path": "shot-1.png",
                "source": "pr-body",
                "source_url": "https://example.com/b.png",
                "caption": "After.",
            },
        ],
        "notice": None,
    }
    board["scenes"].insert(
        1,
        {
            "type": "screens",
            "images": [
                {"path": "shot-0.png", "label": "Before"},
                {"path": "shot-1.png", "label": "After"},
            ],
            "caption": "The stepper keeps its done marks.",
            "source_url": "https://github.com/acme/shop/pull/12",
            "say": ["The stepper keeps its done marks."],
            "cues": [{"at": [0, 0.0], "do": "show"}],
        },
    )
    out = tmp_path / "out"
    facts = verify_board(board, m, evidence)
    render(board, m, facts, out, NoneBackend(), None, keys_only=True, evidence_dir=prepared)
    render_page(board, m, out, board["scenes"][-1]["end"], has_video=False, evidence_dir=prepared)
    probe = "() => [...document.querySelectorAll('.screens img')].map(i => i.complete && i.naturalWidth)"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        pg = browser.new_page(viewport={"width": 1280, "height": 800})
        pg.goto((out / "player.html").as_uri())
        pg.wait_for_function("window.ready === true")
        pg.evaluate("window.seek(window.BOARD.scenes[1].end - 0.3)")
        pg.wait_for_function(f"({probe})().length === 2 && ({probe})().every(Boolean)")
        # 2026-10-20 v15 videos: the "Source: PR description" line sat on the narration caption.
        # Two caption lines are the worst case, so the screens block must end above that height.
        gap = pg.evaluate(
            """() => {
                const s = document.querySelector('.screens').getBoundingClientRect();
                const c = document.querySelector('.ecap').getBoundingClientRect();
                const line = parseFloat(getComputedStyle(document.querySelector('.ecap')).lineHeight);
                const scale = c.width / 1640;
                return (c.bottom - 2 * line * scale) - s.bottom;
            }"""
        )
        pg.goto((out / "page.html").as_uri())
        pg.locator("#strip button").nth(1).click()
        pg.wait_for_function(f"({probe})().length === 2 && ({probe})().every(Boolean)")
        labels = pg.locator("#scale .slabel").all_text_contents()
        browser.close()
    assert labels == ["Before", "After"]
    assert gap > 0, f"screens block overlaps a two-line caption by {-gap:.0f}px"


def test_board_check_cli_reads_evidence_beside_the_map(tmp_path: Path, capsys: Any) -> None:
    """A board that drops the screens scene passes without evidence and fails with it."""
    from explico.cli import main
    from test_explainer_page import _change

    m, board, _ = _change()
    (tmp_path / "map.json").write_text(json.dumps(m))
    (tmp_path / "board.json").write_text(json.dumps(board))
    args = ["board", "check", str(tmp_path / "board.json"), "--map", str(tmp_path / "map.json")]
    assert main(args) == 0
    shot = {
        "path": "shot-0.png",
        "source": "pr-body",
        "source_url": "https://x/a.png",
        "caption": "c",
    }
    evidence = {"ui_change": True, "reasons": ["a.html"], "shots": [shot], "notice": None}
    (tmp_path / "evidence.json").write_text(json.dumps(evidence))
    assert main(args) == 2
    assert "screens" in capsys.readouterr().err


def _solid_png(w: int, h: int) -> bytes:
    """A real w x h PNG, so the layout sees the true aspect of a screenshot."""
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    raw = b"".join(b"\x00" + b"\x30\x60\x90" * w for _ in range(h))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


STAGE_BOX = """(sel) => {
    const stage = document.querySelector('#scale') || document.querySelector('.escale');
    const s = stage.getBoundingClientRect(), k = s.width / stage.offsetWidth;
    return [...document.querySelectorAll(sel)].map(el => {
        const r = el.getBoundingClientRect();
        return {x: (r.left - s.left) / k, y: (r.top - s.top) / k, w: r.width / k, h: r.height / k,
                bottom: (r.bottom - s.top) / k, right: (r.right - s.left) / k};
    });
}"""

SETTLE = """() => document.fonts.ready.then(() => new Promise(done => {
    const check = () => {
        if (document.querySelector('.pg-ghost')) requestAnimationFrame(check);
        else done(true);
    };
    check();
})).then(() => new Promise(done =>
    requestAnimationFrame(() => requestAnimationFrame(() => done(true)))))"""


@pytest.mark.parametrize(
    ("sizes", "look"),
    [([(720, 580)], "sorting"), ([(1282, 758)], "dark"), ([(1282, 758), (1282, 758)], "sorting")],
)
def test_a_screenshot_fills_the_frame_without_white_bars(
    tmp_path: Path, sizes: list[tuple[int, int]], look: str
) -> None:
    """2026-10-21 review of textual #6171 and gradio #13767: each shot sat small inside a
    1640 x 600 white box, with wide white bars on both sides."""
    from playwright.sync_api import sync_playwright

    from explico.explainer.check import verify_board
    from explico.explainer.page import render_page
    from explico.explainer.render import render
    from explico.explainer.voice import NoneBackend
    from test_explainer_page import _change

    m, board, _ = _change()
    prepared = tmp_path / "prepared"
    (prepared / "evidence").mkdir(parents=True)
    shots = []
    for i, (w, h) in enumerate(sizes):
        (prepared / "evidence" / f"shot-{i}.png").write_bytes(_solid_png(w, h))
        shots.append(
            {
                "path": f"shot-{i}.png",
                "source": "pr-body",
                "source_url": f"https://example.com/{i}.png",
                "caption": "Shot.",
            }
        )
    evidence = {"ui_change": True, "reasons": ["a.html"], "shots": shots, "notice": None}
    board["scenes"].insert(1, {
        "type": "screens",
        "images": [{"path": s["path"], "label": ("Before", "After")[i] if len(sizes) == 2 else "The screen"} for i, s in enumerate(shots)],
        "caption": "The screen changes after the fix.",
        "source_url": "https://github.com/acme/shop/pull/12",
        "say": ["The screen changes after the fix."],
        "cues": [{"at": [0, 0.0], "do": "show"}],
    })  # fmt: skip
    out = tmp_path / "out"
    facts = verify_board(board, m, evidence)
    render(board, m, facts, out, NoneBackend(), None, keys_only=True, evidence_dir=prepared)
    render_page(
        board,
        m,
        out,
        board["scenes"][-1]["end"],
        has_video=False,
        evidence_dir=prepared,
        look_name=look,
    )
    probe = "() => [...document.querySelectorAll('.screens img')].map(i => i.complete && i.naturalWidth)"
    found = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        pg = browser.new_page(viewport={"width": 1600, "height": 1000})
        for name in ("player.html", "page.html"):
            pg.goto((out / name).as_uri())
            if name == "player.html":
                pg.wait_for_function("window.ready === true")
                pg.evaluate("window.seek(window.BOARD.scenes[1].end - 0.3)")
            else:
                pg.locator("#strip button").nth(1).click()
            pg.wait_for_function(
                f"({probe})().length === {len(sizes)} && ({probe})().every(Boolean)"
            )
            pg.evaluate(SETTLE)
            found[name] = {
                k: pg.evaluate(STAGE_BOX, sel)
                for k, sel in (("img", ".screens img"), ("text", ".screens .scap, .screens .ssrc"))
            }
        browser.close()
    for name, boxes in found.items():
        for (w, h), box in zip(sizes, boxes["img"], strict=True):
            assert abs(box["w"] / box["h"] - w / h) < 0.02, (
                f"{name}: the image box adds bars, {box}"
            )
            if len(sizes) == 1:
                assert box["h"] >= 700 or box["w"] >= 1250, (
                    f"{name}: one shot uses only {box['w']:.0f} x {box['h']:.0f}"
                )
            else:
                assert box["w"] >= 820, (
                    f"{name}: a before/after shot is only {box['w']:.0f} px wide"
                )
            assert box["right"] <= 1890 and box["x"] >= 30, (
                f"{name}: the shot leaves the frame, {box}"
            )
        for box in boxes["img"] + boxes["text"]:
            assert box["bottom"] <= 862, (
                f"{name}: the screens block reaches {box['bottom']:.0f}, captions start at 862"
            )


def test_sorting_group_titles_outrank_their_subtitles_and_fit_their_group(tmp_path: Path) -> None:
    """Group titles outrank their subtitles, read clearly on the dark canvas, and fit their group."""
    from playwright.sync_api import sync_playwright

    from explico.explainer.check import verify_board
    from explico.explainer.page import render_page
    from explico.explainer.render import render
    from explico.explainer.voice import NoneBackend
    from test_explainer_page import _groups_change

    m, board, _ = _groups_change()
    board["scenes"][1]["groups"][0]["title"] = "Panel two with a long group title"
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True)
    render_page(board, m, tmp_path, board["duration"], has_video=False, look_name="sorting")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        pg = browser.new_page(viewport={"width": 1920, "height": 1080})
        pg.goto((tmp_path / "page.html").as_uri())
        pg.locator("#strip button").nth(1).click()
        pg.wait_for_selector("#scale .grp")
        pg.evaluate(SETTLE)
        groups = pg.evaluate(
            """() => [...document.querySelectorAll('#scale .grp')].map(g => {
                const t = g.querySelector('.gt'), s = g.querySelector('.gs');
                const ts = getComputedStyle(t), ss = getComputedStyle(s);
                const lum = c => { const [r, gg, b] = c.match(/\\d+/g).map(Number); return (0.2126 * r + 0.7152 * gg + 0.0722 * b) / 255; };
                const range = document.createRange(); range.selectNodeContents(t);
                const gr = g.getBoundingClientRect(), tr = range.getBoundingClientRect(), sr = s.getBoundingClientRect();
                const first = [...document.querySelectorAll('#scale .pill')].map(p => p.getBoundingClientRect())
                    .filter(p => p.left >= gr.left - 1 && p.right <= gr.right + 1 && p.top >= gr.top).sort((a, b) => a.top - b.top)[0];
                const k = gr.width / g.offsetWidth;
                return {title: t.textContent, tsize: parseFloat(ts.fontSize), ssize: parseFloat(ss.fontSize),
                        tlum: lum(ts.color), spill: (tr.right - gr.right) / k, gap: first ? (first.top - sr.bottom) / k : null};
            })"""
        )
        pg.screenshot(path=str(tmp_path / "groups.png"))
        browser.close()
    assert len(groups) == 2
    for g in groups:
        assert g["tsize"] >= 26, f"{g['title']}: title is {g['tsize']} px"
        assert g["tsize"] >= g["ssize"], (
            f"{g['title']}: subtitle {g['ssize']} px outranks title {g['tsize']} px"
        )
        assert g["tlum"] > 0.7, f"{g['title']}: title ink is too dim ({g['tlum']:.2f})"
        assert g["spill"] <= 0, f"{g['title']}: title runs {g['spill']:.0f} px past its group"
        assert g["gap"] is not None and g["gap"] >= 8, (
            f"{g['title']}: subtitle sits {g['gap']} px from the first box"
        )


def test_an_archived_before_shot_names_its_own_source(tmp_path: Path) -> None:
    """2026-10-21 pypi/warehouse #20329: the PR shows only the new look, so the before shot is an
    archive.org copy of pypi.org. The source line must name the archive, never only "PR description"."""
    from playwright.sync_api import sync_playwright

    from explico.explainer.check import verify_board
    from explico.explainer.page import render_page
    from explico.explainer.render import render
    from explico.explainer.voice import NoneBackend
    from test_explainer_page import _change

    m, board, _ = _change()
    prepared = tmp_path / "prepared"
    (prepared / "evidence").mkdir(parents=True)
    archive = "https://web.archive.org/web/20260819110918/https://pypi.org/project/requests/"
    shots = [
        {"path": "shot-0.png", "source": "archive", "source_url": archive, "caption": "Before."},
        {
            "path": "shot-1.png",
            "source": "pr-body",
            "source_url": "https://example.com/b.png",
            "caption": "After.",
        },
    ]
    for s in shots:
        (prepared / "evidence" / s["path"]).write_bytes(_solid_png(1090, 512))
    evidence = {"ui_change": True, "reasons": ["a.html"], "shots": shots, "notice": None}
    (prepared / "evidence.json").write_text(json.dumps(evidence))
    pr = "https://github.com/acme/shop/pull/12"
    board["scenes"].insert(1, {
        "type": "screens",
        "images": [{"path": "shot-0.png", "label": "Before"}, {"path": "shot-1.png", "label": "After"}],
        "caption": "Each card now carries a state header.",
        "source_url": pr,
        "say": ["Each card now carries a state header."],
        "cues": [{"at": [0, 0.0], "do": "show"}],
    })  # fmt: skip
    out = tmp_path / "out"
    facts = verify_board(board, m, evidence)
    render(board, m, facts, out, NoneBackend(), None, keys_only=True, evidence_dir=prepared)
    render_page(board, m, out, board["scenes"][-1]["end"], has_video=False, evidence_dir=prepared)
    links = (
        "() => [...document.querySelectorAll('.screens .ssrc a')].map(a => [a.textContent, a.href])"
    )
    found = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        pg = browser.new_page(viewport={"width": 1600, "height": 1000})
        for name in ("player.html", "page.html"):
            pg.goto((out / name).as_uri())
            if name == "player.html":
                pg.wait_for_function("window.ready === true")
                pg.evaluate("window.seek(window.BOARD.scenes[1].end - 0.3)")
            else:
                pg.locator("#strip button").nth(1).click()
            pg.wait_for_selector(".screens .ssrc a")
            found[name] = pg.evaluate(links)
        browser.close()
    for name, got in found.items():
        assert got == [["PR description", pr], ["Web archive copy, 19 Aug 2026", archive]], (
            f"{name}: {got}"
        )
