"""Cross-PR artifact style verifier: missing prints, undefined headings, collisions, fonts, overflow."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "check_artifact_style.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_artifact_style", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _png_1x1() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00\x00"))
        + chunk(b"IEND", b"")
    )


def _inputs(*, arrow: bool, list_heading: bool) -> tuple[dict[str, Any], dict[str, Any]]:
    path = "src/oracle.py"
    lines = ["if status == 404:", '    return "not_found"', "    return undefined"]
    captured: dict[str, Any] = {
        "pr": "o/r#7",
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
                            {"op": "+", "new": i + 1, "old": None, "text": text}
                            for i, text in enumerate(lines)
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
    cite = [
        {"line": f"{path}:1", "match": "404"},
        {"line": f"{path}:2", "match": "not_found"},
        {"line": f"{path}:3", "match": "undefined"},
    ]
    scenes: list[dict[str, Any]] = [
        {
            "type": "title",
            "kicker": "o/r #7",
            "title": "Handle a missing reference",
            "meta": "ann · +3 −0",
            "say": ["A small change lands."],
            "cues": [],
        }
    ]
    if list_heading:
        scenes.append(
            {
                "type": "list",
                "heading": "Checks for the change",
                "tone": "good",
                "mark": "✓",
                "items": [
                    {"id": "one", "text": "404", "tone": "proof", "cite": f"{path}:1"},
                    {"id": "two", "text": "not_found", "tone": "good", "cite": f"{path}:2"},
                ],
                "say": ["Tests cover both results."],
                "cues": [{"at": [0, 0.1], "do": "items", "step": 0.3}],
            }
        )
    else:
        groups = [
            {
                "id": "g0",
                "col": 0,
                "title": "Left group",
                "sub": "Alpha bravo charlie delta echo",
                "items": [{"id": "host", "text": "404"}],
            },
            {
                "id": "g1",
                "col": 1,
                "title": "Middle group",
                "sub": "Foxtrot golf hotel india juliet",
                "items": [{"id": "isolate", "text": "not_found"}],
            },
            {
                "id": "g2",
                "col": 2,
                "title": "Right group",
                "sub": "Kilo lima mike november oscar",
                "items": [{"id": "restore", "text": "undefined"}],
            },
        ]
        cues: list[dict[str, Any]] = []
        if arrow:
            cues = [
                {
                    "at": [0, 0.35],
                    "do": "arrow",
                    "from": "g0",
                    "to": "g1",
                    "label": "First link",
                    "tone": "change",
                },
                {
                    "at": [0, 0.65],
                    "do": "arrow",
                    "from": "g1",
                    "to": "g2",
                    "label": "Second long path",
                    "tone": "proof",
                },
            ]
        scenes.append(
            {
                "type": "groups",
                "groups": groups,
                "cite": cite,
                "say": ["A missing code now returns a named result."],
                "cues": cues,
            }
        )
    return captured, {"scenes": scenes}


def _write_render(
    root: Path,
    *,
    slug: str = "clean-pr",
    arrow: bool = False,
    list_heading: bool = False,
) -> Path:
    from xplico.explainer import render as explainer_render
    from xplico.explainer.check import verify_board
    from xplico.explainer.page import render_page
    from xplico.explainer.voice import NoneBackend

    captured, board = _inputs(arrow=arrow, list_heading=list_heading)
    facts = verify_board(board, captured)
    out = root / slug / "owner-repo-7-222222222222"
    out.mkdir(parents=True)
    explainer_render.render(
        board,
        captured,
        facts,
        out,
        NoneBackend(),
        None,
        keys_only=True,
        look_name="stripe-editorial",
    )
    render_page(
        board,
        captured,
        out,
        float(board["scenes"][-1]["end"]),
        has_video=False,
        look_name="stripe-editorial",
    )
    (out / "run.json").write_text(
        json.dumps(
            {
                "pr": captured["pr"],
                "check_passed": True,
                "infographic": {"status": "passed", "verdict": "pass"},
            }
        ),
        encoding="utf-8",
    )
    (out / "infographic.png").write_bytes(_png_1x1())
    (out / "review.json").write_text(json.dumps({"status": "pending"}), encoding="utf-8")
    return out


def _run_cli(*args: str, as_json: bool = False) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, str(SCRIPT)]
    if as_json:
        command.append("--json")
    command.extend(args)
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        env=dict(os.environ),
    )


def _report(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    assert result.returncode in (0, 1), result.stderr
    return cast(dict[str, Any], json.loads(result.stdout))


def _findings(result: subprocess.CompletedProcess[str]) -> list[dict[str, Any]]:
    report = _report(result)
    assert len(report["renders"]) == 1, report
    return cast(list[dict[str, Any]], report["renders"][0]["findings"])


def test_no_render_directories_exits_nonzero(tmp_path: Path) -> None:
    result = _run_cli(str(tmp_path), as_json=True)
    report = _report(result)
    assert result.returncode == 1
    assert report["status"] == "FAIL"
    assert report["renders"] == []
    assert "no render directories" in result.stdout


def test_truncated_png_and_invalid_utf8_artifacts_are_reported(tmp_path: Path) -> None:
    module = _load_script()
    render = tmp_path / "render"
    render.mkdir()
    (render / "run.json").write_bytes(b"\xff\xfe")
    (render / "review.json").write_bytes(b"\xff\xfe")
    png = _png_1x1()
    (render / "infographic.png").write_bytes(png[:-12])

    findings = module.check_artifacts(render)
    messages = [(item.category, item.message) for item in findings]
    assert any(
        category == "artifacts" and "not a readable PNG" in message
        for category, message in messages
    ), messages
    assert (
        sum(category == "artifacts" and "cannot read" in message for category, message in messages)
        == 2
    ), messages

    (render / "run.json").write_text("{}", encoding="utf-8")
    (render / "review.json").write_text("{}", encoding="utf-8")
    (render / "infographic.png").write_bytes(png)
    assert module.check_artifacts(render) == []


def test_published_artifacts_are_not_masked_by_candidates(tmp_path: Path) -> None:
    module = _load_script()
    render = tmp_path / "render"
    (render / "infographic").mkdir(parents=True)
    (render / "infographic" / "local.png").write_bytes(_png_1x1())
    (render / "infographic" / "candidate-01.png").write_bytes(_png_1x1())
    (render / "review-request.json").write_text("{}", encoding="utf-8")
    (render / "run.json").write_text(json.dumps({"pr": "o/r#7"}), encoding="utf-8")

    missing = module.check_artifacts(render)
    by_category = [(item.category, item.message) for item in missing]
    assert any(
        category == "artifacts" and "infographic.png" in message and "candidate" in message
        for category, message in by_category
    ), by_category
    assert any(
        category == "artifacts" and "review.json" in message and "review-request.json" in message
        for category, message in by_category
    ), by_category

    (render / "infographic.png").write_bytes(_png_1x1())
    (render / "review.json").write_text(json.dumps({"status": "pending"}), encoding="utf-8")
    assert module.check_artifacts(render) == []


@pytest.mark.parametrize("rooted", [True, False])
def test_clean_render_passes_and_ignores_code_token_undefined(tmp_path: Path, rooted: bool) -> None:
    pytest.importorskip("playwright.sync_api")
    renders = tmp_path / "renders"
    render = _write_render(renders, slug="clean-pr")
    result = _run_cli(str(renders if rooted else render), as_json=True)
    report = _report(result)
    assert result.returncode == 0, report
    assert report["status"] == "PASS"
    entry = report["renders"][0]
    assert entry["pr"] == "o/r#7"
    assert entry["findings"] == []


def test_undefined_list_heading_names_pr_and_scene(tmp_path: Path) -> None:
    pytest.importorskip("playwright.sync_api")
    renders = tmp_path / "renders"
    render = _write_render(renders, slug="svelte-19013", list_heading=True)
    page = render / "page.html"
    html = page.read_text(encoding="utf-8")
    needle = '"heading": "Checks for the change"'
    assert needle in html
    page.write_text(html.replace(needle, '"heading": "undefined"'), encoding="utf-8")

    result = _run_cli(str(renders))
    assert result.returncode == 1
    assert "FAIL svelte-19013 (o/r#7)" in result.stdout
    assert "[undefined] scene 2 (list):" in result.stdout
    assert 'literal "undefined"' in result.stdout
    assert "visible heading" in result.stdout
    assert "1 failed" in result.stdout


def test_settled_arrow_label_collision_fails_scene(tmp_path: Path) -> None:
    pytest.importorskip("playwright.sync_api")
    render = _write_render(tmp_path / "renders", slug="groups-collision", arrow=True)
    page = render / "page.html"
    html = page.read_text(encoding="utf-8")
    assert "</head>" in html
    page.write_text(
        html.replace(
            "</head>",
            "<style>#scale .galabel{left:600px !important;top:423px !important;"
            "width:900px !important;transform:none !important}</style></head>",
            1,
        ),
        encoding="utf-8",
    )
    result = _run_cli(str(render), as_json=True)
    report = _report(result)
    assert result.returncode == 1
    findings = _findings(result)
    collisions = [item for item in findings if item["category"] == "collision"]
    assert collisions, findings
    assert all(item["scene"] == "scene 2 (groups)" for item in collisions), collisions
    text = "\n".join(str(item["message"]) for item in collisions)
    assert "Second long path" in text and "Foxtrot golf hotel india juliet" in text, text
    assert "Second long path" in text and "Kilo lima mike november oscar" in text, text
    assert report["renders"][0]["status"] == "FAIL"


def test_font_fallback_when_bundled_face_is_missing(tmp_path: Path) -> None:
    pytest.importorskip("playwright.sync_api")
    renders = tmp_path / "renders"
    render = _write_render(renders, slug="font-fallback")
    page = render / "page.html"
    html = page.read_text(encoding="utf-8")
    mutated, count = re.subn(
        r"@font-face\s*\{[^}]*\"Plus Jakarta Sans\"[^}]*\}",
        "",
        html,
        count=1,
        flags=re.DOTALL,
    )
    assert count == 1
    page.write_text(mutated, encoding="utf-8")

    result = _run_cli(str(renders), as_json=True)
    findings = _findings(result)
    assert result.returncode == 1
    fonts = [item for item in findings if item["category"] == "font"]
    assert fonts, findings
    text = "\n".join(str(item["message"]) for item in fonts)
    assert "desktop" in text and "mobile" in text, text
    assert "Plus Jakarta Sans" in text and "fallback" in text, text


def test_horizontal_overflow_reported_for_desktop_and_mobile(tmp_path: Path) -> None:
    pytest.importorskip("playwright.sync_api")
    renders = tmp_path / "renders"
    render = _write_render(renders, slug="overflow-pr")
    page = render / "page.html"
    html = page.read_text(encoding="utf-8")
    probe = "<div style='width:2200px;height:8px'>wide probe</div>"
    assert "</body>" in html
    page.write_text(html.replace("</body>", probe + "</body>", 1), encoding="utf-8")

    result = _run_cli(str(renders), as_json=True)
    findings = _findings(result)
    assert result.returncode == 1
    overflows = [item for item in findings if item["category"] == "overflow"]
    assert len(overflows) == 2, findings
    text = "\n".join(str(item["message"]) for item in overflows)
    assert "desktop" in text and "mobile" in text, text
    assert "horizontally" in text, text
