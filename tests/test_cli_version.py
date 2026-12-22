"""`xplico --version` reports the package version from source and a built wheel."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import xplico

ROOT = Path(__file__).resolve().parents[1]


def test_cli_version_flag_exits_zero_and_prints_version() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "xplico.cli", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"xplico {xplico.__version__}\n"
    assert result.stderr == ""


def test_built_wheel_cli_prints_version(tmp_path: Path) -> None:
    wheel_dir = tmp_path / "dist"
    build = subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(wheel_dir)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert build.returncode == 0, build.stderr
    wheel = next(wheel_dir.glob("xplico-*.whl"))
    env_dir = tmp_path / "env"
    venv = subprocess.run(
        ["uv", "venv", "--python", sys.executable, str(env_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert venv.returncode == 0, venv.stderr
    installed = subprocess.run(
        ["uv", "pip", "install", "--python", str(env_dir / "bin" / "python"), str(wheel)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert installed.returncode == 0, installed.stderr
    result = subprocess.run(
        [str(env_dir / "bin" / "xplico"), "--version"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"xplico {xplico.__version__}\n"
    assert result.stderr == ""
