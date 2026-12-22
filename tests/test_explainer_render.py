"""Render failure modes: missing tools say what to install, heads get own folders."""

from __future__ import annotations

import asyncio
import base64
import builtins
import contextlib
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import types
from collections.abc import Iterator
from importlib.resources import files
from pathlib import Path
from typing import Any

import pytest

from xplico.explainer import doctor, render, voice
from xplico.explainer.check import find_phrase, spoken
from xplico.explainer.themes import DEFAULT_LOOK, look
from xplico.explainer.timing import at as cue_at
from xplico.explainer.timing import estimate, predict
from xplico.explainer.voice import KokoroBackend, NoneBackend, available, estimate_seconds, select
from xplico.model import PrRef
from xplico.pipeline import explain_slug
from xplico.tones import key_script

DATA = Path(__file__).resolve().parent / "data" / "explainer"


def test_voice_prediction_counts_measured_sentences_and_pauses() -> None:
    scene: dict[str, Any] = {"say": ["Read.", "Write."], "hold": 0.4}
    board = {"scenes": [scene], "duration": 99.0}
    voice = KokoroBackend()
    assert predict(board, voice) == estimate(board)
    silent = predict(board, NoneBackend())
    scene["sentences"] = [{"dur": 3.2}, {"dur": 4.7}]
    assert predict(board, voice) == pytest.approx(0.45 + 3.2 + 0.3 + 4.7 + 0.9 + 0.4)
    assert predict(board, NoneBackend()) == silent


def test_diff_notes_stay_clear_of_code_during_row_reveal(tmp_path: Path) -> None:
    playwright = pytest.importorskip("playwright.sync_api")
    assets = files("xplico.explainer") / "assets"
    with playwright.sync_playwright() as driver, driver.chromium.launch(headless=True) as browser:
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.set_content('<div id="root"></div>' + key_script())
        page.add_style_tag(content=(assets / "engine.css").read_text())
        page.add_script_tag(content=(assets / "engine.js").read_text())
        page.evaluate("""() => {
            const row = (ref, num, op, text) => ({
                ref, num, op, tokens: [{text}], motion: {reveal: [1, 2], enter: [0, 0.1]},
            });
            const note = text => ({do: 'note', line: 'here', t: 0.5, text});
            window.seek = xplicoMount(document.getElementById('root'), {
                header: 'Diff notes', duration: 6, scenes: [{
                    type: 'diff', file: 'notes.py', start: 0, end: 6, fade: [5, 1],
                    sentences: [], layout: {font: 28, row_height: 44, top: 100},
                    rows: [row('here', 1, '+', 'x'.repeat(55)), row('next', 2, ' ', 'next()')],
                    cues: [note('Inline note'), note('Moved note ' + 'm'.repeat(38))],
                }],
            }, 0);
        }""")
        page.evaluate("seek(1.8)")
        page.screenshot(path=str(tmp_path / "notes-revealing.png"))
        inline = page.get_by_text("Inline note", exact=True)
        moved = page.locator(".dnote[data-moved]")
        row, next_row = (page.locator(".drow").nth(i) for i in range(2))
        assert inline.count() == moved.count() == 1
        assert float(moved.evaluate("el => el.style.opacity")) == 0

        page.evaluate("seek(3.1)")
        page.screenshot(path=str(tmp_path / "notes-revealed.png"))
        assert float(moved.evaluate("el => el.style.opacity")) == 1
        inline_box, row_box = inline.bounding_box(), row.bounding_box()
        moved_box, next_box = moved.bounding_box(), next_row.bounding_box()
        assert inline_box and row_box and moved_box and next_box
        assert inline_box["y"] + inline_box["height"] / 2 == pytest.approx(row_box["y"] + 22)
        assert row_box["y"] + 44 <= moved_box["y"]
        assert moved_box["y"] + moved_box["height"] <= next_box["y"]


def test_none_needs_no_kokoro(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "kokoro", None)

    assert not available("kokoro")

    backend = select("none")

    assert backend.name == "none"
    assert backend.synth("hello world", Path("/nonexistent/x.wav")) == pytest.approx(
        estimate_seconds("hello world")
    )


def test_default_voice_skips_missing_kokoro(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "kokoro", None)

    assert select("auto").name in ("say", "none")


def test_kokoro_availability_checks_the_model_without_importing_packages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    found: list[str] = []
    imported: list[str] = []

    def find_spec(name: str, path: object = None, target: object = None) -> object:
        found.append(name)
        return object() if name != "en_core_web_sm" else None

    def record_import(name: str, *args: object, **kwargs: object) -> Any:
        imported.append(name)
        raise AssertionError(f"availability imported {name}")

    monkeypatch.setattr(importlib.util, "find_spec", find_spec)
    monkeypatch.setattr(builtins, "__import__", record_import)

    assert not available("kokoro")
    assert found == ["kokoro", "en_core_web_sm"]
    assert not {"kokoro", "en_core_web_sm"} & set(imported)


def test_auto_selects_installed_kokoro_without_importing_packages(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object())

    def reject_import(name: str, *args: object, **kwargs: object) -> Any:
        raise AssertionError(f"selection imported {name}")

    monkeypatch.setattr(builtins, "__import__", reject_import)

    assert select("auto").name == "kokoro"
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("fail_first", [False, True])
def test_kokoro_pipeline_is_built_once(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fail_first: bool
) -> None:
    constructed: list[KokoroBackend] = []
    calls: list[tuple[str, str]] = []

    class Audio:
        def numpy(self) -> list[float]:
            return [0.25]

    class Result:
        audio = Audio()

    class Pipeline:
        def __init__(self, *, lang_code: str, repo_id: str) -> None:
            assert (lang_code, repo_id) == ("a", "hexgrad/Kokoro-82M")
            constructed.append(backend)
            if fail_first and len(constructed) == 1:
                raise RuntimeError("model initialization failed")

        def __call__(self, text: str, *, voice: str) -> list[Result]:
            calls.append((text, voice))
            return [Result()]

    kokoro = types.ModuleType("kokoro")
    monkeypatch.setattr(kokoro, "KPipeline", Pipeline, raising=False)
    numpy = types.ModuleType("numpy")
    monkeypatch.setattr(numpy, "concatenate", lambda values: values, raising=False)
    monkeypatch.setitem(sys.modules, "kokoro", kokoro)
    monkeypatch.setitem(sys.modules, "numpy", numpy)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(voice, "probe_seconds", lambda path: 0.5)

    backend = KokoroBackend()
    if fail_first:
        with pytest.raises(RuntimeError, match="model initialization failed"):
            backend.synth("retry", tmp_path / "retry.wav")
    assert backend.synth("first", tmp_path / "one.wav") == 0.5
    assert backend.synth("second", tmp_path / "two.wav") == 0.5

    assert len(constructed) == (2 if fail_first else 1)
    assert calls == [("first", "af_heart"), ("second", "af_heart")]


def _write_kokoro_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, cached: bool) -> None:
    home = tmp_path / "hf"
    snapshot = home / "hub" / "models--hexgrad--Kokoro-82M" / "snapshots" / "abc"
    (snapshot / "voices").mkdir(parents=True)
    for name in ("config.json", "kokoro-v1_0.pth", "voices/af_heart.pt"):
        if cached or name != "voices/af_heart.pt":
            (snapshot / name).write_bytes(b"x")
    for key in (
        "HF_HUB_CACHE",
        "HUGGINGFACE_HUB_CACHE",
        "HF_HUB_OFFLINE",
        "TRANSFORMERS_OFFLINE",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("HF_HOME", str(home))


@pytest.mark.parametrize(
    ("cached", "override"),
    [
        (True, None),
        (False, None),
        (True, ("HF_HUB_OFFLINE", "0")),
        (True, ("HF_HUB_OFFLINE", "1")),
        (True, ("TRANSFORMERS_OFFLINE", "0")),
        (True, ("TRANSFORMERS_OFFLINE", "1")),
    ],
)
def test_kokoro_offline_cache_covers_construction_and_voice_iteration(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    cached: bool,
    override: tuple[str, str] | None,
) -> None:
    _write_kokoro_cache(monkeypatch, tmp_path, cached=cached)
    if override is not None:
        monkeypatch.setenv(*override)
    constants = types.SimpleNamespace(HF_HUB_OFFLINE=False)
    monkeypatch.setitem(sys.modules, "huggingface_hub.constants", constants)
    observed: list[tuple[str, str | None, bool]] = []
    offline = cached and override is None
    inside_env = (
        "1"
        if offline
        else (override[1] if override is not None and override[0] == "HF_HUB_OFFLINE" else None)
    )

    class Audio:
        def numpy(self) -> list[float]:
            return [0.25]

    class Result:
        audio = Audio()

    class Pipeline:
        def __init__(self, *, lang_code: str, repo_id: str) -> None:
            assert (lang_code, repo_id) == ("a", "hexgrad/Kokoro-82M")
            observed.append(("init", os.environ.get("HF_HUB_OFFLINE"), constants.HF_HUB_OFFLINE))

        def __call__(self, text: str, *, voice: str) -> Iterator[Result]:
            observed.append(("iter", os.environ.get("HF_HUB_OFFLINE"), constants.HF_HUB_OFFLINE))
            yield Result()

    kokoro = types.ModuleType("kokoro")
    monkeypatch.setattr(kokoro, "KPipeline", Pipeline, raising=False)
    monkeypatch.setitem(sys.modules, "kokoro", kokoro)
    monkeypatch.setattr(voice, "probe_seconds", lambda path: 0.5)

    assert KokoroBackend().synth("hello", tmp_path / "one.wav") == 0.5
    assert observed == [("init", inside_env, offline), ("iter", inside_env, offline)]
    assert constants.HF_HUB_OFFLINE is False
    assert os.environ.get("HF_HUB_OFFLINE") == (
        override[1] if override is not None and override[0] == "HF_HUB_OFFLINE" else None
    )
    assert os.environ.get("TRANSFORMERS_OFFLINE") == (
        override[1] if override is not None and override[0] == "TRANSFORMERS_OFFLINE" else None
    )


@pytest.mark.parametrize("stage", ["construct", "iterate"])
def test_kokoro_offline_cache_restores_env_and_constants_on_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stage: str
) -> None:
    _write_kokoro_cache(monkeypatch, tmp_path, cached=True)
    constants = types.SimpleNamespace(HF_HUB_OFFLINE=False)
    monkeypatch.setitem(sys.modules, "huggingface_hub.constants", constants)
    observed: list[tuple[str, str | None, bool]] = []

    class Audio:
        def numpy(self) -> list[float]:
            return [0.25]

    class Result:
        audio = Audio()

    class Pipeline:
        def __init__(self, *, lang_code: str, repo_id: str) -> None:
            assert (lang_code, repo_id) == ("a", "hexgrad/Kokoro-82M")
            observed.append(("init", os.environ.get("HF_HUB_OFFLINE"), constants.HF_HUB_OFFLINE))
            if stage == "construct":
                raise RuntimeError("model initialization failed")

        def __call__(self, text: str, *, voice: str) -> Iterator[Result]:
            observed.append(("iter", os.environ.get("HF_HUB_OFFLINE"), constants.HF_HUB_OFFLINE))
            if text:
                raise RuntimeError("voice load failed")
            yield Result()

    kokoro = types.ModuleType("kokoro")
    monkeypatch.setattr(kokoro, "KPipeline", Pipeline, raising=False)
    monkeypatch.setitem(sys.modules, "kokoro", kokoro)
    monkeypatch.setattr(voice, "probe_seconds", lambda path: 0.5)

    with pytest.raises(RuntimeError, match=r"(model initialization|voice load) failed"):
        KokoroBackend().synth("hello", tmp_path / "failed.wav")

    expected = [("init", "1", True)]
    if stage == "iterate":
        expected.append(("iter", "1", True))
    assert observed == expected
    assert os.environ.get("HF_HUB_OFFLINE") is None
    assert os.environ.get("TRANSFORMERS_OFFLINE") is None
    assert constants.HF_HUB_OFFLINE is False


@pytest.mark.parametrize("fallback", ["say", "none"])
def test_auto_fallback_says_why_and_how_to_install(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], fallback: str
) -> None:
    monkeypatch.setattr(voice, "available", lambda name: name == fallback)

    assert select("auto").name == fallback

    warning = capsys.readouterr().err
    assert f"auto selected {fallback}" in warning
    assert "Kokoro" in warning
    assert "uv sync --extra video --extra voice --group voice-model" in warning
    assert "uv pip install --python" in warning
    assert (
        "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/"
        "en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
    ) in warning
    assert "spacy download" not in warning
    assert "download model weights" in warning


def test_explicit_missing_kokoro_explains_model_install(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(voice, "available", lambda name: False)

    with pytest.raises(voice.VoiceError) as error:
        select("kokoro")

    assert "uv sync --extra video --extra voice --group voice-model" in str(error.value)
    assert "uv pip install --python" in str(error.value)
    assert (
        "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/"
        "en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
    ) in str(error.value)
    assert "spacy download" not in str(error.value)
    assert "download model weights" in str(error.value)


def test_missing_ffmpeg_names_the_binary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)

    with pytest.raises(render.RenderError, match="ffmpeg"):
        render.check_tools()

    assert "ffmpeg" in doctor.report()


TOOL_INSTALL = (
    "uv tool install --python 3.12 --with-executables-from playwright "
    '"xplico[video] @ git+https://github.com/komaksym/xplico"'
)


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        ("darwin", "playwright install chromium"),
        ("linux", "playwright install --with-deps chromium"),
    ],
)
def test_missing_playwright_names_the_extra(
    monkeypatch: pytest.MonkeyPatch, platform: str, expected: str
) -> None:
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)

    with pytest.raises(render.RenderError) as error:
        render.check_tools()

    message = str(error.value)
    assert TOOL_INSTALL in message
    assert "uv sync --python 3.12 --extra video" in message
    assert f"`{expected}`" in message
    if platform == "linux":
        assert "playwright install --with-deps chromium" in message
        assert "playwright install chromium" not in message.replace(
            "playwright install --with-deps chromium", ""
        )

    doctor_line = doctor._chromium()
    assert TOOL_INSTALL in doctor_line
    assert expected in doctor_line


def test_heads_get_their_own_folders() -> None:
    ref = PrRef("o", "r", 12)

    assert explain_slug(ref, "a" * 40) != explain_slug(ref, "b" * 40)
    assert explain_slug(ref, "a" * 40).endswith("12-" + "a" * 12)


def test_hostile_text_cannot_break_the_page(tmp_path: Path) -> None:
    pytest.importorskip("playwright.sync_api")
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("ffmpeg/ffprobe not on PATH")

    m = json.loads((DATA / "maps" / "pr12.json").read_text())
    code = next(f for f in m["files"] if f["path"].startswith("src/"))
    line = next(ln for h in code["hunks"] for ln in h["lines"] if ln["op"] == "+" and ln["text"])
    board: dict[str, Any] = {
        "name": "hostile",
        "scenes": [
            {
                "type": "title",
                "kicker": "Open pull request",
                "say": ['A title with a quote " and </script> inside.'],
                "cite": [{"line": f"{code['path']}:{line['new']}", "match": line["text"].strip()}],
            },
            {
                "type": "outro",
                "l1": "First line with </script> in it.",
                "l2": "Second line.",
                "fine": "Small print.",
                "say": ["Closing out."],
                "cues": [
                    {"at": [0, 0.0], "do": "l1"},
                    {"at": [0, 0.5], "do": "l2"},
                    {"at": [0, 0.9], "do": "cmd"},
                ],
            },
        ],
    }
    out = tmp_path / "hostile"
    rendered = render.render_board(
        _write(board, tmp_path), DATA / "maps" / "pr12.json", out, NoneBackend()
    )

    assert rendered.duration > 0
    html = (out / "player.html").read_text()
    assert html.count("</script>") == 3, "only the board, key and engine script tags may close"
    assert "</script>" not in html.replace("</script>", "", 3).replace("<\\/script>", "")


def _write(board: dict[str, Any], tmp_path: Path) -> Path:
    p = tmp_path / "board.json"
    p.write_text(json.dumps(board))

    return p


def test_phrase_cues_keep_narration_order() -> None:
    """Share timing (none) must order cues the way the narration says them."""
    board = json.loads((DATA / "boards" / "mdp17b.json").read_text())
    backend = NoneBackend()
    audio = Path("/nonexistent")
    log: list[dict[str, Any]] = []
    order: list[tuple[int, int]] = []

    for si, s in enumerate(board["scenes"]):
        s["i"] = si
        s["start"], t = 0.0, 0.45
        s["sentences"] = []
        for line, speak in zip(s["say"], spoken(s), strict=True):
            d = estimate_seconds(speak)
            s["sentences"].append({"text": line, "start": t, "dur": d, "on": 0.0, "off": d})
            t += d + 0.3
        s["onsets"] = {}
        for c in s.get("cues", []):
            if isinstance(c.get("at"), str):
                ((k, offset),) = find_phrase(s, c["at"])
                order.append((k, offset))
                c["t"] = cue_at(s, c["at"], audio, log, backend)
        for c in s.get("cues", []):
            if isinstance(c.get("at"), str):
                ((k, offset),) = find_phrase(s, c["at"])
                sent = s["sentences"][k]
                assert sent["start"] <= c["t"] <= sent["start"] + sent["dur"], (s["i"], c["at"])

    assert order, "mdp17b must have phrase cues to compare"


def test_render_board_checks_screens_against_the_given_evidence_dir(tmp_path: Path) -> None:
    board = json.loads((DATA / "boards" / "mdp12.json").read_text())
    board["scenes"].insert(
        1,
        {
            "type": "screens",
            "say": ["One view."],
            "images": [{"path": "evidence/view.png", "label": "A view"}],
            "caption": "One view",
            "source_url": "https://github.com/komaksym/linkedin-mdp/pull/12",
        },
    )
    beside = tmp_path / "map"
    beside.mkdir()
    map_path = beside / "map.json"
    shutil.copy(DATA / "maps" / "pr12.json", map_path)
    (beside / "evidence.json").write_text(json.dumps({"shots": [{"path": "evidence/view.png"}]}))
    prepared = tmp_path / "prepared"
    prepared.mkdir()
    (prepared / "evidence.json").write_text(json.dumps({"shots": [{"path": "evidence/other.png"}]}))

    with pytest.raises(SystemExit, match="'evidence/view.png' is not in evidence.json"):
        render.render_board(
            _write(board, tmp_path),
            map_path,
            tmp_path / "out",
            NoneBackend(),
            evidence_dir=prepared,
        )


def test_render_cache_roundtrip_restores_video_and_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "video.mp4").write_bytes(b"video")
    (out / "keys").mkdir()
    (out / "keys" / "00a.png").write_bytes(b"key")
    entry = tmp_path / "entry"
    render._store_cached(entry, out, ["layout warning"])
    hit = tmp_path / "hit"
    hit.mkdir()
    assert render._restore_cached(entry, hit) == ["layout warning"]
    assert (hit / "video.mp4").read_bytes() == b"video"
    assert (hit / "keys" / "00a.png").read_bytes() == b"key"
    assert render._restore_cached(tmp_path / "absent", hit) is None
    with render._cache_lock(tmp_path / "cache.lock"):
        pass
    with monkeypatch.context() as patch:
        patch.delenv("PYTEST_XDIST_TESTRUNUID", raising=False)
        patch.delenv("PYTEST_XDIST_WORKER", raising=False)
        assert render._render_cache_root() is None
        with render._render_slot():
            pass
    monkeypatch.setenv("PYTEST_XDIST_TESTRUNUID", "unit-cache")
    root = render._render_cache_root()
    assert root is not None and root.is_dir()
    shutil.rmtree(root, ignore_errors=True)


def test_full_video_render_cache_key_hashes_evidence_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    evidence = out / "evidence"
    evidence.mkdir(parents=True)
    shot = evidence / "shot.png"
    shot.write_bytes(b"first")
    narration = out / "narration.wav"
    narration.write_bytes(b"wav")
    cache = tmp_path / "cache"
    cache.mkdir()
    calls: list[bool] = []

    async def fake_record(
        _board: dict[str, Any],
        dest: Path,
        _narration: Path,
        _duration: float,
        _uri: str,
        keys_only: bool,
    ) -> list[str]:
        calls.append(keys_only)
        (dest / "video.mp4").write_bytes(b"video")
        return ["layout warning"]

    monkeypatch.setattr(render, "_render_cache_root", lambda: cache)
    monkeypatch.setattr(render, "_record_async", fake_record)
    board: dict[str, Any] = {"scenes": []}
    theme = look(DEFAULT_LOOK)

    assert render.record(board, out, narration, 1.0, theme) == ["layout warning"]
    assert render.record(board, out, narration, 1.0, theme) == ["layout warning"]
    assert calls == [False]
    shot.write_bytes(b"second")
    assert render.record(board, out, narration, 1.0, theme) == ["layout warning"]
    assert calls == [False, False]


def test_fill_groups_prefers_executable_line_over_comment_and_preserves_explicit_line() -> None:
    # Reproduces webargs#832 R2: a comment citing `missing` appears before `empty_value = missing`.
    m: dict[str, Any] = {
        "pr": "marshmallow-code/webargs#832",
        "author": "sirosen",
        "title": "Use missing as empty value sentinel",
        "base_sha": "1111111111111111111111111111111111111111",
        "head_sha": "2222222222222222222222222222222222222222",
        "brief": {"files": [{"path": "src/webargs/core.py", "added": 3, "removed": 0}]},
        "files": [
            {
                "path": "src/webargs/core.py",
                "hunks": [
                    {
                        "lines": [
                            {
                                "op": "+",
                                "old": None,
                                "new": 10,
                                "text": "    # Note: missing sentinel replaces None for empty values",
                            },
                            {
                                "op": "+",
                                "old": None,
                                "new": 11,
                                "text": "    missing_count = 0",
                            },
                            {
                                "op": "+",
                                "old": None,
                                "new": 12,
                                "text": "    empty_value = missing",
                            },
                            {
                                "op": "+",
                                "old": None,
                                "new": 20,
                                "text": "    return empty_value",
                            },
                        ]
                    }
                ],
            }
        ],
    }
    board: dict[str, Any] = {
        "scenes": [
            {
                "type": "groups",
                "cite": [
                    {"line": "src/webargs/core.py:10", "match": "missing"},
                    {"line": "src/webargs/core.py:11", "match": "missing_count"},
                    {"line": "src/webargs/core.py:12", "match": "empty_value = missing"},
                ],
                "groups": [
                    {
                        "id": "g1",
                        "title": "Sentinel",
                        "items": [
                            {"text": "missing"},
                            {
                                "text": "explicit",
                                "ground": "missing",
                                "line": "src/webargs/core.py:20",
                            },
                        ],
                    }
                ],
            }
        ]
    }
    facts: dict[str, Any] = {"tests_added": 0, "verdicts": []}

    render.fill(board, m, facts)

    items = board["scenes"][0]["groups"][0]["items"]
    assert items[0]["line"] == "src/webargs/core.py:12"
    assert items[1]["line"] == "src/webargs/core.py:20"
    assert "R20" in items[1]["url"]


def _require_posix() -> None:
    if os.name != "posix":
        pytest.skip("POSIX-only fake ffmpeg scripts and process signals")


@contextlib.contextmanager
def _fake_ffmpeg(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, body: str) -> Iterator[Path]:
    _require_posix()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    pidfile = tmp_path / "ffmpeg.pid"
    argsfile = tmp_path / "ffmpeg.args"
    script = bin_dir / "ffmpeg"
    script.write_text(
        f"#!{sys.executable}\n"
        "import os, sys, time\n"
        f"open({str(pidfile)!r}, 'w').write(str(os.getpid()))\n"
        f"open({str(argsfile)!r}, 'w').write(chr(0).join(sys.argv[1:]))\n"
        f"{body}\n"
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    try:
        yield pidfile
    finally:
        if pidfile.exists():
            pid = int(pidfile.read_text())
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, signal.SIGKILL)
            with contextlib.suppress(ChildProcessError, OSError):
                os.waitpid(pid, os.WNOHANG)


def _pid_alive(pidfile: Path) -> bool:
    _require_posix()
    if not pidfile.exists():
        return False
    try:
        os.kill(int(pidfile.read_text()), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _install_fake_playwright(
    monkeypatch: pytest.MonkeyPatch,
    *,
    runs: list[list[int]] | None = None,
    jpg: bytes = b"jpg",
    capture_delay: float = 0.0,
    stuck_capture: bool = False,
    stuck_evaluate: bool = False,
    close_hangs: bool = False,
    launch_error: str | None = None,
) -> dict[str, Any]:
    state: dict[str, Any] = {
        "browsers": 0,
        "browsers_closed": 0,
        "captures": 0,
        "seeks": 0,
        "playwright_exited": 0,
    }
    run_list = runs if runs is not None else [[0, 0]]

    class FakeTimeout(Exception):
        pass

    class FakeCDP:
        async def send(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
            state["captures"] += 1
            if stuck_capture:
                await asyncio.Event().wait()
            if capture_delay:
                await asyncio.sleep(capture_delay)
            return {"data": base64.b64encode(jpg).decode("ascii")}

    class FakeContext:
        async def new_cdp_session(self, page: Any) -> FakeCDP:
            return FakeCDP()

    class FakePage:
        context = FakeContext()

        def on(self, event: str, handler: Any) -> None:
            return None

        async def goto(self, uri: str, **kwargs: Any) -> None:
            return None

        async def wait_for_function(self, expression: str, **kwargs: Any) -> None:
            return None

        async def evaluate(self, script: str, arg: Any = None) -> Any:
            if script == render.STATIC_RUNS_JS:
                total = int(arg[0])
                return {"runs": run_list, "widths": [0] * total}
            if script == render.BAR_GEOMETRY_JS:
                return {"color": "rgb(1, 2, 3)", "y": 0, "h": 6, "w": 8}
            if script == "window.lint || []":
                return []
            if script.startswith("seek("):
                state["seeks"] += 1
                if stuck_evaluate:
                    await asyncio.Event().wait()
                return None
            if "code boxes" in script:
                return []
            return []

        async def screenshot(self, path: str) -> None:
            Path(path).write_bytes(b"png")

    class FakeBrowser:
        async def new_page(self, **kwargs: Any) -> FakePage:
            return FakePage()

        async def close(self) -> None:
            state["browsers_closed"] += 1
            if close_hangs:
                await asyncio.Event().wait()

    class FakeChromium:
        async def launch(self, **kwargs: Any) -> FakeBrowser:
            if launch_error is not None:
                raise RuntimeError(launch_error)
            state["browsers"] += 1
            return FakeBrowser()

    class FakePlaywright:
        chromium = FakeChromium()

        async def __aenter__(self) -> FakePlaywright:
            return self

        async def __aexit__(self, *exc: object) -> None:
            state["playwright_exited"] += 1

    module = types.ModuleType("playwright.async_api")
    module.async_playwright = lambda: FakePlaywright()  # type: ignore[attr-defined]
    module.TimeoutError = FakeTimeout  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "playwright.async_api", module)
    return state


def _record(
    out: Path,
    narration: Path,
    runs: list[list[int]],
    *,
    keys_only: bool = False,
) -> Any:
    duration = (len(runs) - 1) / render.FPS + 1e-6
    return render._record_async(
        {"scenes": []},
        out,
        narration,
        duration,
        Path("/fake/player.html").as_uri(),
        keys_only,
    )


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        ("darwin", "playwright install chromium"),
        ("linux", "playwright install --with-deps chromium"),
    ],
)
def test_chromium_launch_failure_names_platform_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, platform: str, expected: str
) -> None:
    monkeypatch.setattr(sys, "platform", platform)
    _install_fake_playwright(monkeypatch, launch_error="missing system libraries\nmore detail")

    with pytest.raises(render.RenderError) as error:
        asyncio.run(_record(tmp_path, tmp_path / "narration.wav", [[0, 0]]))

    message = str(error.value)
    assert "Chromium cannot launch (missing system libraries)" in message
    assert f"`{expected}`" in message


@pytest.mark.parametrize("stage", ["seek", "capture"])
def test_stuck_capture_is_bounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    monkeypatch.setenv("XPLICO_RENDER_STALL_TIMEOUT", "1.0")
    monkeypatch.setenv("XPLICO_RENDER_WORKERS", "1")
    state = _install_fake_playwright(
        monkeypatch,
        stuck_capture=stage == "capture",
        stuck_evaluate=stage == "seek",
    )
    out = tmp_path / "out"
    out.mkdir()
    with _fake_ffmpeg(monkeypatch, tmp_path, "time.sleep(60)") as pidfile:
        started = time.monotonic()

        async def run() -> Any:
            return await asyncio.wait_for(
                _record(out, tmp_path / "narration.wav", [[0, 0]]), timeout=3.0
            )

        with pytest.raises(render.RenderError, match="(?i)stalled|timed out|inactivity") as exc:
            asyncio.run(run())
        assert time.monotonic() - started < 2.5
        assert "frame" in str(exc.value).lower()
        assert state["browsers_closed"] == 1
        assert state["playwright_exited"] == 1
        assert pidfile.exists()
        assert not _pid_alive(pidfile)


def test_stuck_pipe_does_not_block_event_loop_and_is_reaped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XPLICO_RENDER_STALL_TIMEOUT", "1.0")
    monkeypatch.setenv("XPLICO_RENDER_WORKERS", "1")
    runs = [[i, i] for i in range(100)]
    state = _install_fake_playwright(monkeypatch, runs=runs, jpg=b"x" * 200_000)
    out = tmp_path / "out"
    out.mkdir()
    with _fake_ffmpeg(monkeypatch, tmp_path, "time.sleep(60)") as pidfile:
        ticks = 0
        stop = False

        async def ticker() -> None:
            nonlocal ticks
            while not stop:
                await asyncio.sleep(0.02)
                ticks += 1

        async def run() -> None:
            nonlocal stop
            tick = asyncio.create_task(ticker())
            try:
                await asyncio.wait_for(_record(out, tmp_path / "narration.wav", runs), timeout=3.0)
            finally:
                stop = True
                await tick

        started = time.monotonic()
        with pytest.raises(render.RenderError, match="(?i)ffmpeg|frame|queue|stall|timed out"):
            asyncio.run(run())
        assert time.monotonic() - started < 2.5
        assert ticks >= 2, "event loop must stay responsive while ffmpeg stops reading"
        assert state["browsers_closed"] == 1
        assert pidfile.exists()
        assert not _pid_alive(pidfile)


def test_failed_writer_fails_fast_and_cancels_stuck_capture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XPLICO_RENDER_STALL_TIMEOUT", "5.0")
    monkeypatch.setenv("XPLICO_RENDER_WORKERS", "1")
    runs = [[i, i] for i in range(10)]
    state = _install_fake_playwright(monkeypatch, runs=runs, capture_delay=0.3)
    out = tmp_path / "out"
    out.mkdir()
    with _fake_ffmpeg(monkeypatch, tmp_path, "sys.exit(3)") as pidfile:
        started = time.monotonic()

        async def run() -> Any:
            return await asyncio.wait_for(
                _record(out, tmp_path / "narration.wav", runs), timeout=2.0
            )

        with pytest.raises(render.RenderError, match="(?i)ffmpeg"):
            asyncio.run(run())
        assert time.monotonic() - started < 1.5
        assert state["browsers_closed"] == 1
        assert pidfile.exists()
        assert not _pid_alive(pidfile)


def test_ffmpeg_wait_after_eof_is_bounded_and_reaped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XPLICO_RENDER_STALL_TIMEOUT", "1.0")
    monkeypatch.setenv("XPLICO_RENDER_WORKERS", "1")
    state = _install_fake_playwright(monkeypatch)
    out = tmp_path / "out"
    out.mkdir()
    with _fake_ffmpeg(monkeypatch, tmp_path, "sys.stdin.buffer.read()\ntime.sleep(60)") as pid:
        started = time.monotonic()

        async def run() -> Any:
            return await asyncio.wait_for(
                _record(out, tmp_path / "narration.wav", [[0, 0]]), timeout=3.0
            )

        with pytest.raises(render.RenderError, match="(?i)ffmpeg|stalled|timed out"):
            asyncio.run(run())
        assert time.monotonic() - started < 2.5
        assert state["browsers_closed"] == 1
        assert pid.exists()
        assert not _pid_alive(pid)


def test_stuck_browser_close_is_bounded_after_capture_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XPLICO_RENDER_STALL_TIMEOUT", "1.0")
    monkeypatch.setenv("XPLICO_RENDER_WORKERS", "1")
    state = _install_fake_playwright(monkeypatch, stuck_capture=True, close_hangs=True)
    out = tmp_path / "out"
    out.mkdir()
    with _fake_ffmpeg(monkeypatch, tmp_path, "time.sleep(60)") as pidfile:
        started = time.monotonic()

        async def run() -> Any:
            return await asyncio.wait_for(
                _record(out, tmp_path / "narration.wav", [[0, 0]]), timeout=3.5
            )

        with pytest.raises(render.RenderError, match="(?i)stalled|timed out"):
            asyncio.run(run())
        assert time.monotonic() - started < 2.8
        assert state["browsers_closed"] == 1
        assert pidfile.exists()
        assert not _pid_alive(pidfile)


def test_healthy_long_video_is_not_capped_by_inactivity_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XPLICO_RENDER_STALL_TIMEOUT", "1.0")
    monkeypatch.setenv("XPLICO_RENDER_WORKERS", "1")
    runs = [[i, i] for i in range(24)]
    state = _install_fake_playwright(monkeypatch, runs=runs, capture_delay=0.06)
    out = tmp_path / "out"
    out.mkdir()
    with _fake_ffmpeg(monkeypatch, tmp_path, "sys.stdin.buffer.read()") as pidfile:
        started = time.monotonic()

        async def run() -> Any:
            return await asyncio.wait_for(
                _record(out, tmp_path / "narration.wav", runs), timeout=6.0
            )

        warnings = asyncio.run(run())
        elapsed = time.monotonic() - started
        assert warnings == []
        assert elapsed >= 1.2, f"healthy render finished too fast: {elapsed:.3f}s"
        assert state["browsers_closed"] == 1
        assert pidfile.exists()
        assert not _pid_alive(pidfile)


def test_cache_lock_wait_is_bounded_and_released(tmp_path: Path) -> None:
    fcntl = pytest.importorskip("fcntl")
    path = tmp_path / "cache.lock"
    held = path.open("a")
    fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        started = time.monotonic()
        with (
            pytest.raises(render.RenderError, match="(?i)cache|lock|timed out|busy"),
            render._cache_lock(path, timeout=0.1),
        ):
            pass
        assert time.monotonic() - started < 1.0
    finally:
        fcntl.flock(held, fcntl.LOCK_UN)
        held.close()
    with render._cache_lock(path, timeout=0.5):
        pass


def test_render_slot_wait_is_bounded_and_released(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fcntl = pytest.importorskip("fcntl")
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw-test")
    monkeypatch.setenv("XPLICO_RENDER_SLOTS", "1")
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    held = (tmp_path / "xplico-render-0.lock").open("a")
    fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        started = time.monotonic()
        with (
            pytest.raises(render.RenderError, match="(?i)slot|render|timed out|busy"),
            render._render_slot(timeout=0.1),
        ):
            pass
        assert time.monotonic() - started < 1.0
    finally:
        fcntl.flock(held, fcntl.LOCK_UN)
        held.close()
    with render._render_slot(timeout=0.5):
        pass


def test_stalled_render_releases_cache_and_slot_locks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fcntl = pytest.importorskip("fcntl")
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw-test")
    monkeypatch.setenv("PYTEST_XDIST_TESTRUNUID", "stall-cache-test")
    monkeypatch.setenv("XPLICO_RENDER_SLOTS", "1")
    monkeypatch.setenv("XPLICO_RENDER_STALL_TIMEOUT", "1.0")
    monkeypatch.setenv("XPLICO_RENDER_LOCK_TIMEOUT", "0.5")
    monkeypatch.setenv("XPLICO_RENDER_WORKERS", "1")
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    state = _install_fake_playwright(monkeypatch, stuck_capture=True)
    out = tmp_path / "out"
    out.mkdir()
    narration = tmp_path / "narration.wav"
    narration.write_bytes(b"wav")
    with _fake_ffmpeg(monkeypatch, tmp_path, "time.sleep(60)") as pidfile:
        started = time.monotonic()
        with pytest.raises(render.RenderError, match="(?i)stalled|timed out|inactivity"):
            render.record({"scenes": []}, out, narration, 0.0, look(DEFAULT_LOOK))
        assert time.monotonic() - started < 2.5
        assert state["browsers_closed"] == 1
        assert pidfile.exists()
        assert not _pid_alive(pidfile)
    with render._render_slot(timeout=0.2):
        pass
    cache = render._render_cache_root()
    assert cache is not None
    locks = list(cache.glob("*.lock"))
    assert locks
    for lock in locks:
        with lock.open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(handle, fcntl.LOCK_UN)
    assert not list(cache.glob("*/meta.json"))


def test_stuck_narration_ffmpeg_is_bounded_and_reaped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XPLICO_RENDER_STALL_TIMEOUT", "1.0")
    with _fake_ffmpeg(monkeypatch, tmp_path, "time.sleep(60)") as pidfile:
        started = time.monotonic()
        with pytest.raises(render.RenderError, match="(?i)ffmpeg|stalled|timed out") as exc:
            render.silence(0.0, tmp_path / "narration.wav")
        assert "silence" in str(exc.value)
        assert time.monotonic() - started < 2.5
        assert pidfile.exists()
        assert not _pid_alive(pidfile)
    assert "-nostdin" in (tmp_path / "ffmpeg.args").read_text().split("\0")


def test_mix_narration_delays_clips_and_trims_without_ffmpeg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import wave

    import numpy as np

    monkeypatch.setenv("PATH", "")

    def clip(name: str, samples: list[int]) -> Path:
        path = tmp_path / name
        with wave.open(str(path), "wb") as target:
            target.setnchannels(1)
            target.setsampwidth(2)
            target.setframerate(48000)
            target.writeframes(np.array(samples, dtype="<i2").tobytes())
        return path

    first = clip("first.wav", [100, 200, 300])
    second = clip("second.wav", [30000, 30000, 30000])
    out = tmp_path / "narration.wav"
    render.mix_narration([(0.0, first), (0.001, second)], 0.002, out)
    with wave.open(str(out), "rb") as mixed:
        assert (mixed.getnchannels(), mixed.getsampwidth(), mixed.getframerate()) == (1, 2, 48000)
        samples = np.frombuffer(mixed.readframes(mixed.getnframes()), dtype="<i2")
    assert samples.size == 96
    assert samples[:3].tolist() == [100, 200, 300]
    assert samples[48:51].tolist() == [30000, 30000, 30000]
    assert not samples[3:48].any() and not samples[51:].any()


def test_mix_narration_clamps_overlapping_clips(tmp_path: Path) -> None:
    import wave

    import numpy as np

    source = tmp_path / "loud.wav"
    with wave.open(str(source), "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(48000)
        target.writeframes(np.full(4, 30000, dtype="<i2").tobytes())
    out = tmp_path / "mixed.wav"
    render.mix_narration([(0.0, source), (0.0, source)], 4 / 48000, out)
    with wave.open(str(out), "rb") as mixed:
        samples = np.frombuffer(mixed.readframes(mixed.getnframes()), dtype="<i2")
    assert samples.tolist() == [32767] * 4


def test_healthy_long_audio_is_not_capped_by_stall_floor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XPLICO_RENDER_STALL_TIMEOUT", "0.2")
    with _fake_ffmpeg(monkeypatch, tmp_path, "time.sleep(0.5)") as pidfile:
        render.silence(3600.0, tmp_path / "narration.wav")
        assert pidfile.exists()
        assert not _pid_alive(pidfile)
