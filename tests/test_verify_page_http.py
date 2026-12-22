from __future__ import annotations

import functools
import importlib.util
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts/verify_page.py"
spec = importlib.util.spec_from_file_location("verify_page", SCRIPT)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.mark.parametrize("missing", [0, 1, 10])
def test_system_coverage(missing: int) -> None:
    import hashlib

    paths = [f"{i}.py" for i in range(missing + 1)]
    board = {"scenes": [{"type": "list", "items": [{"cite": "0.py:2"}]}]}
    data = {"pr": "a/b#3", "files": [{"path": p} for p in paths]}
    summary = f"System view: no code lines on screen. Scenes cite 1 of {len(paths)} changed files."
    links = [
        [p, "https://github.com/a/b/pull/3/files#diff-" + hashlib.sha256(p.encode()).hexdigest()]
        for p in paths[1:]
    ]
    tag = "DETAILS" if missing else "P"
    module.check_coverage(board, data, tag, summary, missing, links)
    for wrong in [
        summary.replace("cite 1", "cite 0"),
        summary.replace("changed files", "lines"),
        summary.replace(f"of {len(paths)}", "of 99"),
    ]:
        with pytest.raises(module.Fail):
            module.check_coverage(board, data, tag, wrong, missing, links)
    for bad in [links[1:], [["0.py", "#L1"]], links + links]:
        if bad != links:
            with pytest.raises(module.Fail):
                module.check_coverage(board, data, tag, summary, missing, bad)


def test_line_coverage_stays_strict() -> None:
    board = {"scenes": [{"type": "diff"}]}
    summary = "Not covered: 1 of 2 changed lines"
    module.check_coverage(board, {}, "DETAILS", summary, 8, [])
    for text, count, links in [
        (summary, 9, []),
        (summary, 1, [["a", "#L2"]]),
        ("System view: no code lines on screen. Scenes cite 1 of 2 changed files.", 1, []),
    ]:
        with pytest.raises(module.Fail):
            module.check_coverage(board, {}, "DETAILS", text, count, links)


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


def test_extensionless_file_after_python_file_in_reading_is_not_misattributed() -> None:
    html = (
        "<section id='reading'>"
        "<section class='rd-role' id='reading-tests'>"
        "<article class='rd'><ul class='rd-units'>"
        "<li class='rd-u' data-unit='tests/test_registry_import.py::test_custom'>"
        "<a class='rd-p'>tests/test_registry_import.py:66</a>"
        "<details class='rd-code'><table class='hk'><tbody>"
        + _hk_rows(["assert True", "assert 1 == 1", "assert custom"], highlighted=True)
        + "</tbody></table></details></li>"
        "</ul></article></section>"
        "<section class='rd-role' id='reading-data'>"
        "<article class='rd'><ul class='rd-units'>"
        "<li class='rd-u' data-unit='AUTHORS'>"
        "<a class='rd-name'><code>AUTHORS</code></a> "
        "<a class='rd-p'>AUTHORS:13</a>"
        "<details class='rd-code'><table class='hk'><tbody>"
        + _hk_rows(["    Bruno Soares", "    Claude Paroz", "    Jane Doe"], highlighted=False)
        + "</tbody></table></details></li>"
        "</ul></article></section>"
        "</section>"
    )

    assert module.unhighlighted_code_excerpts(html) == []

    with_unhighlighted_py = html.replace(
        "</section></section>",
        "<article class='rd'><ul class='rd-units'>"
        "<li class='rd-u' data-unit='src/app.py::run'>"
        "<a class='rd-p'>src/app.py:4</a>"
        "<details class='rd-code'><table class='hk'><tbody>"
        + _hk_rows(["x = 1", "y = 2", "return x + y"], highlighted=False)
        + "</tbody></table></details></li>"
        "</ul></article></section></section>",
    )

    failures = module.unhighlighted_code_excerpts(with_unhighlighted_py)

    assert len(failures) == 1
    assert "src/app.py" in failures[0]
    assert "#reading" in failures[0]


def test_verifier_requires_explicit_page(tmp_path: Path) -> None:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--shots", str(tmp_path / "shots")],
        capture_output=True,
        text=True,
    )

    assert done.returncode == 2
    assert "--page" in done.stderr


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
