"""Check release docs, PyPI description links, and repository templates."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

from readme_links import (
    BLOB,
    RAW,
    HTMLTargets,
    UnsafeLink,
    require_https_target,
    require_readme_target,
    resolve_repo_target,
)

ROOT = Path(__file__).resolve().parents[1]

LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")
DEMO_URL = "https://github.com/komaksym/xplico/releases/latest/download/xplico-demo-12s.mp4"


def _normalized(text: str) -> str:
    return " ".join(text.replace("\\\n", " ").split())


def _section(text: str, heading: str) -> str:
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:] if end == -1 else text[start:end]


def test_readme_links_are_absolute_and_repo_targets_exist() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    parser = HTMLTargets()
    parser.feed(text)
    markdown_targets = LINK.findall(text)
    html_targets = [target for _, _, target in parser.targets]
    assert markdown_targets, "README must contain Markdown links and images"
    assert html_targets, "README must contain HTML link and media attributes"
    for target in markdown_targets + html_targets:
        require_readme_target(target, ROOT)
    media_targets = [
        (tag, name, target) for tag, name, target in parser.targets if name in ("src", "srcset")
    ]
    assert media_targets, "README must contain HTML media attributes"
    for tag, name, target in media_targets:
        assert tag in {"img", "source"}, (tag, name, target)
        assert target.startswith(RAW), target
        local = require_readme_target(target, ROOT)
        assert local is not None and local.is_file(), target


def test_require_https_target_rejects_malformed_hostnames() -> None:
    require_https_target("https://github.com/komaksym/xplico")
    require_https_target("https://example.com:443/path")
    for target in (
        "https://",
        "https:///path",
        "https://?query",
        "https://:443/path",
        "https://user@/path",
        "https://foo bar/baz",
        "https://foo\tbar/baz",
        "https://example.com:bad/path",
        "https://[::1",
    ):
        with pytest.raises(UnsafeLink):
            require_https_target(target)


def test_repo_target_resolution_rejects_relative_missing_traversal_and_symlink_escape(
    tmp_path: Path,
) -> None:
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    inside = root / "docs" / "inside.png"
    inside.write_bytes(b"inside")
    outside = tmp_path / "outside.png"
    outside.write_bytes(b"outside")
    escape = root / "docs" / "escape.png"
    escape.symlink_to(outside)

    for target in ("docs/inside.png", "http://example.com/inside.png"):
        with pytest.raises(UnsafeLink):
            require_https_target(target)
    with pytest.raises(UnsafeLink):
        require_readme_target("docs/inside.png", root)
    assert resolve_repo_target(f"{RAW}docs/inside.png?raw=true", root) == inside.resolve()
    assert resolve_repo_target(f"{RAW}docs/inside.png", root) == inside.resolve()
    require_readme_target(f"{RAW}docs/inside.png", root)
    with pytest.raises(UnsafeLink):
        require_readme_target(f"{RAW}docs/missing.png", root)
    for target in (
        f"{RAW}../outside.png",
        f"{RAW}docs/../../outside.png",
        f"{RAW}/etc/passwd",
        f"{RAW}docs\\..\\outside.png",
        f"{RAW}%2e%2e/outside.png",
        f"{RAW}docs/%2e%2e/%2e%2e/outside.png",
        f"{RAW}docs%2f..%2f..%2foutside.png",
        f"{RAW}%252e%252e/outside.png",
        f"{RAW}docs/escape.png",
        f"{BLOB}docs/../../outside.png",
    ):
        with pytest.raises(UnsafeLink):
            resolve_repo_target(target, root)


def test_readme_documents_current_product_and_access_paths() -> None:
    text = (ROOT / "README.md").read_text()
    for name in (
        "video.mp4",
        "page.html",
        "infographic.png",
        "map.json",
        "board.json",
        "run.json",
        "review.json",
        "infographic/brief.json",
        "infographic/check.json",
        "infographic/prompt.md",
    ):
        assert name in text, name
    for stale in ("card.png", "doc.html", "map.html"):
        assert stale not in text, stale

    commands = _normalized(text)
    assert 'REPO="git+https://github.com/komaksym/xplico"' in commands
    assert (
        'uv tool install --python 3.12 --with-executables-from playwright "xplico[video] @ $REPO"'
    ) in commands
    assert "playwright install chromium" in commands
    assert "playwright install --with-deps chromium" in commands
    assert "xplico doctor" in commands
    assert "xplico explain --source fixture:shop --voice none" in commands
    assert "xplico skill install claude --dest ~/.claude/skills" in commands
    assert 'xplico skill install codex --dest "$PWD"' in text
    assert "--dest ~/.codex/skills" not in text
    assert "AGENTS.md" in text and "xplico-explain/SKILL.md" in text
    assert "xplico audit" in text and "review_question" in text
    assert "xplico skill print" in text
    assert "tested for this MVP" in text
    assert "DeepSeek" in text and "untested for this MVP" in text
    assert "pip install xplico" not in text
    assert "uv tool install xplico" not in text


def test_readme_keeps_demo_available_from_latest_release() -> None:
    text = (ROOT / "README.md").read_text()
    assert text.count(DEMO_URL) == 2
    assert "releases/download/v0.3.1/xplico-demo-12s.mp4" not in text


def test_readme_is_timeless_for_pypi_metadata() -> None:
    text = (ROOT / "README.md").read_text()
    assert "PyPI" not in text
    assert "0.3.1" not in text
    assert "0.3.2" not in text
    commands = _normalized(text)
    assert 'REPO="git+https://github.com/komaksym/xplico"' in commands
    expanded = commands.replace("$REPO", "git+https://github.com/komaksym/xplico")
    assert (
        "uv tool install --python 3.12 --with-executables-from playwright "
        '"xplico[video] @ git+https://github.com/komaksym/xplico"'
    ) in expanded
    assert "pip install xplico" not in text
    assert "uv tool install xplico" not in text


def test_readme_status_claims_only_verified_platforms() -> None:
    text = (ROOT / "README.md").read_text()
    status = next(line for line in text.splitlines() if line.startswith("**Status:**"))
    assert "alpha" in status
    assert "Verified on macOS with Python 3.12" in status
    assert "Ubuntu" not in status
    assert "0.3.1" not in status
    assert "0.3.2" not in status


def test_readme_states_agent_access_requirements_prominently() -> None:
    text = (ROOT / "README.md").read_text()
    quick_start = _section(text, "## Quick start")
    access = _section(text, "## Agents, models, and access paths")
    for section in (quick_start, access):
        assert "Codex CLI" in section, section[:80]
        assert "Claude Code" in section, section[:80]
        assert "API key" in section, section[:80]
        assert "local CLI" in section, section[:80]
    for plan in (
        "Plus",
        "Pro",
        "Max",
        "Ultra",
        "Team",
        "Enterprise",
        "Business",
        "Edu",
        "Console",
    ):
        assert plan in quick_start, plan
        assert plan in access, plan
    assert "Free and Go" in quick_start
    assert "Free and Go" in access
    assert "free claude.ai plan does not include Claude Code" in quick_start
    assert "free claude.ai plan does not include Claude Code" in access
    assert "https://developers.openai.com/codex/pricing" in quick_start
    assert "https://developers.openai.com/codex/pricing" in access
    assert "https://developers.openai.com/codex/auth" in access
    assert "https://developers.openai.com/codex/cli/" in access
    assert "https://code.claude.com/docs/en/setup" in access
    assert "https://code.claude.com/docs/en/authentication" in access
    assert "xplico skill print" in text
    assert "Gemini" in text and "DeepSeek" in text and "local models" in text
    assert "tested for this MVP" in text and "untested for this MVP" in text


def test_readme_documents_agent_self_setup_and_skill_print_for_any_model() -> None:
    text = (ROOT / "README.md").read_text()
    quick_start = _section(text, "## Quick start")
    setup = _section(text, "## Setup")
    install = _section(text, "## Install")
    access = _section(text, "## Agents, models, and access paths")

    assert "Let your agent set it up" in quick_start
    assert "Set up Xplico using this README." in quick_start
    assert "Let your agent set it up" not in setup
    assert "Set up Xplico using this README." not in setup

    for phrase in (
        "xplico[video]",
        "playwright install chromium",
        "playwright install --with-deps chromium",
        "xplico doctor",
        "xplico explain --source fixture:shop",
    ):
        assert phrase in install, phrase

    assert "xplico skill install claude" in setup
    assert "xplico skill install codex" in setup
    assert "xplico skill print" in setup
    for target in (
        "Claude Code",
        "Codex",
        "Gemini",
        "OpenCode",
        "DeepSeek",
        "Cursor",
        "local models",
    ):
        assert target in setup, target
    assert "open-weight" in setup

    assert "end-to-end tested for this MVP" not in setup
    assert "untested for this MVP" not in setup
    assert "end-to-end tested for this MVP" not in quick_start
    assert "untested for this MVP" not in quick_start

    for phrase in (
        "tested for this MVP",
        "untested for this MVP",
        "DeepSeek V4.1 Flash",
        "tool-use",
        "JSON",
    ):
        assert phrase in access, phrase
    assert "stronger" in access.lower()
    tested_line = next(line for line in access.splitlines() if "DeepSeek V4.1 Flash" in line)
    assert "end-to-end tested for this MVP" in tested_line
    assert "Gemini" in access and "untested for this MVP" in access


def test_readme_access_table_separates_agents_from_models() -> None:
    text = (ROOT / "README.md").read_text()
    access = _section(text, "## Agents, models, and access paths")
    rows = [line for line in access.splitlines() if line.startswith("| ")]
    agent_row = next(row for row in rows if row.startswith("| Coding agent CLI or app |"))
    model_row = next(row for row in rows if row.startswith("| Model |"))
    assert "Codex CLI" in agent_row and "Claude Code" in agent_row
    assert "DeepSeek" not in agent_row
    assert "DeepSeek V4.1 Flash" in model_row
    assert "end-to-end tested for this MVP" in model_row
    assert "OpenCode" in model_row or "coding agent" in model_row


def test_architecture_lists_current_commands_and_access_requirements() -> None:
    text = (ROOT / "docs/architecture.md").read_text()
    for stale in ("xplico brief", "xplico review", "xplico status", "xplico decide"):
        assert stale not in text, stale
    for current in (
        "xplico explain",
        "xplico board",
        "xplico audit",
        "xplico doctor",
        "xplico listen",
        "xplico skill install",
    ):
        assert current in text, current
    assert "playwright install --with-deps chromium" in text
    assert "Claude Pro, Max, Ultra, Team, or Enterprise" in text
    assert "Plus, Pro, Business, Enterprise, and Edu" in text
    assert "free claude.ai plan does not include Claude Code" in text
    assert "Gemini CLI" in text and "DeepSeek" in text and "untested" in text
    assert "DeepSeek V4.1 Flash" in text
    assert "end-to-end tested for this MVP" in text
    assert "including DeepSeek, are untested" not in text


def test_readme_optional_voice_upgrade_keeps_playwright_before_spacy() -> None:
    text = (ROOT / "README.md").read_text()
    narration = _section(text, "## Optional narration")
    commands = " ".join(narration.replace("\\\n", " ").split())
    upgrade = (
        "uv tool install --reinstall --python 3.12 --with-executables-from playwright "
        '"xplico[video,voice] @ git+https://github.com/komaksym/xplico"'
    )
    linux_voice = (
        'uv pip install --torch-backend=cpu --python "$(uv tool dir)/xplico/bin/python" '
        '"xplico[voice] @ git+https://github.com/komaksym/xplico"'
    )
    spacy = 'uv pip install --python "$(uv tool dir)/xplico/bin/python"'
    assert upgrade in commands
    assert linux_voice in commands
    assert (
        'uv tool install --reinstall --python 3.12 --with-executables-from playwright "xplico[voice] @'
        not in commands
    )
    assert "--with-executables-from playwright" in upgrade
    assert "[video,voice]" in upgrade
    assert "espeak-ng" in narration
    assert "sudo apt-get install -y espeak-ng" in narration
    assert spacy in commands
    assert commands.index(upgrade) < commands.index(spacy)
    assert commands.index(linux_voice) < commands.index(spacy)
    assert commands.index("--with-executables-from playwright") < commands.index("en-core-web-sm @")
    assert commands.index("--torch-backend=cpu") < commands.index("en-core-web-sm @")
    assert "uv sync --extra video --extra voice --group voice-model" in narration


def test_readme_distinguishes_codex_instructions_from_claude_skill() -> None:
    text = (ROOT / "README.md").read_text()
    setup = _section(text, "## Setup")
    quick_start = _section(text, "## Quick start")
    manual = _section(text, "## Explain your own PR")
    codex, claude = setup.split("**Claude Code.**", 1)
    assert "installed xplico-explain instructions" in codex
    assert "AGENTS.md" in codex
    assert "installed xplico-explain skill" in claude
    assert "xplico-explain/SKILL.md" in claude
    assert "installed xplico-explain instructions" in quick_start
    assert "installed xplico-explain skill" in quick_start
    assert "installed xplico-explain instructions" in manual


def test_readme_defaults_to_silent_video_unless_narration_is_requested() -> None:
    text = (ROOT / "README.md").read_text()
    manual = _section(text, "## Explain your own PR")
    narration = _section(text, "## Optional narration")
    assert "unless you explicitly request narration" in manual
    assert "silent" in manual
    assert "--voice none" in manual
    assert "`--voice none` always works and renders a captioned silent video" in narration


def test_quick_start_prompt_is_short_and_paste_ready() -> None:
    text = (ROOT / "README.md").read_text()
    quick_start = _section(text, "## Quick start")
    match = re.search(r"```text\n(.*?)\n\s*```", quick_start, re.DOTALL)
    assert match, "Quick start must include a text prompt"
    prompt = match.group(1)
    assert len(prompt.split()) <= 55
    assert re.findall(r"https://github\.com/[^\s]+/pull/\d+", prompt) == [
        "https://github.com/marshmallow-code/webargs/pull/832"
    ]
    assert "installed xplico-explain instructions" in prompt
    for artifact in ("video.mp4", "page.html", "infographic.png"):
        assert artifact in prompt
    assert "independent review" in prompt
    assert "post nothing" in prompt
    assert not re.search(r"xplico explain|--source|--out|\$PWD|<PR_URL>|<owner>|<repo>|<N>", prompt)
    assert "both copies" not in quick_start
    assert re.search(r"\breplac(?:e|ing)\b", quick_start, re.IGNORECASE)
    assert "<PR_URL>" not in text
    assert not re.search(r"<owner>|<repo>|<N>", text)


def test_manual_examples_use_the_same_small_public_pr() -> None:
    text = (ROOT / "README.md").read_text()
    example = "https://github.com/marshmallow-code/webargs/pull/832"
    manual = _section(text, "## Explain your own PR")
    assert manual.count(f"--source {example}") == 2


def test_pyproject_metadata_is_current_and_pypi_safe() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["name"] == "xplico"
    assert project["readme"] == "README.md"
    assert "GitHub pull requests" in project["description"]
    assert len(project["description"]) <= 120
    assert project["license"] == "MIT"
    assert "infographic" in project["keywords"]
    assert "Operating System :: MacOS" in project["classifiers"]
    assert "Operating System :: POSIX :: Linux" in project["classifiers"]
    for label, url in project["urls"].items():
        assert url.startswith("https://"), label
    assert project["urls"]["Documentation"].endswith("/docs/architecture.md")
    assert project["urls"]["Changelog"].endswith("/CHANGELOG.md")


def test_templates_and_status_docs_match_current_cli() -> None:
    pr_template = (ROOT / ".github/pull_request_template.md").read_text()
    assert "infographic.png" in pr_template
    assert "--infographic local" in pr_template
    assert "card.png" not in pr_template

    bug_template = (ROOT / ".github/ISSUE_TEMPLATE/bug_report.yml").read_text()
    assert "xplico explain" in bug_template
    assert "xplico map" not in bug_template

    evaluation = (ROOT / "docs/evaluation.md").read_text()
    assert "archive/eval-v0.2" in evaluation
    assert "../../eval/" not in evaluation

    status = (ROOT / "docs/mvp/STATUS.md").read_text()
    assert "MIT licensed" in status
    assert "lists an unverified `xplico` 0.1.0 distribution" in status
    assert "No `xplico` release exists" not in status
    assert "Version `0.3.2`" in status
    assert "Updated 2026-12-23." in status
    assert "../../eval/" not in status
    assert "../../../eval/" not in status
    assert "DeepSeek V4.1 Flash" in status
    assert "end-to-end tested for this MVP" in status
    assert "including DeepSeek, are untested" not in status

    publish = (ROOT / "docs/launch/PUBLISH.md").read_text()
    assert "lists an unverified `xplico` 0.1.0 distribution" in publish
    assert "returned 404" not in publish
    assert "Do not recommend `pip install xplico`" in publish
    assert "keep the GitHub install in `README.md`" in publish


def test_verify_skill_reports_current_package_version() -> None:
    text = (ROOT / ".agents/skills/verify/SKILL.md").read_text()
    assert "(currently `xplico 0.3.2`)" in text
    assert "(currently `xplico 0.3.1`)" not in text


def test_pr_template_uses_explicit_playwright_cache_for_visual_summary() -> None:
    text = (ROOT / ".github/pull_request_template.md").read_text()
    visual = _section(text, "## Visual summary")
    lines = [line.strip() for line in visual.splitlines()]
    export_index = next(
        i for i, line in enumerate(lines) if line.startswith("export PLAYWRIGHT_BROWSERS_PATH=")
    )
    install_index = next(
        i for i, line in enumerate(lines) if line == "uv run playwright install chromium"
    )
    render_index = next(
        i for i, line in enumerate(lines) if line.startswith("uv run xplico explain ")
    )
    assert export_index < install_index < render_index
    assert "playwright install --with-deps chromium" in visual
    assert "--infographic local" in visual
    assert "infographic.png" in visual
