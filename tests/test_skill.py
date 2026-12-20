"""Skill install (claude/codex) and doctor output. Writes only under tmp_path."""

from __future__ import annotations

import importlib.util
import io
import re
import subprocess
import sys
from pathlib import Path

import pytest

from explico import cli
from explico.explainer import doctor

SENTINEL_TOKEN = "ghp_TESTSENTINEL9x8y7z"


def test_installed_skill_reports_the_three_product_outputs(tmp_path: Path) -> None:
    installed = subprocess.run(
        [
            sys.executable,
            "-m",
            "explico.cli",
            "skill",
            "install",
            "claude",
            "--dest",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert installed.returncode == 0, installed.stderr
    text = (tmp_path / "explico-explain/SKILL.md").read_text()
    handoff = text.split("## 9.", 1)[1]
    for name in ("video.mp4", "page.html", "infographic.png"):
        assert name in handoff, name
    for name in ("map.html", "doc.html", "card.png", "comment.md"):
        assert name not in handoff, name


def _install(*argv: str) -> int:
    return cli.main(["skill", "install", *argv])


def test_install_claude_keeps_frontmatter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from explico import skill

    assert _install("claude", "--dest", str(tmp_path)) == 0

    written = tmp_path / "explico-explain" / "SKILL.md"
    assert written.is_file()
    assert written.read_text().startswith(
        skill.skill_source().read_text().split("# explico-explain")[0]
    )
    assert str(written) in capsys.readouterr().out


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_installed_adapter_guides_local_system_view(tmp_path: Path, agent: str) -> None:
    assert _install(agent, "--dest", str(tmp_path)) == 0
    path = "AGENTS.md" if agent == "codex" else "explico-explain/SKILL.md"
    text = (tmp_path / path).read_text()
    assert "System View" in text and "short label" in text and "24 characters" in text
    assert "zero diff scenes" in text
    assert "review_question" in text and "120 seconds" in text
    assert "Play" in text and "page.html alone" in text
    assert "--look sorting --voice kokoro --infographic local" in text
    assert "infographic/check.json" in text
    assert "one `diff` scene" not in text
    assert "baoyu-infographic" not in text and "generate one candidate" not in text


def test_install_claude_reinstall_is_clean(tmp_path: Path) -> None:
    assert _install("claude", "--dest", str(tmp_path)) == 0
    assert _install("claude", "--dest", str(tmp_path)) == 0

    assert [p for p in (tmp_path / "explico-explain").iterdir()] == [
        tmp_path / "explico-explain" / "SKILL.md"
    ]


def test_install_codex_writes_agents_section(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _install("codex", "--dest", str(tmp_path)) == 0

    written = tmp_path / "AGENTS.md"
    assert written.is_file()
    text = written.read_text()
    assert "explico-explain" in text
    assert "explico board check" in text
    assert str(written) in capsys.readouterr().out


def test_install_codex_preserves_existing_file_and_stays_idempotent(tmp_path: Path) -> None:
    agents = tmp_path / "AGENTS.md"
    agents.write_text("# My project\n\nNotes.\n")

    assert _install("codex", "--dest", str(tmp_path)) == 0
    assert _install("codex", "--dest", str(tmp_path)) == 0

    text = agents.read_text()
    assert text.startswith("# My project\n\nNotes.\n")
    assert text.count("explico-explain:start") == 1
    assert text.count("explico-explain:end") == 1


def test_install_without_dest_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))

    assert _install("claude") == 2
    assert not (tmp_path / ".claude").exists()
    assert list(tmp_path.iterdir()) == []


def test_install_without_dest_yes_uses_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(sys, "stdin", io.StringIO("y\n"))

    assert _install("claude") == 0
    assert (tmp_path / ".claude" / "skills" / "explico-explain" / "SKILL.md").is_file()


def test_install_rejects_unknown_agent() -> None:
    with pytest.raises(SystemExit):
        _install("cursor", "--dest", ".")


def test_skill_text_follows_the_nine_plan_steps() -> None:
    from explico import skill

    text = skill.skill_source().read_text()
    for step in range(1, 10):
        assert re.search(rf"^##?\s*{step}\.", text, re.MULTILINE), f"step {step}"

    for anchor in (
        "explico explain --source",
        "explico board guide",
        "explico board show",
        "explico board check",
        "explico board coverage",
        "--board",
        "--out",
        "posted nothing",
    ):
        assert anchor in text, anchor


def test_doctor_reports_each_dependency_with_ok_or_missing() -> None:
    lines = doctor.report().splitlines()
    joined = "\n".join(lines).lower()

    for name in ("python", "ffmpeg", "chromium", "voice", "github_token"):
        assert name in joined, name

    assert lines, "one line per dependency"
    for line in lines:
        assert "ok" in line or "missing" in line or "set" in line or "unset" in line, line


def test_doctor_missing_tools_name_the_install_command(monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    assert "brew install ffmpeg" in doctor._ffmpeg()

    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    assert "playwright install chromium" in doctor._chromium()


def test_doctor_explains_missing_kokoro_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name: None if name == "en_core_web_sm" else object(),
    )

    line = doctor._voice()

    assert "voice packages" in line
    assert "spaCy" in line
    assert "uv sync --extra video --extra voice" in line
    assert "python -m spacy download en_core_web_sm" in line


def test_doctor_reports_available_kokoro(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(importlib.util, "find_spec", lambda _name: object())

    assert "kokoro ok" in doctor._voice()


def test_doctor_never_prints_the_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", SENTINEL_TOKEN)
    report = doctor.report()

    assert SENTINEL_TOKEN not in report
    assert "GITHUB_TOKEN set" in report

    monkeypatch.delenv("GITHUB_TOKEN")
    assert "GITHUB_TOKEN unset" in doctor.report()


def test_doctor_command_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["doctor"]) == 0
    assert "GITHUB_TOKEN" in capsys.readouterr().out


def test_doctor_never_recommends_pypi_pip_install(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    chromium = doctor._chromium()
    assert "pip install 'explico[video]'" not in chromium
    assert 'uv tool install "explico[video] @ git+https://github.com/komaksym/explico"' in chromium
    assert "uv sync --extra video" in chromium
    assert "playwright install chromium" in chromium


def test_doctor_uses_linux_apt_and_cpu_torch_hints(monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil

    from explico.presentation import infographic

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    monkeypatch.setattr(infographic, "tesseract_version", lambda: None)
    monkeypatch.setattr(importlib.util, "find_spec", lambda _name: None)

    assert "sudo apt install ffmpeg tesseract-ocr" in doctor._ffmpeg()
    assert "sudo apt install ffmpeg tesseract-ocr" in doctor._tesseract()
    assert "--torch-backend=cpu" in doctor._voice()


def test_doctor_uses_macos_brew_hints(monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil

    from explico.presentation import infographic

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    monkeypatch.setattr(infographic, "tesseract_version", lambda: None)

    assert "brew install ffmpeg tesseract" in doctor._ffmpeg()
    assert "brew install ffmpeg tesseract" in doctor._tesseract()


def test_cli_help_prints_user_facing_description() -> None:
    help_text = " ".join(cli.build_parser().format_help().split())
    assert (
        "Generate local PR walkthrough videos, interactive HTML pages, and infographics."
        in help_text
    )
    assert "Thin: parse arguments" not in help_text


def test_installed_skill_matches_board_tool_names(tmp_path: Path) -> None:
    assert _install("claude", "--dest", str(tmp_path)) == 0

    text = (tmp_path / "explico-explain" / "SKILL.md").read_text()
    assert "explico board find" in text
    assert "`explico doctor`" in text


def test_skill_source_lives_beside_the_installer() -> None:
    from explico import skill

    assert skill.skill_source().parent == Path(skill.__file__).parent


def test_board_guide_matches_installed_defaults() -> None:
    from explico.explainer.boards import guide

    text = guide()
    assert "review_question" in text and "120 seconds" in text
    assert "45 to 150" not in text and "one diff scene" not in text


def test_explain_defaults_to_narrated_local_board(monkeypatch: pytest.MonkeyPatch) -> None:
    from explico.pipeline import ExplainCheckError

    options: dict[str, object] = {}

    def capture(*args: object, **kwargs: object) -> None:
        options.update(kwargs)
        raise ExplainCheckError("captured")

    monkeypatch.setattr(cli, "run_explain", capture)
    args = ["explain", "--source", "fixture:shop", "--board", "board.json"]
    assert cli.main(args) == 2
    assert options["local_infographic"] and options["voice"] == "kokoro"
    assert options["look_name"] == "sorting"
    assert cli.main([*args, "--voice", "auto", "--infographic", "local"]) == 2
    assert options.get("voice") == "auto"
    assert cli.main([*args, "--voice", "none"]) == 2
    assert not options["local_infographic"]
