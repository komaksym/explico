from __future__ import annotations

import functools
import importlib.util
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "verify_page", Path(__file__).parents[1] / "scripts/verify_page.py"
)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_verifier_serves_seekable_audio(tmp_path: Path) -> None:
    clip = bytes(range(256)) * 4
    (tmp_path / "video.mp4").write_bytes(clip)
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(module.Quiet, directory=str(tmp_path))
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}/video.mp4"
    try:
        with urllib.request.urlopen(url) as response:
            assert response.headers["Accept-Ranges"] == "bytes"
            assert response.read() == clip
        for requested, start, end in [
            ("bytes=600-", 600, 1023),
            ("bytes=10-19", 10, 19),
            ("bytes=-20", 1004, 1023),
        ]:
            request = urllib.request.Request(url, headers={"Range": requested})
            with urllib.request.urlopen(request) as response:
                assert response.status == 206
                assert response.headers["Content-Range"] == f"bytes {start}-{end}/1024"
                assert response.read() == clip[start : end + 1]
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(urllib.request.Request(url, headers={"Range": "bytes=2000-"}))
        assert error.value.code == 416
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _hk_rows(lines: list[str], *, highlighted: bool) -> str:
    rows = []
    for line in lines:
        text = f"<span class='t-kw'>{line}</span>" if highlighted else line
        rows.append(f"<tr class='hk-add'><td class='hk-t'>{text}</td></tr>")
    return "".join(rows)


def test_pure_system_view_board_needs_no_code_reveal_scene() -> None:
    """2026-12-12: a small pure System View PR must not need an injected diff scene."""
    assert module.is_pure_system_view([{"type": "title"}, {"type": "groups"}]) is True
    assert module.is_pure_system_view([{"type": "title"}, {"type": "diff"}]) is False
    assert module.is_pure_system_view([{"type": "groups"}, {"type": "list"}]) is False


def test_unhighlighted_priorities_excerpt_fails_naming_file_and_section() -> None:
    html = (
        "<section id='priorities'><p><code>src/app.py:10</code></p>"
        "<table class='hk'><tbody>"
        + _hk_rows(["x = 1", "y = 2", "z = x + y"], highlighted=False)
        + "</tbody></table></section>"
    )

    failures = module.unhighlighted_code_excerpts(html)

    assert len(failures) == 1
    assert "src/app.py" in failures[0]
    assert "#priorities" in failures[0]


def test_highlighted_reading_excerpt_passes() -> None:
    html = (
        "<section id='reading'><a class='rd-p'>src/main.rs:3</a>"
        "<table class='hk'><tbody>"
        + _hk_rows(["fn main() {", "let x = 1;", "}"], highlighted=True)
        + "</tbody></table></section>"
    )

    assert module.unhighlighted_code_excerpts(html) == []


def test_unhighlighted_short_or_noncode_excerpt_passes() -> None:
    short = (
        "<section id='priorities'><p><code>src/app.py:1</code></p>"
        "<table class='hk'><tbody>"
        + _hk_rows(["x = 1", "y = 2"], highlighted=False)
        + "</tbody></table></section>"
    )
    prose = (
        "<section id='reading'><a class='rd-p'>docs/guide.md:1</a>"
        "<table class='hk'><tbody>"
        + _hk_rows(["one", "two", "three"], highlighted=False)
        + "</tbody></table></section>"
    )

    assert module.unhighlighted_code_excerpts(short) == []
    assert module.unhighlighted_code_excerpts(prose) == []


def test_bare_number_controls_need_a_visible_legend() -> None:
    assert (
        module.bare_number_legend_failure(["1", "2"], "Select a number to see its source lines.")
        is None
    )
    failure = module.bare_number_legend_failure(["1", "2"], "")
    assert failure is not None
    assert "bare numbers" in failure
    assert "#stage" in failure
    assert module.bare_number_legend_failure(["Open hunk"], "") is None
