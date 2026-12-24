"""Page: one storyboard drives the video and the clickable page."""

from __future__ import annotations

import hashlib
import html
import json
import re
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / "tests/data/explainer/maps/pr12.json"


def _link_texts(fragment: str, href: str) -> list[str]:
    """The visible text of every link to href; syntax colour spans inside a link drop out."""
    pat = r"<a href='" + re.escape(href) + r"'[^>]*>(.*?)</a>"
    return [html.unescape(re.sub(r"<[^>]+>", "", x)) for x in re.findall(pat, fragment)]


def _change() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    m = json.loads(MAP.read_text())
    f = next(f for f in m["files"] if f["hunks"] and f["path"].startswith("src/"))
    line = next(ln for ln in f["hunks"][0]["lines"] if ln["op"] == "+")
    board = {
        "scenes": [
            {"type": "title", "say": ["A small change lands."], "cues": []},
            {
                "type": "diff",
                "file": f["path"],
                "lines": [str(line["new"])],
                "rows": [
                    {"ref": str(line["new"]), "op": "+", "num": line["new"], "text": line["text"]}
                ],
                "say": ["The diff adds one line."],
                "cues": [{"at": [0, 0.0], "do": "step", "n": 1}],
            },
        ]
    }
    return m, board, line


def _data(page: str) -> dict[str, Any]:
    found = re.search(r"<script>window\.XPLICO=(.*?);</script>", page)
    assert found
    return json.loads(found.group(1).replace("<\\/", "</"))  # type: ignore[no-any-return]


def _blob(m: dict[str, Any], path: str, line: int, removed: bool = False) -> str:
    sha = m["base_sha" if removed else "head_sha"]
    return f"https://github.com/{m['pr'].split('#')[0]}/blob/{sha}/{quote(path)}#L{line}"


def test_hunk_context_numbers_link_to_their_own_snapshots(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.check import verify_board
    from xplico.explainer.page import files_url, render_page
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend

    m, board, line = _change()
    path = board["scenes"][1]["file"]
    file = next(f for f in m["files"] if f["path"] == path)
    file["hunks"][0]["lines"] = [
        line,
        {"op": " ", "old": 98, "new": 99, "text": "context"},
    ]
    render(board, m, verify_board(board, m), tmp_path, NoneBackend(), None, keys_only=True)
    repo, number = m["pr"].split("#")
    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        page = browser.new_page(reduced_motion="reduce")
        for missing in (None, "base_sha", "head_sha"):
            captured = {key: value for key, value in m.items() if key != missing}
            out = tmp_path / (missing or "both")
            render_page(board, captured, out, 1, has_video=False)
            page.goto((out / "page.html").as_uri())
            page.get_by_role("button", name="Go to scene 2").click()
            page.locator("#scale .pg-hit").first.press("Enter")

            n = line["new"]
            assert page.locator("#panel-gh").get_attribute("href") == (
                files_url(repo, number, path, n) if missing == "head_sha" else _blob(m, path, n)
            )
            links = page.locator("#panel-diff .hk-ctx a")
            assert links.nth(0).get_attribute("href") == (
                _blob(m, path, 98, removed=True)
                if missing != "base_sha"
                else files_url(repo, number, path, 98, True)
            )
            assert links.nth(1).get_attribute("href") == (
                files_url(repo, number, path, 99) if missing == "head_sha" else _blob(m, path, 99)
            )
            page.screenshot(path=str(out / "context-citations.png"))
        browser.close()


def test_files_url_points_at_the_line_in_the_pr_files_view() -> None:
    from xplico.explainer.page import files_url

    anchor = hashlib.sha256(b"src/a.py").hexdigest()
    base = "https://github.com/acme/shop/pull/12/files#diff-" + anchor
    assert files_url("acme/shop", "12", "src/a.py") == base
    assert files_url("acme/shop", "12", "src/a.py", 42) == base + "R42"
    assert files_url("acme/shop", "12", "src/a.py", 7, removed=True) == base + "L7"


def test_system_view_counts_files_cited_by_group_boxes() -> None:
    from xplico.explainer.page import not_covered

    mapping = {"pr": "acme/shop#12", "files": [{"path": "loader.go"}, {"path": "errors.go"}]}
    board = {
        "scenes": [
            {"type": "groups", "groups": [{"items": [{"id": "load", "line": "loader.go:-7"}]}]}
        ]
    }

    summary = not_covered(board, mapping)

    assert "Scenes cite 1 of 2 changed files." in summary
    assert "<code>loader.go</code>" not in summary
    assert "<code>errors.go</code>" in summary


def test_system_view_counts_files_cited_by_receipt_rows() -> None:
    from xplico.explainer.page import not_covered

    mapping = {"pr": "acme/shop#12", "files": [{"path": "loader.go"}, {"path": "errors.go"}]}
    board = {"scenes": [{"type": "list", "items": [], "rows": [{"line": "errors.go:3"}]}]}

    summary = not_covered(board, mapping)

    assert "Scenes cite 1 of 2 changed files." in summary
    assert "<code>errors.go</code>" not in summary


def test_page_carries_the_board_and_one_hunk_target_per_code_row(tmp_path: Path) -> None:
    from xplico.explainer.page import render_page

    m, board, line = _change()
    path = board["scenes"][1]["file"]
    page = render_page(board, m, tmp_path, 12.5, has_video=True, infographic=b"png")
    data = _data(page)

    assert data["board"] == board
    assert data["targets"][0] == []
    [target] = data["targets"][1]
    assert target == {
        "label": f"{path} line {line['new']}",
        "url": _blob(m, path, line["new"]),
        "hunk": target["hunk"],
        "key": f"+{line['new']}",
    }
    hunk = data["hunks"][target["hunk"]]
    assert f"data-k='+{line['new']}'" in hunk
    assert (tmp_path / "page.html").read_text() == page
    assert "<audio id='narr' preload='auto' src=video.mp4>" in page
    assert "<img src='data:image/png;base64,cG5n'" in page
    for gone in ("card.png", "card.html", "no CI", " files · "):
        assert gone not in page


def test_play_works_after_moving_only_the_page(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.page import render_page
    from xplico.explainer.render import silence

    m, board, _ = _change()
    for i, scene in enumerate(board["scenes"]):
        scene.update(start=i * 4, end=(i + 1) * 4)
    silence(8, tmp_path / "narration.wav")
    render_page(board, m, tmp_path, 8, has_video=True)
    standalone = tmp_path / "standalone"
    standalone.mkdir()
    moved = (tmp_path / "page.html").rename(standalone / "page.html")
    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True, args=["--mute-audio"])
        page = browser.new_page()
        page.goto(moved.as_uri())
        page.locator("#play").click()
        page.wait_for_function("document.querySelector('#narr').currentTime > 0.2")
        page.locator("#next").click()
        page.wait_for_function("document.querySelector('#narr').currentTime > 4.1")
        page.screenshot(path=tmp_path / "standalone-playing.png")
        page.locator("#play").click()
        assert page.locator("#narr").evaluate("audio => audio.paused")
        browser.close()


def test_page_without_video_or_infographic_has_no_audio_source_or_dialog(tmp_path: Path) -> None:
    from xplico.explainer.page import render_page

    m, board, _ = _change()
    page = render_page(board, m, tmp_path, 0.0, has_video=False, infographic=None)
    assert "<audio id='narr' preload='auto'></audio>" in page
    assert "id='info'" not in page and "id='info-open'" not in page


def test_scene_summary_fallback_is_escaped_once_and_skip_link_needs_review(tmp_path: Path) -> None:
    from xplico.explainer.page import render_page

    m, board, _ = _change()
    board["scenes"][1]["say"] = ["Use `run` on <tag>."]
    page = render_page(board, m, tmp_path, 0.0, has_video=False)
    assert "<code>run</code> on &lt;tag&gt;." in page
    assert "&lt;code&gt;run&lt;/code&gt;" not in page
    assert "<a class='pg-skip' href='#priorities'>" in page

    bare = {"scenes": [{"type": "title", "say": ["Only a title."]}]}
    bare_page = render_page(bare, m, tmp_path, 0.0, has_video=False)
    assert "<a class='pg-skip'" not in bare_page
    assert "id='priorities'" not in bare_page


def test_header_infographic_opens_while_the_hunk_panel_is_open(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from test_page_mobile_reflow import _png
    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend

    m, board, _ = _change()
    render(board, m, verify_board(board, m), tmp_path, NoneBackend(), None, keys_only=True)
    render_page(board, m, tmp_path, 0.0, has_video=False, infographic=_png(320, 180))
    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.goto((tmp_path / "page.html").as_uri())
        page.wait_for_function("window.xplicoPage !== undefined")
        page.locator("#strip button").nth(1).click()
        page.locator("#scale .pg-hit").first.click()
        page.wait_for_selector("#panel:not([hidden])")
        page.click("#info-open")
        page.wait_for_function("document.querySelector('#info').open")
        page.wait_for_function("document.querySelector('#info img').naturalWidth === 320")
        browser.close()


def test_outro_hands_off_to_github_in_video_and_clickable_page(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend

    m, board, _ = _change()
    board["scenes"].append(
        {
            "type": "outro",
            "l1": "The diff adds one line.",
            "l2": "Start with this change.",
            "say": ["Start with this change."],
            "cues": [
                {"at": [0, 0.0], "do": "l1"},
                {"at": [0, 0.5], "do": "l2"},
                {"at": [0, 0.9], "do": "cmd"},
            ],
        }
    )
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True)
    render_page(board, m, tmp_path, board["scenes"][-1]["end"], has_video=False)
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.goto((tmp_path / "player.html").as_uri())
        page.wait_for_function("window.ready === true")
        page.evaluate("window.seek(window.BOARD.scenes.at(-1).end - 0.5)")
        assert page.locator(".outro .cmd").inner_text().startswith("Review on GitHub ")
        assert "xplico map" not in page.locator(".outro").inner_text()
        page.screenshot(path=str(tmp_path / "video-outro.png"))
        page.goto((tmp_path / "page.html").as_uri())
        page.locator("#strip button").last.click()
        assert page.locator(".outro .cmd").inner_text().startswith("Review on GitHub ")
        assert board["scenes"][-1]["url"] in page.locator(".outro .cmd").inner_text()
        page.screenshot(path=str(tmp_path / "page-outro.png"))
        browser.close()


def _groups_change() -> tuple[dict[str, Any], dict[str, Any], list[tuple[str, int, str]]]:
    """A groups scene whose two items are different names, each cited from its own added line.

    The names come from the pull request's code file, so the board shows its behavior file.
    """
    m = json.loads(MAP.read_text())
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
    board = {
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
                        "items": [{"id": "a0", "text": wa}],
                    },
                    {
                        "id": "g1",
                        "title": "Target",
                        "sub": "before the run",
                        "col": 1,
                        "row": True,
                        "items": [{"id": "a1", "text": wb}],
                    },
                ],
                "cite": [{"line": f"{pa}:{na}", "match": wa}, {"line": f"{pb}:{nb}", "match": wb}],
                "say": ["The first name now feeds the second name in this change."],
                "cues": [
                    {"at": [0, 0.0], "do": "show", "ids": ["g0", "g1"], "step": 0.3},
                    {"at": [0, 0.2], "do": "arrow", "from": "a0", "to": "a1", "label": "feeds"},
                ],
                "hold": 1,
            },
        ]
    }
    return m, board, picks


def test_page_footer_receipts_open_their_lines_on_github(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend

    m, board, picks = _groups_change()
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True)
    render_page(board, m, tmp_path, board["scenes"][-1]["end"], has_video=False)
    owner_repo, number = str(m["pr"]).split("#")
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.route("https://github.com/**", lambda route: route.fulfill(body="github"))
        page = context.new_page()
        page.goto((tmp_path / "page.html").as_uri())
        page.locator("#strip button").nth(1).click()
        links = page.locator("#scale .efoot a")
        page.wait_for_function("document.querySelectorAll('#scale .efoot a').length > 0")
        hrefs = [links.nth(i).get_attribute("href") for i in range(links.count())]
        assert hrefs == [_blob(m, p, n) for p, n, _ in picks]
        with context.expect_page() as opened:
            links.first.click()
        assert opened.value.url == hrefs[0]
        page.locator("#strip button").first.click()
        heads = page.locator("#scale .efoot a")
        page.wait_for_function("document.querySelectorAll('#scale .efoot a').length === 2")
        assert (
            heads.nth(1).get_attribute("href")
            == f"https://github.com/{owner_repo}/commit/{m['head_sha']}"
        )
        assert (
            page.locator(".meta a").get_attribute("href")
            == f"https://github.com/{owner_repo}/pull/{number}"
        )
        page.screenshot(path=str(tmp_path / "page-receipts.png"))
        browser.close()


def test_url_in_a_code_row_opens_its_line_on_github(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend

    url = "https://mvgzdcqhdruhjoexbdqp.supabase.co"
    m, board, line = _change()
    line["text"] = f"base = os.environ.get('SUPABASE_URL') or '{url}'"
    board["scenes"][1]["rows"][0]["text"] = line["text"]
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True)
    page_html = render_page(board, m, tmp_path, 4.0, has_video=False)
    data = _data(page_html)
    hunk = data["hunks"][data["targets"][1][0]["hunk"]]
    line_url = _blob(m, board["scenes"][1]["file"], line["new"])
    assert url in _link_texts(hunk, line_url), "the URL is not one link to its line"
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        page.goto((tmp_path / "page.html").as_uri())
        page.locator("#strip button").nth(1).click()
        page.wait_for_function("document.querySelectorAll('.drow a').length > 0")
        links = page.locator(".drow a")
        assert [links.nth(i).get_attribute("href") for i in range(links.count())] == [line_url]
        assert links.first.text_content() == url
        browser.close()


def test_commit_sha_and_file_line_in_a_code_row_open_the_line(tmp_path: Path) -> None:
    # 2026-10-15 click audit on linkedin-mdp #5: action pins and a `client.py:124` note
    # in changed lines showed as bare references.
    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend

    sha = "11d5960a326750d5838078e36cf38b85af677262"
    m, board, line = _change()
    line["text"] = f"pin = 'actions/checkout@{sha}'  # see client.py:124"
    board["scenes"][1]["rows"][0]["text"] = line["text"]
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True)
    data = _data(render_page(board, m, tmp_path, 4.0, has_video=False))
    hunk = data["hunks"][data["targets"][1][0]["hunk"]]
    line_url = _blob(m, board["scenes"][1]["file"], line["new"])
    for ref in (sha, "client.py:124"):
        assert ref in _link_texts(hunk, line_url), ref + " is not one link to its line"


def test_arrow_points_from_source_edge_to_target_edge_and_renames_nothing(
    tmp_path: Path,
) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.check import verify_board
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend

    m, board, picks = _groups_change()
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True)
    arrow = next(c for c in board["scenes"][1]["cues"] if c["do"] == "arrow")
    probe = (
        "(() => { const box = id => document.querySelector('.pill[data-id=' + JSON.stringify(id) + ']');"
        " const rect = el => { const r = el.getBoundingClientRect();"
        " return { l: r.left, t: r.top, r: r.right, b: r.bottom }; };"
        " const a = document.querySelector('.garrow');"
        " const head = a && a.querySelector('.head');"
        " return { texts: [box('a0'), box('a1')].map(el => el.querySelector('.pt').textContent),"
        " clones: document.querySelectorAll('.pill.fly').length,"
        " op: a ? +getComputedStyle(a).opacity : -1,"
        " points: head ? head.getAttribute('points') : '',"
        " tip: a ? [+a.dataset.x2, +a.dataset.y2] : [], tail: a ? [+a.dataset.x1, +a.dataset.y1] : [],"
        " src: rect(box('a0')), dst: rect(box('a1')),"
        " label: a ? document.querySelector('.galabel').textContent : '' }; })()"
    )

    def near_edge(point: list[float], r: dict[str, float]) -> bool:
        x, y = point
        inside = r["l"] - 14 <= x <= r["r"] + 14 and r["t"] - 14 <= y <= r["b"] + 14
        deep = r["l"] + 14 < x < r["r"] - 14 and r["t"] + 14 < y < r["b"] - 14
        return inside and not deep

    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto((tmp_path / "player.html").as_uri())
        page.wait_for_function("window.ready === true")
        names = [picks[0][2], picks[1][2]]
        page.evaluate(f"window.seek({arrow['t'] - 0.1})")
        before = page.evaluate(probe)
        assert before["op"] == 0 and before["texts"] == names
        for later in (0.25, 0.6, 1.2):
            page.evaluate(f"window.seek({arrow['t'] + later})")
            seen = page.evaluate(probe)
            assert seen["texts"] == names and seen["clones"] == 0
        assert seen["op"] == 1 and seen["label"] == "feeds"
        assert len(seen["points"].split()) == 3
        assert near_edge(seen["tail"], seen["src"]) and near_edge(seen["tip"], seen["dst"])
        assert seen["tip"][0] > seen["tail"][0]
        page.screenshot(path=str(tmp_path / "arrow.png"))
        browser.close()


def test_list_scene_cites_open_their_lines_on_github(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend

    m, board, picks = _groups_change()
    board["scenes"].append(
        {
            "type": "list",
            "big": "Names",
            "label": "Cited names",
            "code": True,
            "items": [{"text": w, "cite": f"{p}:{n}"} for p, n, w in picks],
            "say": ["Both names come from added lines."],
            "cues": [{"at": [0, 0.0], "do": "items", "step": 0.3}],
        }
    )
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True)
    render_page(board, m, tmp_path, board["scenes"][-1]["end"], has_video=False)
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.route("https://github.com/**", lambda route: route.fulfill(body="github"))
        page = context.new_page()
        page.goto((tmp_path / "page.html").as_uri())
        page.locator("#strip button").nth(2).click()
        page.wait_for_function("document.querySelectorAll('.list .c a').length === 2")
        links = page.locator(".list .c a")
        hrefs = [links.nth(i).get_attribute("href") for i in range(links.count())]
        with context.expect_page(timeout=3000) as opened:
            links.first.press("Enter")
        opened.value.wait_for_load_state()
        assert opened.value.url == hrefs[0]
        assert page.locator("#panel").is_hidden()
        page.locator("#scale .pg-hit").first.press("Enter")
        assert page.locator("#panel").is_visible()
        page.keyboard.press("Escape")
        assert hrefs == [_blob(m, p, n) for p, n, _ in picks]
        assert [links.nth(i).inner_text() for i in range(2)] == [
            f"{p.rsplit('/', 1)[-1]}:{n}" for p, n, _ in picks
        ]
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_function("document.querySelector('#stage').clientWidth < 390")
        for locator in [links.first, page.locator("#scale .list code").first]:
            box = locator.bounding_box()
            assert box and box["height"] >= 13 and box["x"] + box["width"] <= 390
        page.screenshot(path=str(tmp_path / "list-cites.png"))
        browser.close()


def test_group_boxes_open_their_lines_and_the_reading_path_links_every_unit(
    tmp_path: Path,
) -> None:
    """The v4-a review: boxes on the first scenes were dead, and the page skipped most units."""
    from playwright.sync_api import sync_playwright

    from xplico.explainer.check import verify_board
    from xplico.explainer.page import files_url, render_page
    from xplico.explainer.render import render
    from xplico.explainer.units import units
    from xplico.explainer.voice import NoneBackend

    m, board, picks = _groups_change()
    all_units = units(m)
    board["reading"] = [
        {"units": [u["id"]], "say": "The change touches this part."} for u in all_units
    ]
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True)
    render_page(board, m, tmp_path, board["scenes"][-1]["end"], has_video=False)
    repo, number = m["pr"].split("#")
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        context.route("https://github.com/**", lambda route: route.fulfill(body="github"))
        page = context.new_page()
        page.goto((tmp_path / "page.html").as_uri())
        page.locator("#strip button").nth(1).click()
        page.wait_for_function("document.querySelectorAll('#scale .pill.pg-hit').length === 2")
        for (path, n, _), box in zip(picks, ("a0", "a1"), strict=True):
            page.locator(f"#scale .pill[data-id='{box}']").click()
            page.wait_for_selector("#panel:not([hidden])")
            assert page.locator("#panel").is_visible()
            assert page.locator("#panel-title").inner_text() == f"{path} line {n}"
            assert page.locator("#panel-gh").get_attribute("href") == _blob(m, path, n)
            assert page.locator("#panel-diff .hk-hit").count() == 1
            page.keyboard.press("Escape")
            page.wait_for_selector("#panel", state="hidden")
        receipts = page.locator("#receipts a")
        assert [receipts.nth(i).get_attribute("href") for i in range(receipts.count())] == [
            _blob(m, p, n) for p, n, _ in picks
        ]
        assert page.locator(".pg-key-i").count() == 5
        assert "reading path" in page.locator("#not-covered").inner_text()
        # 2026-10-18 vision review: the link said "the reading path" but the section it
        # opens was headed "Every change, in reading order" -- one section, two names.
        assert "reading path" in page.locator("#reading h2").first.inner_text().lower()
        names = page.locator("#reading .rd-name")
        assert names.count() == len(all_units)
        hrefs = {names.nth(i).get_attribute("href") for i in range(names.count())}
        assert hrefs == {
            _blob(m, u["path"], u["line"], u["removed"])
            if u["line"]
            else files_url(repo, number, u["path"])
            for u in all_units
        }
        # 2026-10-15 click audit: the path:line label beside each name was plain text.
        cites = page.locator("#reading .rd-p")
        assert cites.count() == len(all_units)
        for i in range(cites.count()):
            assert cites.nth(i).evaluate("e => e.tagName") == "A"
            assert cites.nth(i).get_attribute("href") == names.nth(i).get_attribute("href")
        fold = page.locator("#reading details.rd-code").first
        fold.locator("summary").click()
        assert fold.locator("table.hk tr").first.is_visible()
        with context.expect_page() as opened:
            names.first.click()
        assert opened.value.url == names.first.get_attribute("href")
        page.screenshot(path=str(tmp_path / "page-boxes.png"), full_page=True)
        browser.close()


def test_scene_tabs_name_each_scene_and_the_key_reads_the_same_on_page_and_stage(
    tmp_path: Path,
) -> None:
    """The 2026-10-16 v5 vision pass: the tabs read "2 groups" and "3 groups", and the page
    key said "Problem or removed" while the title scene said "Problem"."""
    import copy

    from playwright.sync_api import sync_playwright

    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend
    from xplico.tones import TONES

    m, board, _ = _groups_change()
    again = copy.deepcopy(board["scenes"][1])
    again["say"] = ["Then the second name takes over from the first name."]
    board["scenes"].insert(2, again)
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True)
    render_page(board, m, tmp_path, board["scenes"][-1]["end"], has_video=False)
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto((tmp_path / "page.html").as_uri())
        tabs = page.locator("#strip button")
        names = [tabs.nth(i).get_attribute("title") for i in range(tabs.count())]
        assert names == [
            "Title",
            "The first name now feeds the second name in this change",
            "Then the second name takes over from the first name",
        ]
        header = page.locator(".pg-key-i").all_inner_texts()
        tabs.first.click()
        page.wait_for_selector("#scale .ckey span")
        stage = page.locator("#scale .ckey span").all_inner_texts()
        assert header == stage == [t[0] for t in TONES.values()]
        browser.close()


def test_scene_names_suffix_collision_picks_smallest_free_suffix() -> None:
    from xplico.explainer.page import scene_names

    board = {
        "scenes": [
            {"type": "groups", "groups": [], "label": "X (2)", "say": [], "cues": []},
            {"type": "groups", "groups": [], "label": "X", "say": [], "cues": []},
            {"type": "groups", "groups": [], "label": "X", "say": [], "cues": []},
        ]
    }
    assert scene_names(board) == ["X (2)", "X", "X (3)"]


def test_reading_fold_reads_like_a_github_hunk() -> None:
    """The v5-b `main` fold ran −126, +156, +157, −132: changed lines only, one number column.

    The fold now keeps diff order with the unchanged lines between, an old and a new number
    column, and each unit line once."""
    from xplico.explainer.page import reading_html
    from xplico.explainer.units import key, units

    m = json.loads((ROOT / "tests/data/explainer/maps/pr14.json").read_text())
    u = next(u for u in units(m) if u["id"].endswith("collect_private_source.py::collect_sources"))
    f = next(f for f in m["files"] if f["path"] == u["path"])
    board = {"scenes": [], "reading": [{"units": [u["id"]], "say": "It collects the sources."}]}
    fold = reading_html(board, m)
    rows = re.findall(
        r"<tr class='(hk-add|hk-del|hk-ctx)[^']*' data-k='([^']*)'>"
        r"<td class='hk-n'>(.*?)</td><td class='hk-n'>(.*?)</td>",
        fold,
    )
    shown = [k for _, k, _, _ in rows]
    order = [key(ln) for h in f["hunks"] for ln in h["lines"]]
    assert shown == sorted(shown, key=order.index), "fold rows leave diff order"
    assert {key(ln) for ln in u["lines"]} <= set(shown)
    assert any(cls == "hk-ctx" for cls, _, _, _ in rows), "no unchanged line between changes"
    for cls, _, old, new in rows:
        assert bool(old) == (cls != "hk-add") and bool(new) == (cls != "hk-del"), cls


def _ln(op: str, n: int, text: str, old: int | None = None) -> dict[str, Any]:
    """One diff line; added lines carry a new number, removed an old one, context both."""
    if op == "+":
        return {"op": "+", "new": n, "text": text}
    if op == "-":
        return {"op": "-", "old": n, "text": text}
    return {"op": " ", "old": old if old is not None else n, "new": n, "text": text}


def test_fold_shows_only_its_unit_with_github_context_and_counted_gaps() -> None:
    """2026-10-16 v5 vision review: a "module lines" card dumped 119 rows of other cards' code,
    grey with no key; a fold opened on "self._client, request," with no line above it; and a
    bare "⋯" hid lines between hunks without a count."""
    import re as _re

    from xplico.explainer.page import fold_rows

    first = [_ln(" ", n, f"ctx {n}") for n in range(1, 8)]
    first += [_ln("+", 8, "return _call("), _ln("+", 9, "self._client,")]
    first += [_ln("+", n, f"other {n}") for n in range(10, 30)]
    first += [_ln("+", 30, "CONSTANT = 1"), _ln(" ", 31, "tail 31"), _ln(" ", 32, "tail 32")]
    second = [_ln(" ", 60, "far 60"), _ln("+", 61, "LAST = 2")]
    f = {"path": "pkg/mod.py", "hunks": [{"lines": first}, {"lines": second}]}
    u = {
        "lines": [
            ln
            for ln in first + second
            if ln["text"] in ("self._client,", "CONSTANT = 1", "LAST = 2")
        ]
    }
    rows = fold_rows(u, f, "o/r", "1")
    shown = [int(k) for k in _re.findall(r"data-k='\+(\d+)'", "".join(rows))]
    gaps = [r for r in rows if "hk-gap" in r]
    assert 8 in shown and 6 in shown, "no lead-in context above the unit's first line"
    assert 5 not in shown, "more than 3 lines of lead-in context"
    assert not any(15 <= n <= 24 for n in shown), "other cards' lines dumped into this fold"
    assert any("14 lines" in g and "other cards" in g for g in gaps), gaps
    assert any("27 unchanged lines" in g for g in gaps), (
        "the jump between hunks: no count, or a new name"
    )
    assert all(_re.search(r"\d", g) for g in gaps), "a gap row without a count"


def test_fold_draws_nested_helper_lines_as_its_own() -> None:
    """A nested handler showed twice: grey inside its test, then again as its own card."""
    from xplico.explainer.page import fold_rows

    lines = [_ln("+", n, f"line {n}") for n in range(1, 10)]
    f = {"path": "tests/t.py", "hunks": [{"lines": lines}]}
    u = {"lines": [ln for ln in lines if ln["new"] not in (4, 5, 6)]}
    inner = frozenset({"+4", "+5", "+6"})
    rows = fold_rows(u, f, "o/r", "1", inside=inner)
    assert not any("hk-dim" in r for r in rows), "nested helper lines drawn grey"
    assert len(rows) == 9


def test_fold_rows_carry_the_video_syntax_colors_and_keep_links() -> None:
    """2026-10-16 review: fold rows were one grey colour, so keywords, strings and names
    read the same. The page now paints rows with the video's highlighter."""
    import re as _re

    from xplico.explainer.highlight import paint_map
    from xplico.explainer.page import fold_rows

    line = {"op": "+", "new": 1, "text": "def fetch(n: int) -> str:  # one call"}
    url = {"op": "+", "new": 2, "text": '    return "https://example.com/x" * 2'}
    m = {
        "head_sha": "",
        "base_sha": "",
        "files": [{"path": "a.py", "hunks": [{"lines": [line, url]}]}],
    }
    f = paint_map(m, None)["files"][0]
    rows = "".join(fold_rows({"lines": f["hunks"][0]["lines"]}, f, "o/r", "1"))
    assert "<span class='t-k'>def</span>" in rows, rows
    assert _re.search(r"<span class='t-c'>[^<]*one call", rows), "comment not painted"
    assert _re.search(r"<span class='t-n'>2</span>", rows), "number not painted"
    link = _re.search(r"<a href='[^']*'[^>]*>(.*?)</a>", rows.split("return", 1)[1])
    assert link and _re.sub(r"<[^>]+>", "", link.group(1)) == "https://example.com/x", (
        "URL link split"
    )
    assert "t-s" in link.group(1), "string colour lost inside the link"


def test_blank_changed_lines_never_draw_grey() -> None:
    """2026-10-16 review: removed blank lines 152-153 drew grey, so the caption claimed another
    card explained them. Blank lines belong to no card."""
    from xplico.explainer.page import fold_rows

    lines = [
        _ln("-", 1, "def gone():"),
        _ln("-", 2, "    return 1"),
        _ln("-", 3, ""),
        _ln(" ", 4, "def kept():", old=4),
    ]
    f = {"path": "a.py", "hunks": [{"lines": lines}]}
    rows = fold_rows({"lines": lines[:2]}, f, "o/r", "1")
    assert not any("hk-dim" in r for r in rows), rows


def test_fold_summary_counts_bright_rows_including_nested_helper() -> None:
    """2026-10-16 PR komaksym/leads-discovery#43: the card said 16 changed lines while its
    fold showed 28 bright added rows: nested helper lines draw bright by design, and the
    summary must count the bright rows the reader sees, never another card's dimmed lines."""
    import re as _re

    from xplico.explainer.page import _unit_html
    from xplico.explainer.units import key as unit_key

    own = [_ln("+", n, f"own {n}") for n in (10, 11, 12)]
    helper = [_ln("+", n, f"helper {n}") for n in (13, 14)]
    other = [_ln("+", n, f"other {n}") for n in (15, 16)]
    f = {
        "path": "pkg/mod.py",
        "status": "added",
        "hunks": [
            {
                "lines": [
                    _ln(" ", 7, "ctx 7"),
                    _ln(" ", 8, "ctx 8"),
                    _ln(" ", 9, "ctx 9"),
                    *own,
                    *helper,
                    *other,
                    _ln(" ", 17, "ctx 17"),
                ]
            }
        ],
    }
    u = {
        "id": "pkg/mod.py::test_x",
        "path": "pkg/mod.py",
        "role": "test",
        "kind": "test",
        "name": "test_x",
        "status": "added",
        "line": 10,
        "removed": False,
        "lines": own,
    }
    frag = _unit_html(u, f, "o/r", "1", None, frozenset(unit_key(ln) for ln in helper))
    summary = _re.search(r"<summary>(\d+) changed lines?</summary>", frag)
    assert summary, frag
    bright = len(_re.findall(r"<tr class='hk-add'", frag))
    assert bright == len(own) + len(helper) == 5
    assert int(summary.group(1)) == bright
    for ln in other:
        row = _re.search(f"<tr class='([^']*)' data-k='[+]{ln['new']}'>", frag)
        assert row and "hk-dim" in row.group(1), f"line {ln['new']} of another card draws bright"


def test_added_image_file_renders_inline_with_github_link(tmp_path: Path) -> None:
    """2026-10-16 PR komaksym/linkedin-mdp#5: an added jpg showed only the binary note."""
    import base64 as _b64
    import re as _re
    import subprocess as _sp

    from xplico.explainer.page import _unit_html, files_url

    png = _b64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )
    repo = tmp_path / "repo"
    (repo / "docs/images").mkdir(parents=True)
    (repo / "docs/images/pic.png").write_bytes(png)
    _sp.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    _sp.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    _sp.run(
        ["git", "-c", "user.email=t@t.t", "-c", "user.name=t", "commit", "-m", "img"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    head = _sp.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()
    u: dict[str, Any] = {
        "id": "docs/images/pic.png",
        "path": "docs/images/pic.png",
        "role": "docs",
        "kind": "file",
        "name": "docs/images/pic.png",
        "status": "added",
        "line": None,
        "removed": False,
        "lines": [],
    }
    f = {"path": "docs/images/pic.png", "status": "added", "hunks": []}
    frag = _unit_html(u, f, "o/r", "1", git_dir=str(repo / ".git"), head_sha=head, base_sha=head)
    url = files_url("o/r", "1", "docs/images/pic.png")
    assert f"<img src='data:image/png;base64,{_b64.b64encode(png).decode()}'" in frag
    assert "alt='docs/images/pic.png'" in frag
    assert "max-width:100%" in frag
    assert f"<a href='{url}'" in frag
    plain = _unit_html(u, f, "o/r", "1")
    assert "<img" not in plain
    assert "Image file; open it on GitHub" in _re.sub(r"<[^>]+>", "", plain)
    assert f"<a href='{url}'" in plain


def test_changed_file_without_lines_says_why_and_links_its_lines_on_github() -> None:
    """2026-10-20 pythonarcade/arcade#2977: CHANGELOG.md (72 KB, +1 line) read "binary or empty"."""
    import re as _re

    from xplico.explainer.page import _unit_html, files_url

    u: dict[str, Any] = {
        "id": "CHANGELOG.md",
        "path": "CHANGELOG.md",
        "role": "docs",
        "kind": "file",
        "name": "CHANGELOG.md",
        "status": "modified",
        "line": None,
        "removed": False,
        "lines": [],
    }
    f = {
        "path": "CHANGELOG.md",
        "status": "modified",
        "kind": "opaque",
        "added": 1,
        "removed": 0,
        "hunks": [],
    }
    frag = _unit_html(u, f, "o/r", "1")
    text = _re.sub(r"<[^>]+>", "", frag)
    assert "binary or empty" not in text
    assert "1 changed line is not shown here" in text
    assert f"<a href='{files_url('o/r', '1', 'CHANGELOG.md')}'" in frag
    empty = dict(f, added=0, kind="code")
    assert "No text lines (binary or empty file)." in _re.sub(
        r"<[^>]+>", "", _unit_html(u, empty, "o/r", "1")
    )


def test_long_scene_tab_name_ends_on_a_clause_and_keeps_lists_whole() -> None:
    """2026-10-16 PR #43: the tab read \"checks connect errors, size...\", cut inside a list."""
    from xplico.explainer.page import scene_names

    say = (
        "Now `_call` hands each request to `safe_transport_call`, "
        "which checks connect errors, response size and HTTP status before any body read."
    )
    listed = (
        "Four new tests cover normalize, similarity, match_names, tier, score, rank, "
        "the old loop and a lot more words"
    )
    board = {"scenes": [{"type": "groups", "say": [say]}, {"type": "groups", "say": [listed]}]}
    first, second = scene_names(board)
    assert first == "Now _call hands each request to safe_transport_call"
    assert second.endswith("…") and "normalize, similarity" in second


def test_scene_tab_keeps_quotes_on_a_plain_word_code_span() -> None:
    """2026-10-16 PR #5: the tab read \"the text old\" after the backticks were dropped."""
    from xplico.explainer.page import scene_names

    say = "The test Doc has a note, a begin marker, the text `old`, an end marker and `_call`."
    (name,) = scene_names({"scenes": [{"type": "groups", "say": [say]}]})
    assert "the text “old”," in name
    assert name.endswith("and _call")


def test_long_code_lines_wrap_inside_their_reading_fold(tmp_path: Path) -> None:
    """2026-10-18 vision review: fold rows such as line 115 ran off the card mid-word at
    "the current revi", with no scroll cue, in the dark and lab sheet pages."""
    from playwright.sync_api import sync_playwright

    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.render import render
    from xplico.explainer.units import units
    from xplico.explainer.voice import NoneBackend

    m, board, _ = _groups_change()
    tail = "  # " + " ".join(["the current revision does not match"] * 8) + " " + "y" * 160
    for f in m["files"]:
        for h in f["hunks"]:
            for ln in h["lines"]:
                ln["text"] = ln["text"] + tail
    board["reading"] = [{"units": [u["id"]], "say": "This part changes."} for u in units(m)]
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True)
    for name in ("dark", "sorting"):
        out = tmp_path / name
        render_page(board, m, out, board["scenes"][-1]["end"], has_video=False, look_name=name)
        with sync_playwright() as driver:
            browser = driver.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.goto((out / "page.html").as_uri())
            page.evaluate(
                "document.querySelectorAll('#reading details.rd-code').forEach(d => d.open = true)"
            )
            spill = page.evaluate(
                """() => [...document.querySelectorAll('#reading details.rd-code')].flatMap(d => {
                    const edge = d.getBoundingClientRect().right + 1;
                    return [...d.querySelectorAll('td')]
                        .filter(c => c.getBoundingClientRect().right > edge)
                        .map(c => c.textContent.slice(0, 40));
                })"""
            )
            page.screenshot(path=str(out / "folds.png"))
            browser.close()
        assert spill == [], f"{name}: fold cells spill past the card: {spill[:3]}"


def test_a_title_code_span_reads_as_code_never_as_backticks(tmp_path: Path) -> None:
    """2026-10-19 nicegui #6380: "Fix `ui.scene` objects" showed its backticks on the page."""
    from playwright.sync_api import sync_playwright

    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend

    m, board, _ = _groups_change()
    m["title"] = "Fix `ui.scene` objects created early"
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True)
    render_page(board, m, tmp_path, board["scenes"][-1]["end"], has_video=False)
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.goto((tmp_path / "page.html").as_uri())
        page.wait_for_selector("#scale .ptitle span")
        assert page.inner_html(".pg-head h1") == "Fix <code>ui.scene</code> objects created early"
        assert page.title() == "Fix ui.scene objects created early"
        assert page.text_content("#scale .ptitle") == "Fix ui.scene objects created early"
        browser.close()


def test_tabs_start_with_a_capital_and_count_scenes_name_what_they_count() -> None:
    """2026-10-19 v14: tabs read "lines added", "new tests" and "core: queue moves"."""
    from xplico.explainer.page import scene_names

    board = {
        "scenes": [
            {"type": "diff", "label": "core: queue moves, refresh on query", "say": ["x."]},
            {"type": "diff", "label": "_get_counts, line for line", "say": ["x."]},
            {
                "type": "bars",
                "label": "lines added",
                "say": ["Most added lines sit in the grid index."],
            },
            {"type": "list", "label": "new tests", "say": ["New tests cover moved sprites."]},
        ]
    }
    assert scene_names(board) == [
        "Core: queue moves, refresh on query",
        "_get_counts, line for line",
        "Most added lines sit in the grid index",
        "New tests cover moved sprites",
    ]


def test_code_line_under_a_callout_opens_its_hunk(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend

    m, board, line = _change()
    board["scenes"][1]["cues"].append(
        {"at": [0, 0.0], "do": "note", "line": str(line["new"]), "text": "shared helper"}
    )
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True)
    render_page(board, m, tmp_path, board["scenes"][-1]["end"], has_video=False)

    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto((tmp_path / "page.html").as_uri())
        page.locator("#strip button").nth(1).click()
        page.locator("#scale .pg-hit").click(timeout=2000)
        assert page.locator("#panel").is_visible()
        assert page.locator("#panel-diff .hk-hit").count() == 1
        page.screenshot(path=str(tmp_path / "callout-hunk.png"))
        browser.close()


def test_code_html_drops_token_classes_the_highlighter_never_emits() -> None:
    from xplico.explainer.page import _code_html

    out = _code_html("x = 1", "https://github.com/o/r/blob/s/a.py#L1", [
        {"text": "x", "cls": "k' onmouseover='alert(1)"},
        {"text": " = ", "cls": ""},
        {"text": "1", "cls": "n"},
    ])  # fmt: skip

    assert "onmouseover" not in out
    assert "<span class='t-n'>1</span>" in out


def test_oversized_image_is_never_read_into_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from xplico.explainer import page

    work = tmp_path / "work"
    work.mkdir()
    (work / "big.png").write_bytes(b"\x89PNG" + b"0" * (page.IMAGE_LIMIT + 1))
    git = ["git", "-C", str(work), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "big.png"], check=True)
    subprocess.run([*git, "commit", "-qm", "big"], check=True)
    head = subprocess.run(
        [*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()

    def refuse(*_: object) -> object:
        raise AssertionError("an oversized image must not be read")

    monkeypatch.setattr(page, "_git_reader", refuse)
    out = page._image_html("big.png", "added", "https://github.com/o/r/blob/s/big.png",
                           str(work / ".git"), head, head)  # fmt: skip

    assert out is not None and "Image file;" in out


def test_seek_mounts_the_scene_that_holds_the_time(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.render import render
    from xplico.explainer.voice import NoneBackend

    m, board, _ = _change()
    facts = verify_board(board, m)
    render(board, m, facts, tmp_path, NoneBackend(), None, keys_only=True)
    render_page(board, m, tmp_path, 4.0, has_video=False)
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.goto((tmp_path / "page.html").as_uri())
        page.wait_for_function("window.xplicoPage !== undefined")
        second = page.evaluate("window.XPLICO.board.scenes[1].start")
        page.evaluate(f"window.xplicoPage.seek({second} + 0.01)")
        assert page.evaluate("window.xplicoPage.scene()") == 1
        assert page.locator("#strip button").nth(1).get_attribute("aria-current") == "step"
        browser.close()


def test_operations_source_chips_carry_visible_non_numeric_labels(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.page import render_page

    m = {
        "pr": "org/repo#29",
        "title": "System View labeled source chips",
        "author": "alice",
        "base_sha": "a" * 40,
        "head_sha": "b" * 40,
        "files": [
            {
                "path": "src/config.py",
                "kind": "code",
                "added": 2,
                "removed": 0,
                "hunks": [
                    {
                        "old_start": 1,
                        "new_start": 1,
                        "lines": [
                            {"op": "+", "new": 1, "text": "def load_config():"},
                            {"op": "+", "new": 2, "text": "    return True"},
                        ],
                    }
                ],
            }
        ],
    }
    board = {
        "header": "System View labeled source chips",
        "scenes": [
            {
                "type": "groups",
                "start": 0.0,
                "end": 5.0,
                "fade": [4.5, 5.0],
                "say": ["Config flows into the validator."],
                "sentences": [{"t": 0.0, "end": 4.5, "show": "Config flows into the validator."}],
                "groups": [
                    {
                        "id": "src",
                        "col": 0,
                        "title": "Config loader",
                        "items": [
                            {
                                "id": "it1",
                                "text": "load_config",
                                "line": "src/config.py:1",
                            },
                            {
                                "id": "it2",
                                "text": "2",
                                "line": "src/config.py:2",
                            },
                        ],
                    },
                    {
                        "id": "dst",
                        "col": 1,
                        "title": "Validator",
                        "items": [],
                    },
                    {
                        "id": "out",
                        "col": 2,
                        "title": "Runner",
                        "items": [],
                    },
                ],
                "cues": [
                    {"do": "arrow", "from": "src", "to": "dst", "label": "parsed", "t": 1.0},
                    {"do": "arrow", "from": "dst", "to": "out", "label": "ready", "t": 2.0},
                ],
                "cite": [{"line": "src/config.py:1", "match": "load_config"}],
            }
        ],
    }
    render_page(board, m, tmp_path, 5.0, has_video=False, look_name="sorting")
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto((tmp_path / "page.html").as_uri())
        page.wait_for_function(
            "document.querySelectorAll('#scale .source-dot.pg-hit').length === 2"
        )
        labels = page.eval_on_selector_all(
            "#scale .source-dot.pg-hit",
            "els => els.map(e => e.textContent.trim())",
        )
        assert labels == ["load_config", "config.py"]
        assert all(not label.isdigit() for label in labels)
        assert page.locator("#hint").is_visible()
        assert "chip" in page.locator("#hint").inner_text().lower()
        page.locator("#scale .source-dot.pg-hit").first.click()
        assert page.locator("#panel").is_visible()
        page.set_viewport_size({"width": 720, "height": 900})
        assert page.locator("#hint").is_visible()
        browser.close()


def _long_hunk_page(tmp_path: Path) -> Path:
    """A groups page whose one target sits at the end of a 60-line hunk."""
    from xplico.explainer.page import render_page

    lines: list[dict[str, Any]] = [
        {"op": " ", "old": n, "new": n, "text": f"value_{n} = {n}"} for n in range(1, 59)
    ]
    lines.append({"op": " ", "old": 59, "new": 59, "text": "def check():"})
    lines.append({"op": "+", "old": None, "new": 60, "text": "    return " + "value_" * 20})
    m: dict[str, Any] = {
        "pr": "org/repo#29",
        "title": "Long hunk page",
        "author": "alice",
        "base_sha": "a" * 40,
        "head_sha": "b" * 40,
        "files": [
            {
                "path": "src/config.py",
                "kind": "code",
                "added": 1,
                "removed": 0,
                "hunks": [{"old_start": 1, "new_start": 1, "lines": lines}],
            }
        ],
    }
    board: dict[str, Any] = {
        "header": "Long hunk page",
        "scenes": [
            {
                "type": "groups",
                "start": 0.0,
                "end": 5.0,
                "fade": [4.5, 5.0],
                "say": ["Config flows into the validator."],
                "sentences": [{"t": 0.0, "end": 4.5, "show": "Config flows into the validator."}],
                "groups": [
                    {
                        "id": "src",
                        "col": 0,
                        "title": "Loader",
                        "items": [{"id": "it1", "text": "check", "line": "src/config.py:60"}],
                    },
                    {"id": "dst", "col": 1, "title": "Validator", "items": []},
                    {"id": "out", "col": 2, "title": "Runner", "items": []},
                ],
                "cues": [
                    {"do": "arrow", "from": "src", "to": "dst", "label": "parsed", "t": 1.0},
                    {"do": "arrow", "from": "dst", "to": "out", "label": "ready", "t": 2.0},
                ],
                "cite": [{"line": "src/config.py:60", "match": "return"}],
            }
        ],
    }
    render_page(board, m, tmp_path, 5.0, has_video=False, look_name="sorting")
    return tmp_path / "page.html"


def test_open_hunk_selection_stays_in_viewport_on_desktop_and_mobile(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    page_path = _long_hunk_page(tmp_path)
    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True, args=["--mute-audio"])
        for width, height in [(1440, 900), (390, 844)]:
            page = browser.new_page(viewport={"width": width, "height": height})
            page.goto(page_path.as_uri())
            page.wait_for_selector("#scale .source-dot.pg-hit")
            page.locator("#scale .source-dot.pg-hit").press("Enter")
            assert page.locator("#panel").is_visible()
            hit = page.locator("#panel-diff .hk-hit")
            assert hit.locator(".hk-t").text_content() == "    return " + "value_" * 20
            assert page.locator("#panel-diff").evaluate("p => p.scrollWidth === p.clientWidth")
            assert hit.locator("span").count() >= 1, "drawer row carries no syntax colours"
            box = hit.bounding_box()
            assert box is not None and box["y"] >= 0 and box["y"] + box["height"] <= height
            panel = page.locator("#panel").bounding_box()
            assert panel is not None and panel["y"] >= 0
            assert panel["y"] + panel["height"] <= height + 1
            assert page.locator("#panel-gh").get_attribute("href") == (
                "https://github.com/org/repo/blob/" + "b" * 40 + "/src/config.py#L60"
            )
            page.keyboard.press("Escape")
            assert page.locator("#panel").is_hidden()
            assert page.evaluate(
                "() => document.activeElement === document.querySelector('#scale .source-dot.pg-hit')"
            )
            page.close()
        browser.close()


def test_stage_labels_are_legible_at_mobile_width(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    page_path = _long_hunk_page(tmp_path)
    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True, args=["--mute-audio"])
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.goto(page_path.as_uri())
        page.wait_for_selector("#scale .source-dot.pg-hit")
        chip = page.locator("#scale .source-dot.pg-hit").first.bounding_box()
        assert chip is not None and chip["height"] >= 15, chip
        title = page.locator("#scale svg text", has_text="Loader").first.bounding_box()
        assert title is not None and title["height"] >= 10, title
        browser.close()


def test_page_title_override_labels_the_pr_title_as_metadata(tmp_path: Path) -> None:
    from xplico.explainer.page import render_page

    m, board, _ = _change()
    m["title"] = "Add a `thing` parameter"
    board = {**board, "page_title": "empty_value <b>is</b> a class attribute"}
    page = render_page(board, m, tmp_path, 0.0, has_video=False)
    title = re.search(r"<title>(.*?)</title>", page)
    heading = re.search(r"<h1>(.*?)</h1>", page)
    assert title and heading
    assert title.group(1) == "empty_value &lt;b&gt;is&lt;/b&gt; a class attribute"
    assert heading.group(1) == "empty_value &lt;b&gt;is&lt;/b&gt; a class attribute"
    assert "<b>is</b>" not in heading.group(1)
    assert "Original PR title (metadata): Add a `thing` parameter" in page
    assert m["title"] == "Add a `thing` parameter", "captured map title mutated"

    for blank in (None, "", "   "):
        fallback_board = dict(board)
        if blank is None:
            fallback_board.pop("page_title", None)
        else:
            fallback_board["page_title"] = blank
        page = render_page(fallback_board, m, tmp_path, 0.0, has_video=False)
        heading = re.search(r"<h1>(.*?)</h1>", page)
        title = re.search(r"<title>(.*?)</title>", page)
        assert heading and title
        assert heading.group(1) == "Add a <code>thing</code> parameter"
        assert title.group(1) == "Add a thing parameter"
        assert "(metadata)" not in page.split("</header>")[0]


def _split_review_change() -> tuple[dict[str, Any], dict[str, Any]]:
    """Two source stops, a list heading, and a list question from real-shaped inputs."""
    head = "b" * 40
    base = "a" * 40
    m: dict[str, Any] = {
        "pr": "org/repo#31",
        "title": "Split source review",
        "author": "alice",
        "base_sha": base,
        "head_sha": head,
        "files": [
            {
                "path": "src/loader.py",
                "kind": "code",
                "added": 2,
                "removed": 0,
                "hunks": [
                    {
                        "old_start": 8,
                        "new_start": 8,
                        "lines": [
                            {"op": " ", "old": 9, "new": 9, "text": "def keep():"},
                            {"op": "+", "new": 10, "text": "def load_rows(path: str) -> int:"},
                            {"op": "+", "new": 11, "text": "    return len(path.splitlines())"},
                        ],
                    }
                ],
            },
            {
                "path": "src/validator.py",
                "kind": "code",
                "added": 2,
                "removed": 0,
                "hunks": [
                    {
                        "old_start": 23,
                        "new_start": 23,
                        "lines": [
                            {"op": "+", "new": 24, "text": "def validate_rows(rows: int) -> bool:"},
                            {"op": "+", "new": 25, "text": "    return rows > 0"},
                        ],
                    }
                ],
            },
        ],
    }
    board: dict[str, Any] = {
        "scenes": [
            {"type": "title", "say": ["A small change lands."], "cues": []},
            {
                "type": "groups",
                "start": 0.0,
                "end": 4.0,
                "fade": [3.5, 4.0],
                "say": ["Load rows, then validate them."],
                "sentences": [{"t": 0.0, "end": 3.5, "show": "Load rows, then validate them."}],
                "review_question": "Does loading split rows before validation preserve the count?",
                "groups": [
                    {
                        "id": "g1",
                        "col": 0,
                        "title": "Loader",
                        "items": [{"id": "a1", "text": "load_rows", "line": "src/loader.py:10"}],
                    }
                ],
                "cues": [{"at": [0, 0.0], "do": "show", "ids": ["g1"], "step": 0.3}],
                "cite": [{"line": "src/loader.py:10", "match": "load_rows"}],
            },
            {
                "type": "groups",
                "start": 4.0,
                "end": 8.0,
                "fade": [7.5, 8.0],
                "say": ["Validate the loaded rows."],
                "sentences": [{"t": 0.0, "end": 7.5, "show": "Validate the loaded rows."}],
                "review_question": "Does validation reject an empty row count?",
                "groups": [
                    {
                        "id": "g2",
                        "col": 0,
                        "title": "Validator",
                        "items": [
                            {"id": "a2", "text": "validate_rows", "line": "src/validator.py:24"}
                        ],
                    }
                ],
                "cues": [{"at": [0, 0.0], "do": "show", "ids": ["g2"], "step": 0.3}],
                "cite": [{"line": "src/validator.py:24", "match": "validate_rows"}],
            },
            {
                "type": "list",
                "start": 8.0,
                "end": 12.0,
                "fade": [11.5, 12.0],
                "heading": "What the new tests pin",
                "review_question": "Do the tests cover both zero and non-zero rows?",
                "items": [
                    {
                        "id": "t1",
                        "text": "validate_rows(0)",
                        "tone": "proof",
                        "cite": "src/validator.py:24",
                        "url": f"https://github.com/org/repo/blob/{head}/src/validator.py#L24",
                    }
                ],
                "say": ["Tests pin both paths."],
                "cues": [{"at": [0, 0.0], "do": "items", "step": 0.2}],
            },
        ]
    }
    return m, board


def test_split_source_review_shows_real_questions_diff_and_selection(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.page import render_page

    m, board = _split_review_change()
    render_page(board, m, tmp_path, 12.0, has_video=False)

    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto((tmp_path / "page.html").as_uri())
        page.wait_for_selector("#priorities .pg-question")
        # The split review is above the walkthrough, though DOM order keeps #stage first.
        review_box = page.locator("#priorities").bounding_box()
        stage_box = page.locator("#stage").bounding_box()
        assert review_box is not None and stage_box is not None
        assert review_box["y"] < stage_box["y"]
        assert page.locator("#priorities article").count() == 2
        assert (
            page.locator(".pg-question")
            .inner_text()
            .find("Does loading split rows before validation preserve the count?")
            >= 0
        )
        assert page.locator("#pg-diff-path").inner_text().endswith("src/loader.py")
        assert page.locator("#pg-diff-range").inner_text() == "L9–L11"
        diff = page.locator("#pg-diff-body .pg-diff-panel:not([hidden])")
        assert diff.locator("table.hk .hk-add").count() == 2
        assert diff.locator("table.hk .hk-add .hk-t span[class^='t-']").count() >= 1
        first_url = page.locator("#pg-diff-gh").get_attribute("href") or ""
        assert first_url == (f"https://github.com/org/repo/blob/{m['head_sha']}/src/loader.py#L10")
        assert page.locator("#pg-diff-receipt").get_attribute("href") == first_url

        second = page.locator("#priorities article").nth(1)
        second.locator(".pg-inspect").click()
        assert (
            "Does validation reject an empty row count?"
            in page.locator(".pg-question").inner_text()
        )
        assert page.locator("#pg-diff-path").inner_text().endswith("src/validator.py")
        assert page.locator("#pg-diff-body .pg-diff-panel:not([hidden]) .hk-add").count() == 2
        assert page.locator("#pg-diff-gh").get_attribute("href") == (
            f"https://github.com/org/repo/blob/{m['head_sha']}/src/validator.py#L24"
        )
        assert second.get_attribute("aria-current") == "true"
        assert page.locator("#priorities details.pr-code").count() == 2
        browser.close()


def test_list_heading_and_question_render_in_stage_and_review_notes(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.page import render_page

    m, board = _split_review_change()
    page_html = render_page(board, m, tmp_path, 12.0, has_video=False)

    # Documented list.heading and review_question are in the page even before the engine
    # learns to render heading: the page shows scene notes and the custom stage fix.
    assert "What the new tests pin" in page_html
    assert "Do the tests cover both zero and non-zero rows?" in page_html

    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto((tmp_path / "page.html").as_uri())
        page.locator("#strip button").last.click()
        page.wait_for_selector("#scale .list")
        text = page.locator("#scale .list").inner_text()
        assert "What the new tests pin" in text
        assert "undefined" not in text.lower()
        assert text.count("What the new tests pin") == 1
        assert (
            "Do the tests cover both zero and non-zero rows?"
            in page.locator(".pg-scene-notes").inner_text()
        )
        browser.close()


def test_reading_path_uses_progressive_disclosure_without_inner_scroll(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.page import render_page
    from xplico.explainer.units import units

    m = json.loads((ROOT / "tests/data/explainer/maps/pr4.json").read_text())
    all_units = units(m)
    board = {
        "scenes": [],
        "reading": [{"units": [u["id"]], "say": f"Explains {u['name']}."} for u in all_units],
    }
    render_page(board, m, tmp_path, 0.0, has_video=False)

    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto((tmp_path / "page.html").as_uri())
        page.wait_for_selector("#reading")
        assert page.locator("#reading .rd-name").count() == len(all_units)
        assert page.locator("#reading .rd-p").count() == len(all_units)
        names = page.locator("#reading .rd-name")
        visible_before = sum(names.nth(i).is_visible() for i in range(names.count()))
        assert 0 < visible_before < len(all_units), visible_before
        more = page.locator("#reading details.rd-more").first
        assert more.count() == 1
        summary = more.locator(":scope > summary").inner_text()
        assert "more" in summary and "entries" in summary
        overflow = page.locator("#reading").evaluate(
            """e => ({overflow: getComputedStyle(e).overflowY,
                      scroll: e.scrollHeight, client: e.clientHeight})"""
        )
        assert overflow["overflow"] not in ("auto", "scroll")
        assert overflow["scroll"] <= overflow["client"] + 2
        more.locator(":scope > summary").click()
        assert more.get_attribute("open") is not None
        visible_after = sum(names.nth(i).is_visible() for i in range(names.count()))
        assert visible_after > visible_before
        browser.close()


def test_split_review_reflows_at_desktop_and_mobile_without_overflow(tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    from xplico.explainer.page import render_page

    m, board = _split_review_change()
    render_page(board, m, tmp_path, 12.0, has_video=False)

    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        for width, height in ((1440, 900), (390, 844)):
            page = browser.new_page(viewport={"width": width, "height": height})
            page.goto((tmp_path / "page.html").as_uri())
            page.wait_for_selector("#priorities .pg-split")
            report = page.evaluate(
                """() => {
                  const root = document.querySelector('#priorities');
                  const left = root.querySelector('.pg-pane-left').getBoundingClientRect();
                  const right = root.querySelector('.pg-pane-right').getBoundingClientRect();
                  const diff = root.querySelector('.pg-diff-head').getBoundingClientRect();
                  const gh = root.querySelector('#pg-diff-gh').getBoundingClientRect();
                  return {vw: document.documentElement.clientWidth,
                    docW: document.documentElement.scrollWidth,
                    rootW: root.scrollWidth, rootCW: root.clientWidth,
                    left: [left.x, left.y, left.width, left.height],
                    right: [right.x, right.y, right.width, right.height],
                    diffW: diff.width, ghRight: gh.right};
                }"""
            )
            assert report["docW"] <= report["vw"]
            assert report["rootW"] <= report["rootCW"] + 1
            assert report["ghRight"] <= report["vw"]
            if width >= 1440:
                assert report["right"][0] >= report["left"][0] + report["left"][2] - 1
            else:
                assert report["right"][1] >= report["left"][1] + report["left"][3] - 1
            page.close()
        browser.close()


def test_panel_close_button_does_not_wrap_on_mobile() -> None:
    from xplico.explainer.page import ASSETS

    css = (ASSETS / "page.css").read_text()
    assert "white-space: nowrap" in css
    assert "flex-shrink: 0" in css
    head_lines = [ln for ln in css.splitlines() if ".pg-panel-head" in ln or "#panel-close" in ln]
    joined = "\n".join(head_lines)
    assert "white-space: nowrap" in joined
    assert "flex-shrink: 0" in joined
