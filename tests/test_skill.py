"""Skill install (claude/codex) and doctor output. Writes only under tmp_path."""

from __future__ import annotations

import importlib.util
import io
import re
import subprocess
import sys
from pathlib import Path

import pytest

from xplico import cli
from xplico.explainer import doctor

SENTINEL_TOKEN = "ghp_TESTSENTINEL9x8y7z"
TOOL_INSTALL = (
    "uv tool install --python 3.12 --with-executables-from playwright "
    '"xplico[video] @ git+https://github.com/komaksym/xplico"'
)


def test_installed_skill_reports_the_three_product_outputs(tmp_path: Path) -> None:
    installed = subprocess.run(
        [
            sys.executable,
            "-m",
            "xplico.cli",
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
    text = (tmp_path / "xplico-explain/SKILL.md").read_text()
    handoff = text.split("## 9.", 1)[1]
    for name in ("video.mp4", "page.html", "infographic.png"):
        assert name in handoff, name
    for name in ("map.html", "doc.html", "card.png", "comment.md"):
        assert name not in handoff, name


def _install(*argv: str) -> int:
    return cli.main(["skill", "install", *argv])


def test_skill_print_prints_bundled_instructions_cleanly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from xplico import skill

    monkeypatch.chdir(tmp_path)
    assert cli.main(["skill", "print"]) == 0

    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out == skill._canonical_text()
    assert captured.out.endswith("\n")
    assert captured.out.startswith("---\nname: xplico-explain\n")
    for anchor in (
        "# xplico-explain: write the board for one pull request video",
        "xplico board guide",
        "Require independent review before handoff",
        "xplico audit",
        "## 9. Tell the user where the 3 artifacts are",
    ):
        assert anchor in captured.out, anchor
    assert list(tmp_path.iterdir()) == []


def test_skill_print_matches_installed_claude_skill(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _install("claude", "--dest", str(tmp_path)) == 0
    capsys.readouterr()

    assert cli.main(["skill", "print"]) == 0

    captured = capsys.readouterr()
    installed = tmp_path / "xplico-explain" / "SKILL.md"
    assert captured.err == ""
    assert captured.out == installed.read_text()


def test_install_claude_keeps_frontmatter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from xplico import skill

    assert _install("claude", "--dest", str(tmp_path)) == 0

    written = tmp_path / "xplico-explain" / "SKILL.md"
    assert written.is_file()
    assert written.read_text().startswith(
        skill.skill_source().read_text().split("# xplico-explain")[0]
    )
    assert str(written) in capsys.readouterr().out


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_installed_adapter_guides_local_system_view(tmp_path: Path, agent: str) -> None:
    assert _install(agent, "--dest", str(tmp_path)) == 0
    path = "AGENTS.md" if agent == "codex" else "xplico-explain/SKILL.md"
    text = (tmp_path / path).read_text()
    assert "System View" in text and "short label" in text and "24 characters" in text
    assert "zero diff scenes" in text
    assert "review_question" in text and "120 seconds" in text
    assert "Play" in text and "page.html alone" in text
    assert "--look stripe-editorial --voice kokoro --infographic local" in text
    assert "--look stripe-editorial --voice none --infographic local" in text
    assert "kokoro ok" in text
    assert "silent" in text.lower()
    assert "do not prove every prose claim" in text
    assert "arrow direction" in text
    assert "xplico audit" in text
    assert text.index("xplico audit") < text.index("## 9.")
    assert "infographic/check.json" in text
    assert "one `diff` scene" not in text
    assert "baoyu-infographic" not in text and "generate one candidate" not in text


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_installed_skill_supports_video_only_setup_and_keeps_review_gates(
    tmp_path: Path, agent: str
) -> None:
    assert _install(agent, "--dest", str(tmp_path)) == 0
    path = "AGENTS.md" if agent == "codex" else "xplico-explain/SKILL.md"
    text = (tmp_path / path).read_text()
    assert "`xplico doctor`" in text
    assert "kokoro ok" in text
    assert "--voice none" in text
    assert "--look stripe-editorial --voice none --infographic local" in text
    assert "--look stripe-editorial --voice kokoro --infographic local" in text
    assert "Require independent review before handoff" in text
    assert "xplico audit" in text and "review.json" in text
    assert "review_question" in text
    assert "xplico board check" in text
    assert "xplico board coverage" in text
    assert "do not prove every prose claim" in text
    assert "arrow direction" in text


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_installed_guide_is_silent_unless_user_requests_narration(
    tmp_path: Path, agent: str
) -> None:
    assert _install(agent, "--dest", str(tmp_path)) == 0
    path = "AGENTS.md" if agent == "codex" else "xplico-explain/SKILL.md"
    text = (tmp_path / path).read_text()
    step1 = text.split("## 1.", 1)[1].split("## 2.", 1)[0]
    step7 = text.split("## 7.", 1)[1].split("## 8.", 1)[0]
    assert "Use `--voice none` unless the user explicitly requests narration." in step1
    assert "Use `--voice none` unless the user explicitly requests narration." in step7
    none_command = "--look stripe-editorial --voice none --infographic local"
    kokoro_command = "--look stripe-editorial --voice kokoro --infographic local"
    assert step7.index(none_command) < step7.index(kokoro_command)
    assert "When it reports `kokoro ok`, render the narrated" not in step7
    assert "Do not install voice packages or models without the user's approval" in step1


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_installed_guide_has_copyable_optional_voice_install(tmp_path: Path, agent: str) -> None:
    assert _install(agent, "--dest", str(tmp_path)) == 0
    path = "AGENTS.md" if agent == "codex" else "xplico-explain/SKILL.md"
    text = (tmp_path / path).read_text()
    commands = " ".join(text.replace("\\\n", " ").split())
    upgrade = (
        "uv tool install --reinstall --python 3.12 --with-executables-from playwright "
        '"xplico[video,voice] @ git+https://github.com/komaksym/xplico"'
    )
    linux_voice = (
        'uv pip install --torch-backend=cpu --python "$(uv tool dir)/xplico/bin/python" '
        '"xplico[voice] @ git+https://github.com/komaksym/xplico"'
    )
    spacy = 'uv pip install --python "$(uv tool dir)/xplico/bin/python"'
    model = (
        '"en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/'
        'en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"'
    )
    assert upgrade in commands
    assert linux_voice in commands
    assert (
        'uv tool install --reinstall --python 3.12 --with-executables-from playwright "xplico[voice] @'
        not in commands
    )
    assert "espeak-ng" in text
    assert "sudo apt-get install -y espeak-ng" in commands
    assert spacy in commands
    assert model in commands
    assert commands.index(upgrade) < commands.index(spacy)
    assert commands.index(linux_voice) < commands.index(spacy)
    assert commands.index("--with-executables-from playwright") < commands.index("en-core-web-sm @")
    assert commands.index("--torch-backend=cpu") < commands.index("en-core-web-sm @")


def test_install_claude_reinstall_is_clean(tmp_path: Path) -> None:
    assert _install("claude", "--dest", str(tmp_path)) == 0
    assert _install("claude", "--dest", str(tmp_path)) == 0

    assert [p for p in (tmp_path / "xplico-explain").iterdir()] == [
        tmp_path / "xplico-explain" / "SKILL.md"
    ]


def test_install_codex_writes_agents_section(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _install("codex", "--dest", str(tmp_path)) == 0

    written = tmp_path / "AGENTS.md"
    assert written.is_file()
    text = written.read_text()
    assert "xplico-explain" in text
    assert "xplico board check" in text
    assert str(written) in capsys.readouterr().out


def test_install_codex_preserves_existing_file_and_stays_idempotent(tmp_path: Path) -> None:
    agents = tmp_path / "AGENTS.md"
    agents.write_text("# My project\n\nNotes.\n")

    assert _install("codex", "--dest", str(tmp_path)) == 0
    assert _install("codex", "--dest", str(tmp_path)) == 0

    text = agents.read_text()
    assert text.startswith("# My project\n\nNotes.\n")
    assert text.count("xplico-explain:start") == 1
    assert text.count("xplico-explain:end") == 1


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
    assert (tmp_path / ".claude" / "skills" / "xplico-explain" / "SKILL.md").is_file()


def test_install_rejects_unknown_agent() -> None:
    with pytest.raises(SystemExit):
        _install("cursor", "--dest", ".")


def test_skill_text_follows_the_nine_plan_steps() -> None:
    from xplico import skill

    text = skill.skill_source().read_text()
    for step in range(1, 10):
        assert re.search(rf"^##?\s*{step}\.", text, re.MULTILINE), f"step {step}"

    for anchor in (
        "xplico explain --source",
        "xplico board guide",
        "xplico board show",
        "xplico board check",
        "xplico board coverage",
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
    chromium = doctor._chromium()
    assert TOOL_INSTALL in chromium
    assert "uv sync --python 3.12 --extra video" in chromium
    assert "playwright install chromium" in chromium
    assert "--with-deps" not in chromium


def test_doctor_linux_recovery_uses_full_tool_install_and_with_deps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)

    chromium = doctor._chromium()

    assert TOOL_INSTALL in chromium
    assert "playwright install --with-deps chromium" in chromium
    assert "playwright install chromium" not in chromium.replace(
        "playwright install --with-deps chromium", ""
    )


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        ("darwin", "playwright install chromium"),
        ("linux", "playwright install --with-deps chromium"),
    ],
)
def test_doctor_chromium_launch_failure_names_platform_recovery(
    monkeypatch: pytest.MonkeyPatch, platform: str, expected: str
) -> None:
    import playwright.sync_api

    class Broken:
        def __enter__(self) -> None:
            raise RuntimeError("missing system library\nsecond line")

        def __exit__(self, *exc: object) -> None:
            return None

    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(playwright.sync_api, "sync_playwright", lambda: Broken())

    line = doctor._chromium()

    assert "chromium missing (missing system library)" in line
    assert f"`{expected}`" in line


def test_doctor_explains_missing_kokoro_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name: None if name == "en_core_web_sm" else object(),
    )

    line = doctor._voice()

    assert "voice packages" in line
    assert "spaCy" in line
    assert "uv sync --extra video --extra voice --group voice-model" in line
    assert "uv pip install --python" in line
    assert (
        "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/"
        "en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
    ) in line
    assert "spacy download" not in line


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
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    chromium = doctor._chromium()
    assert "pip install 'xplico[video]'" not in chromium
    assert TOOL_INSTALL in chromium
    assert "uv sync --python 3.12 --extra video" in chromium
    assert "playwright install chromium" in chromium


def test_doctor_uses_linux_apt_and_cpu_torch_hints(monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil

    from xplico.presentation import infographic

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    monkeypatch.setattr(infographic, "tesseract_version", lambda: None)
    monkeypatch.setattr(importlib.util, "find_spec", lambda _name: None)

    assert "sudo apt install ffmpeg tesseract-ocr" in doctor._ffmpeg()
    assert "sudo apt install ffmpeg tesseract-ocr" in doctor._tesseract()
    voice = doctor._voice()
    assert "--torch-backend=cpu" in voice
    assert "espeak-ng" in voice


def test_doctor_uses_macos_brew_hints(monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil

    from xplico.presentation import infographic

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

    text = (tmp_path / "xplico-explain" / "SKILL.md").read_text()
    assert "xplico board find" in text
    assert "`xplico doctor`" in text


def test_skill_source_lives_beside_the_installer() -> None:
    from xplico import skill

    assert skill.skill_source().parent == Path(skill.__file__).parent


def test_board_guide_matches_installed_defaults() -> None:
    from xplico.explainer.boards import guide

    text = guide()
    assert "review_question" in text and "120 seconds" in text
    assert "--look stripe-editorial --voice kokoro --infographic local" in text
    assert "--look sorting" not in text
    assert "45 to 150" not in text and "one diff scene" not in text


def test_explain_defaults_to_narrated_local_board(monkeypatch: pytest.MonkeyPatch) -> None:
    from xplico.pipeline import ExplainCheckError

    options: dict[str, object] = {}

    def capture(*args: object, **kwargs: object) -> None:
        options.update(kwargs)
        raise ExplainCheckError("captured")

    monkeypatch.setattr(cli, "run_explain", capture)
    args = ["explain", "--source", "fixture:shop", "--board", "board.json"]
    assert cli.main(args) == 2
    assert options["local_infographic"] and options["voice"] == "kokoro"
    assert options["look_name"] == "stripe-editorial"
    assert cli.main([*args, "--voice", "auto", "--infographic", "local"]) == 2
    assert options.get("voice") == "auto"
    assert cli.main([*args, "--voice", "none"]) == 2
    assert not options["local_infographic"]
