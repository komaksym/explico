from __future__ import annotations

import re
import subprocess
import tarfile
import tomllib
import zipfile
from pathlib import Path
from typing import Any

from packaging.requirements import Requirement
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_VERSION = "0.3.2"

# First fixed releases from OSV PyPI advisories for the optional voice dependency graph.
VOICE_FLOORS = {
    "certifi": ("2026.10.19", "2026.7.22", "GHSA-6q48-6c7w-9gw2"),
    "filelock": ("4.3.0", "4.0.12", "GHSA-22wc-j8c9-7gxg"),
    "setuptools": ("84.1.0", "84.0.0", "GHSA-xmj3-9gf7-h52w"),
    "transformers": ("5.10.0", "4.57.6", "GHSA-xrqw-3rrv-vx5w"),  # tested pin: 5.10.4
}


def _pyproject() -> dict[str, Any]:
    return tomllib.loads((ROOT / "pyproject.toml").read_text())


def _locked_packages() -> dict[str, str]:
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    return {package["name"]: package["version"] for package in lock["package"]}


def _voice_requirements() -> dict[str, Requirement]:
    config = _pyproject()
    requirements = [Requirement(raw) for raw in config["project"]["optional-dependencies"]["voice"]]
    return {requirement.name.lower(): requirement for requirement in requirements}


def _expanded_shell_blocks(text: str) -> list[str]:
    blocks: list[str] = []
    for block in re.findall(r"```sh\n(.*?)```", text, re.DOTALL):
        variables: dict[str, str] = {}
        lines: list[str] = []
        for line in block.replace("\\\n", " ").splitlines():
            assignment = re.fullmatch(r'([A-Z][A-Z0-9_]*)="([^"]*)"', line.strip())
            if assignment:
                name, value = assignment.groups()
                for key in sorted(variables, key=len, reverse=True):
                    value = value.replace(f"${{{key}}}", variables[key]).replace(
                        f"${key}", variables[key]
                    )
                variables[name] = value
                continue
            for key in sorted(variables, key=len, reverse=True):
                line = line.replace(f"${{{key}}}", variables[key]).replace(
                    f"${key}", variables[key]
                )
            lines.append(line)
        blocks.append(" ".join(" ".join(lines).split()))
    return blocks


PYTHON_312 = {"python_version": "3.12", "python_full_version": "3.12.0"}


def _active_for_python_312(requirement: Requirement) -> bool:
    return requirement.marker is None or requirement.marker.evaluate(PYTHON_312)


def test_release_version_is_consistent_across_package_and_support_docs() -> None:
    import xplico

    config = _pyproject()
    assert config["project"]["name"] == "xplico"
    assert config["project"]["version"] == EXPECTED_VERSION
    assert getattr(xplico, "__version__", None) == EXPECTED_VERSION
    assert _locked_packages()["xplico"] == EXPECTED_VERSION

    changelog = (ROOT / "CHANGELOG.md").read_text()
    assert re.search(
        rf"^## \[{re.escape(EXPECTED_VERSION)}\] - \d{{4}}-\d{{2}}-\d{{2}}$",
        changelog,
        re.MULTILINE,
    )
    assert f"[{EXPECTED_VERSION}]: https://github.com/komaksym/xplico/" in changelog
    assert (
        f"[Unreleased]: https://github.com/komaksym/xplico/compare/v{EXPECTED_VERSION}...HEAD"
        in changelog
    )
    release = changelog.split(f"## [{EXPECTED_VERSION}]", 1)[1].split("\n## ", 1)[0]
    references = set(re.findall(r"(?<!\w)#\d+\b", release))
    assert {"#52", "#53", "#54", "#55", "#56"} <= references
    assert "## [0.3.1] - 2026-12-21" in changelog
    previous = changelog.split("## [0.3.1] - 2026-12-21", 1)[1].split("\n## ", 1)[0]
    assert "Renamed the package and CLI from `explico` to `xplico` (`#50`)." in previous
    assert "[0.3.1]: https://github.com/komaksym/xplico/releases/tag/v0.3.1" in changelog
    assert "## [0.2.0] - 2026-12-11" in changelog
    assert "## [0.1.0] - 2026-12-09" in changelog

    status = (ROOT / "docs/mvp/STATUS.md").read_text()
    assert f"Version `{EXPECTED_VERSION}`" in status
    verify_skill = (ROOT / ".agents/skills/verify/SKILL.md").read_text()
    assert f"(currently `xplico {EXPECTED_VERSION}`)" in verify_skill

    security = (ROOT / "SECURITY.md").read_text()
    assert "| `0.3.x` | Yes |" in security
    assert "| `< 0.3.0` | No |" in security


def test_voice_extra_and_lock_exclude_flagged_osv_versions() -> None:
    requirements = _voice_requirements()
    locked = _locked_packages()
    for package, (fixed, blocked, advisory) in VOICE_FLOORS.items():
        requirement = requirements.get(package)
        assert requirement is not None, f"voice extra must floor {package} ({advisory})"
        assert _active_for_python_312(requirement), (
            f"voice extra marker must enable {package} on Python 3.12"
        )
        assert Version(locked[package]) in requirement.specifier, (
            f"voice extra {package} must allow locked release {locked[package]}"
        )
        assert Version(blocked) not in requirement.specifier, (
            f"voice extra {package} still allows flagged release {blocked} ({advisory})"
        )
        assert Version(locked[package]) >= Version(fixed), (
            f"uv.lock holds {package} {locked[package]}, below OSV fix {fixed} ({advisory})"
        )


def test_voice_extra_constrains_torch_below_216_and_above_osv_fix() -> None:
    config = _pyproject()
    torch = _voice_requirements()["torch"]
    assert _active_for_python_312(torch), "voice extra marker must enable torch on Python 3.12"
    assert Version("2.15.0") in torch.specifier
    assert Version("2.16.0") not in torch.specifier
    assert Version("2.12.1") not in torch.specifier
    locked = _locked_packages()
    assert Version(locked["torch"]) in torch.specifier

    base = [Requirement(raw) for raw in config["project"]["dependencies"]]
    video = [Requirement(raw) for raw in config["project"]["optional-dependencies"]["video"]]
    assert not any(requirement.name == "torch" for requirement in base + video)


def test_pip_free_model_install_command_matches_voice_model_url() -> None:
    from xplico.explainer.voice import KOKORO_INSTALL_HINT, KOKORO_MODEL_URL

    (model,) = _pyproject()["dependency-groups"]["voice-model"]
    assert f"en-core-web-sm @ {KOKORO_MODEL_URL}" in model
    assert "uv pip install --python" in KOKORO_INSTALL_HINT
    assert f"en-core-web-sm @ {KOKORO_MODEL_URL}" in KOKORO_INSTALL_HINT
    assert "uv sync --extra video --extra voice --group voice-model" in KOKORO_INSTALL_HINT
    assert "spacy download" not in KOKORO_INSTALL_HINT

    architecture_path = ROOT / "docs/architecture.md"
    verify_skill_path = ROOT / ".agents/skills/verify/SKILL.md"
    for path in (architecture_path, verify_skill_path):
        text = path.read_text()
        assert "uv pip install --python" in text, path
        assert f"en-core-web-sm @ {KOKORO_MODEL_URL}" in text, path
        assert "spacy download" not in text, path

    readme = (ROOT / "README.md").read_text()
    assert "uv pip install --python" in readme
    assert "spacy download" not in readme
    readme_commands = _expanded_shell_blocks(readme)
    expected_model = f'"en-core-web-sm @ {KOKORO_MODEL_URL}"'
    assert any(
        "uv pip install --python" in command
        and "$(uv tool dir)/xplico/bin/python" in command
        and expected_model in command
        for command in readme_commands
    ), "README must keep the wrapped pinned spaCy model install command"

    architecture = architecture_path.read_text()
    tool_blocks = [
        block
        for block in re.findall(r"```sh\n(.*?)```", architecture, re.DOTALL)
        if "uv tool install" in block
    ]
    assert len(tool_blocks) == 2
    for block in tool_blocks:
        assert "uv pip install --python" in block, block
        assert f"en-core-web-sm @ {KOKORO_MODEL_URL}" in block, block


def test_publishable_metadata_has_no_direct_url_dependency(tmp_path: Path) -> None:
    config = _pyproject()
    requirements = list(config["project"]["dependencies"])
    for group in config["project"]["optional-dependencies"].values():
        requirements.extend(group)
    assert not any(" @ " in raw or "://" in raw for raw in requirements)

    (model,) = config["dependency-groups"]["voice-model"]
    assert model.startswith(
        "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/"
        "en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
    )

    build = subprocess.run(
        ["uv", "build", "--out-dir", str(tmp_path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert build.returncode == 0, build.stderr

    wheel = next(tmp_path.glob("xplico-*.whl"))
    with zipfile.ZipFile(wheel) as archive:
        wheel_metadata = archive.read(
            next(name for name in archive.namelist() if name.endswith(".dist-info/METADATA"))
        ).decode()
    sdist = next(tmp_path.glob("xplico-*.tar.gz"))
    with tarfile.open(sdist) as archive:
        index = next(member for member in archive.getmembers() if member.name.endswith("/PKG-INFO"))
        extracted = archive.extractfile(index)
        assert extracted is not None
        sdist_metadata = extracted.read().decode()

    for metadata in (wheel_metadata, sdist_metadata):
        assert f"Version: {EXPECTED_VERSION}" in metadata
        requires_dist = [
            line for line in metadata.splitlines() if line.startswith("Requires-Dist:")
        ]
        assert any("extra == 'voice'" in line and "transformers" in line for line in requires_dist)
        torch_lines = [line for line in requires_dist if "torch" in line]
        assert any(
            "extra == 'voice'" in line and "torch<2.16" in line and ">=2.13.0" in line
            for line in torch_lines
        )
        assert all("extra == 'voice'" in line for line in torch_lines)
        assert not any(" @ " in line or "en-core-web-sm" in line for line in requires_dist)
