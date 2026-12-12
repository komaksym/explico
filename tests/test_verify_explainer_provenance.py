"""Regression tests requiring PR explainers to come from `prc explain` itself."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "verify_explainer_provenance.py"
AGENTS_MD = REPO / "AGENTS.md"
VERIFY_SKILL = REPO / ".agents" / "skills" / "verify" / "SKILL.md"
EXPLAIN_SKILL = REPO / ".agents" / "skills" / "verify" / "features" / "explain.md"


def _load_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("verify_explainer_provenance", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _valid_run() -> dict[str, Any]:
    return {
        "check_passed": True,
        "check": {"passed": True},
        "look": "sorting",
        "voice": "kokoro",
        "duration": 108.0,
        "duration_seconds": 108.0,
        "infographic": {
            "status": "passed",
            "verdict": "pass",
            "published_sha256": "0" * 64,
            "attempts": [{"name": "candidate.png", "sha256": "0" * 64, "verdict": "pass"}],
        },
    }


def _make_explainer(
    out: Path,
    *,
    scenes: list[dict[str, Any]] | None = None,
    page_look: str = "sorting",
) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    (out / "video.mp4").write_bytes(b"fake-video-bytes")
    (out / "page.html").write_text(
        f"<style>:root{{--prc-look: {page_look};}}</style>", encoding="utf-8"
    )
    (out / "infographic.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    (out / "board.json").write_text(
        json.dumps({"scenes": scenes or [{"type": "title"}, {"type": "groups"}]}),
        encoding="utf-8",
    )
    run = _valid_run()
    run["artifacts"] = {
        path.name: {
            "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        for path in out.iterdir()
    }
    run["infographic"]["published_sha256"] = run["artifacts"]["infographic.png"]["sha256"]
    (out / "run.json").write_text(json.dumps(run), encoding="utf-8")
    return out


def _edit_run(out: Path, **changes: Any) -> None:
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    run.update(changes)
    (out / "run.json").write_text(json.dumps(run), encoding="utf-8")


def _run_verifier(*args: str, probe: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        env=None if probe else {**os.environ, "PATH": ""},
        capture_output=True,
        text=True,
        check=False,
    )


def _receipt(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(result.stdout))


def _failures(result: subprocess.CompletedProcess[str]) -> str:
    receipt = _receipt(result)
    assert receipt["status"] == "FAIL"
    return "\n".join(receipt["failures"])


@pytest.mark.parametrize("name", ["board.json", "page.html", "infographic.png", "video.mp4"])
def test_changed_artifact_rejected(tmp_path: Path, name: str) -> None:
    out = _make_explainer(tmp_path)
    path = out / name
    data = path.read_bytes()
    path.write_bytes(data.swapcase() if name != "board.json" else data.replace(b"title", b"other"))
    assert name in _failures(_run_verifier(str(out)))


def test_stale_published_hash_rejected(tmp_path: Path) -> None:
    out = _make_explainer(tmp_path)
    _edit_run(out, infographic={"verdict": "pass", "published_sha256": "0" * 64})
    assert "published_sha256" in _failures(_run_verifier(str(out)))


def test_missing_receipts_rejected(tmp_path: Path) -> None:
    out = _make_explainer(tmp_path)
    _edit_run(out, artifacts={})
    assert "board.json" in _failures(_run_verifier(str(out)))


@pytest.mark.skipif(not shutil.which("ffprobe"), reason="requires ffprobe")
def test_corrupt_video_cannot_fall_back_to_recorded_duration(tmp_path: Path) -> None:
    out = _make_explainer(tmp_path)
    assert "ffprobe" in _failures(_run_verifier(str(out), probe=True))


def test_duration_limit_and_override(tmp_path: Path) -> None:
    out = _make_explainer(tmp_path)
    _edit_run(out, duration=120.1, duration_seconds=120.1)
    assert "120.0" in _failures(_run_verifier(str(out)))
    assert _run_verifier(str(out), "--max-seconds", "150").returncode == 0


def test_valid_prc_explain_output_passes(tmp_path: Path) -> None:
    """A `prc explain --look sorting --voice kokoro` System View folder passes."""
    out = _make_explainer(tmp_path / "out")

    result = _run_verifier(str(out))

    assert result.returncode == 0, result.stdout + result.stderr
    receipt = _receipt(result)
    assert receipt["status"] == "PASS"
    assert receipt["failures"] == []
    assert receipt["look"] == "sorting"
    assert receipt["voice"] == "kokoro"
    assert receipt["duration"] == 108.0
    assert receipt["check_passed"] is True


def test_out_flag_form_passes(tmp_path: Path) -> None:
    out = _make_explainer(tmp_path / "out")

    result = _run_verifier("--out", str(out))

    assert result.returncode == 0, result.stdout + result.stderr
    assert _receipt(result)["status"] == "PASS"


def test_missing_run_json_rejects_standalone_skia_drift(tmp_path: Path) -> None:
    """2026-12-12: a standalone Skia script wrote artifacts with no `prc explain` run.json."""
    out = _make_explainer(tmp_path / "out", page_look="paper")
    (out / "run.json").unlink()

    result = _run_verifier(str(out))

    assert result.returncode != 0
    assert "run.json" in _failures(result)


def test_duration_395_8_rejects_six_minute_drift(tmp_path: Path) -> None:
    """The standalone Skia cut ran 6m36s (395.8s)."""
    out = _make_explainer(tmp_path / "out")
    _edit_run(out, duration=395.8, duration_seconds=395.8)

    result = _run_verifier(str(out))

    assert result.returncode != 0
    failures = _failures(result)
    assert "395.8" in failures
    assert "120.0" in failures


def test_non_sorting_look_rejects_cream_paper_drift(tmp_path: Path) -> None:
    """2026-12-12: the cream-paper drift used a one-off look, not `sorting`."""
    out = _make_explainer(tmp_path / "out", page_look="paper")
    _edit_run(out, look="paper")

    result = _run_verifier(str(out))

    assert result.returncode != 0
    failures = _failures(result)
    assert "sorting" in failures
    assert "paper" in failures


def test_say_voice_rejects_forced_macos_say(tmp_path: Path) -> None:
    """2026-12-12: forced macOS `say` narration must not pass as a Kokoro explainer."""
    out = _make_explainer(tmp_path / "out")
    _edit_run(out, voice="say")

    result = _run_verifier(str(out))

    assert result.returncode != 0
    failures = _failures(result)
    assert "say" in failures
    assert "kokoro" in failures


def test_diff_scene_rejects_non_system_view_board(tmp_path: Path) -> None:
    """2026-12-12: a raw `diff` scene must not pass under System View mode."""
    out = _make_explainer(
        tmp_path / "out",
        scenes=[{"type": "groups"}, {"type": "diff", "file": "src/prc/pipeline.py"}],
    )

    result = _run_verifier(str(out))

    assert result.returncode != 0
    failures = _failures(result)
    assert "diff" in failures
    assert "System View" in failures


def test_allow_code_scenes_is_the_explicit_opt_out(tmp_path: Path) -> None:
    out = _make_explainer(
        tmp_path / "out",
        scenes=[{"type": "groups"}, {"type": "diff", "file": "src/prc/pipeline.py"}],
    )

    result = _run_verifier(str(out), "--allow-code-scenes")

    assert result.returncode == 0, result.stdout + result.stderr


def test_allow_look_and_allow_voice_are_explicit_opt_outs(tmp_path: Path) -> None:
    out = _make_explainer(tmp_path / "out", page_look="paper")
    _edit_run(out, look="paper", voice="say")

    result = _run_verifier(str(out), "--allow-look", "paper", "--allow-voice", "say")

    assert result.returncode == 0, result.stdout + result.stderr


def test_check_passed_false_rejected(tmp_path: Path) -> None:
    out = _make_explainer(tmp_path / "out")
    _edit_run(out, check_passed=False)

    result = _run_verifier(str(out))

    assert result.returncode != 0
    assert "check_passed" in _failures(result)


def test_infographic_verdict_fail_rejected(tmp_path: Path) -> None:
    out = _make_explainer(tmp_path / "out")
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    run["infographic"] = {"status": "failed", "verdict": "fail", "attempts": []}
    (out / "run.json").write_text(json.dumps(run), encoding="utf-8")

    result = _run_verifier(str(out))

    assert result.returncode != 0
    assert "infographic" in _failures(result).lower()


def test_empty_artifact_rejected(tmp_path: Path) -> None:
    out = _make_explainer(tmp_path / "out")
    (out / "infographic.png").write_bytes(b"")

    result = _run_verifier(str(out))

    assert result.returncode != 0
    assert "infographic.png" in _failures(result)


def test_injected_probe_duration_overrides_run_json(tmp_path: Path) -> None:
    """The ffprobe duration is injectable, so unit tests need no rendered video."""
    module = _load_module()
    out = _make_explainer(tmp_path / "out")

    def long_probe(video: Path) -> float:
        assert video.name == "video.mp4"
        return 200.0

    result = module.verify_provenance(out, duration_probe=long_probe)

    assert result.status == "FAIL"
    assert any("200.0" in failure for failure in result.failures)


def test_docs_require_provenance_verifier_and_pipeline_rule() -> None:
    docs = (
        ("AGENTS.md", AGENTS_MD.read_text(encoding="utf-8")),
        (".agents/skills/verify/features/explain.md", EXPLAIN_SKILL.read_text(encoding="utf-8")),
        (".agents/skills/verify/SKILL.md", VERIFY_SKILL.read_text(encoding="utf-8")),
    )
    for path_label, text in docs:
        lower = text.lower()
        for marker in (
            "scripts/verify_explainer_provenance.py",
            "prc explain",
            "sorting",
            "kokoro",
            "system view",
        ):
            assert marker in lower, f"{path_label} must require {marker}"
