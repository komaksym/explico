"""Render failure modes: missing tools say what to install, heads get own folders."""

from __future__ import annotations

import builtins
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import types
from importlib.resources import files
from pathlib import Path
from typing import Any

import pytest

from explico.explainer import doctor, render, voice
from explico.explainer.check import find_phrase, spoken
from explico.explainer.themes import DEFAULT_LOOK, look
from explico.explainer.timing import at as cue_at
from explico.explainer.timing import estimate, predict
from explico.explainer.voice import KokoroBackend, NoneBackend, available, estimate_seconds, select
from explico.model import PrRef
from explico.pipeline import explain_slug
from explico.tones import key_script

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
    assets = files("explico.explainer") / "assets"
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
            window.seek = explicoMount(document.getElementById('root'), {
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
    monkeypatch.setitem(sys.modules, "soundfile", None)

    assert not available("kokoro")

    backend = select("none")

    assert backend.name == "none"
    assert backend.synth("hello world", Path("/nonexistent/x.wav")) == pytest.approx(
        estimate_seconds("hello world")
    )


def test_default_voice_skips_missing_kokoro(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "kokoro", None)
    monkeypatch.setitem(sys.modules, "soundfile", None)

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
    assert found == ["kokoro", "soundfile", "en_core_web_sm"]
    assert not {"kokoro", "soundfile", "en_core_web_sm"} & set(imported)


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
    soundfile = types.ModuleType("soundfile")
    monkeypatch.setattr(soundfile, "write", lambda *args: None, raising=False)
    monkeypatch.setitem(sys.modules, "kokoro", kokoro)
    monkeypatch.setitem(sys.modules, "numpy", numpy)
    monkeypatch.setitem(sys.modules, "soundfile", soundfile)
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


@pytest.mark.parametrize(("cached", "override"), [(True, None), (False, None), (True, "0")])
def test_kokoro_uses_local_hf_cache_without_hub_revalidation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cached: bool, override: str | None
) -> None:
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
    if override is not None:
        monkeypatch.setenv("HF_HUB_OFFLINE", override)

    class Pipeline:
        def __init__(self, *, lang_code: str, repo_id: str) -> None:
            assert (lang_code, repo_id) == ("a", "hexgrad/Kokoro-82M")

    kokoro = types.ModuleType("kokoro")
    monkeypatch.setattr(kokoro, "KPipeline", Pipeline, raising=False)
    monkeypatch.setitem(sys.modules, "kokoro", kokoro)
    constants = types.SimpleNamespace(HF_HUB_OFFLINE=False)
    monkeypatch.setitem(sys.modules, "huggingface_hub.constants", constants)

    assert isinstance(KokoroBackend()._pipeline(), Pipeline)
    assert constants.HF_HUB_OFFLINE is False
    assert os.environ.get("HF_HUB_OFFLINE") == override


@pytest.mark.parametrize("fallback", ["say", "none"])
def test_auto_fallback_says_why_and_how_to_install(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], fallback: str
) -> None:
    monkeypatch.setattr(voice, "available", lambda name: name == fallback)

    assert select("auto").name == fallback

    warning = capsys.readouterr().err
    assert f"auto selected {fallback}" in warning
    assert "Kokoro" in warning
    assert "uv sync --extra video --extra voice" in warning
    assert "python -m spacy download en_core_web_sm" in warning
    assert "download model weights" in warning


def test_explicit_missing_kokoro_explains_model_install(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(voice, "available", lambda name: False)

    with pytest.raises(voice.VoiceError) as error:
        select("kokoro")

    assert "uv sync --extra video --extra voice" in str(error.value)
    assert "python -m spacy download en_core_web_sm" in str(error.value)
    assert "download model weights" in str(error.value)


def test_missing_ffmpeg_names_the_binary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)

    with pytest.raises(render.RenderError, match="ffmpeg"):
        render.check_tools()

    assert "ffmpeg" in doctor.report()


def test_missing_playwright_names_the_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)

    with pytest.raises(render.RenderError, match=r"playwright install chromium"):
        render.check_tools()

    assert "playwright install chromium" in doctor.report()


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
