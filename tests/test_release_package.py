from __future__ import annotations

import os
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("mode", ["online-cold", "offline-warm", "offline-cold"])
def test_release_cache_modes_and_failed_attempt_evidence(tmp_path: Path, mode: str) -> None:
    root = tmp_path / "project"
    (root / "scripts").mkdir(parents=True)
    script = root / "scripts/verify-release.sh"
    script.write_bytes((ROOT / "scripts/verify-release.sh").read_bytes())
    (root / "scripts/check-hygiene.sh").write_bytes(
        (ROOT / "scripts/check-hygiene.sh").read_bytes()
    )
    test = root / "tests/test_card_receipts.py"
    test.parent.mkdir()
    test.write_text('"""Release regression sentinel."""\n')
    for name in ("eval/runs/2026-10-06-full", "docs/media"):
        (root / name).mkdir(parents=True)
    subprocess.run(["git", "init", "--quiet", str(root)], check=True)
    subprocess.run(
        ["git", "-C", str(root), "add", "scripts/verify-release.sh", "tests/test_card_receipts.py"],
        check=True,
    )
    commands = tmp_path / "bin"
    commands.mkdir()
    cache = tmp_path / "uv-cache"
    cache.mkdir()
    if mode == "offline-warm":
        (cache / "cached-package").touch()
    uv = commands / "uv"
    uv.write_text(
        "#!/bin/sh\n"
        'if [ "$*" = "cache dir" ]; then echo "$UV_CACHE_DIR"; exit 0; fi\n'
        'if [ "$1" != "sync" ]; then exit 18; fi\n'
        'if [ -z "${UV_OFFLINE:-}" ]; then\n'
        '  case " $* " in *" --offline "*) exit 19;; esac\n'
        "fi\n"
        "sh -c 'echo \"stopped-before-sync uv=${UV_OFFLINE:-unset} "
        "HF=${HF_HUB_OFFLINE:-unset} Whisper=${XPLICO_WHISPER_OFFLINE:-unset}\" >&2'\n"
        "exit 17\n"
    )
    uv.chmod(0o755)
    env = {**os.environ, "PATH": f"{commands}:{os.environ['PATH']}", "UV_CACHE_DIR": str(cache)}
    env.pop("UV_OFFLINE", None)
    env.pop("HF_HUB_OFFLINE", None)
    env.pop("XPLICO_WHISPER_OFFLINE", None)
    proof = root / "artifacts/release/verify"
    command = ["bash", str(script)]
    offline = mode.startswith("offline")
    if offline:
        command.append("--offline")
    if mode == "offline-cold":
        result = subprocess.run(command, env=env, capture_output=True, text=True)
        assert result.returncode == 2, result.stderr
        assert "needs a warm uv cache" in result.stderr
        assert not proof.exists()
        return
    for _ in range(2):
        result = subprocess.run(command, env=env, capture_output=True, text=True)
        assert result.returncode == 17, result.stderr
    logs = list(proof.rglob("sync.log"))
    assert len(logs) == 2, f"expected two preserved run logs, found {logs}"
    setting = "1" if offline else "unset"
    uv_setting = "true" if offline else "unset"
    assert all(f"uv={uv_setting} HF={setting} Whisper={setting}" in log.read_text() for log in logs)
    for path in proof.glob("run-*/checkout.txt"):
        checkout = Path(path.read_text().strip())
        assert (checkout / "tests/test_card_receipts.py").read_text() == test.read_text()
    assert not (proof / "latest-success.txt").exists()


@pytest.mark.parametrize("source, expected", [("value = 1\n", 17), ("import missing\n", 18)])
def test_release_copy_preserves_lint_scope(tmp_path: Path, source: str, expected: int) -> None:
    import os
    import shutil

    # verify-release.sh runs .venv/bin/python -m pytest without the venv on PATH,
    # so look for ruff beside the interpreter that runs this test.
    ruff = shutil.which("ruff", path=str(Path(sys.executable).parent))
    assert ruff is not None
    root = tmp_path / "project"
    (root / "scripts").mkdir(parents=True)
    script = root / "scripts/verify-release.sh"
    script.write_bytes((ROOT / "scripts/verify-release.sh").read_bytes())
    shutil.copyfile(ROOT / "scripts/check-hygiene.sh", root / "scripts/check-hygiene.sh")
    (root / ".gitignore").write_text("artifacts/\n")
    (root / "source.py").write_text(source)
    (root / "docs/media/artifacts").mkdir(parents=True)
    (root / "docs/media/artifacts/experiment.py").write_text("import unused\n")
    subprocess.run(["git", "init", "--quiet", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    commands = tmp_path / "bin"
    commands.mkdir()
    uv = commands / "uv"
    uv.write_text(
        f"#!{sys.executable}\n"
        "import subprocess, sys\n"
        f"result = subprocess.run([{ruff!r}, 'check', '.'])\n"
        "sys.exit(17 if result.returncode == 0 else 18)\n"
    )
    uv.chmod(0o755)
    result = subprocess.run(
        ["bash", str(script)],
        env={**os.environ, "PATH": f"{commands}:{os.environ['PATH']}"},
        capture_output=True,
        text=True,
    )
    proof = root / "artifacts/release/verify"
    log = next(proof.glob("run-*/sync.log"))
    assert result.returncode == expected, log.read_text()
    if expected == 17:
        assert "All checks passed" in log.read_text()
    else:
        assert "source.py" in log.read_text()
    checkout = Path((log.parent / "checkout.txt").read_text().strip())
    assert (checkout / "docs/media/artifacts/experiment.py").is_file()
    assert "experiment.py" not in log.read_text()


def test_generated_eval_audio_stays_out_of_git(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_bytes((ROOT / ".gitignore").read_bytes())
    paths = [
        "eval/runs/release/outputs/pr12/narration.wav",
        "eval/runs/release/outputs/pr12/audio/0.wav",
    ]
    ignored = subprocess.run(
        ["git", "check-ignore", "--no-index", *paths],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert set(ignored.stdout.splitlines()) == set(paths), ignored.stdout


def test_installed_video_extra_can_use_the_available_browser(tmp_path: Path) -> None:
    build = subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(tmp_path / "dist")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert build.returncode == 0, build.stderr
    env = tmp_path / "env"
    subprocess.run(["uv", "venv", "--python", sys.executable, str(env)], check=True)
    wheel = next((tmp_path / "dist").glob("xplico-*.whl"))
    with zipfile.ZipFile(wheel) as archive:
        wheel_paths = set(archive.namelist())
    expected_fonts = {
        "xplico/explainer/assets/fonts/plus-jakarta-sans-latin.woff2",
        "xplico/explainer/assets/fonts/jetbrains-mono-latin.woff2",
        "xplico/explainer/assets/fonts/OFL-PlusJakartaSans.txt",
        "xplico/explainer/assets/fonts/OFL-JetBrainsMono.txt",
    }
    assert expected_fonts <= wheel_paths, sorted(expected_fonts - wheel_paths)
    exported = subprocess.run(
        [
            "uv",
            "export",
            "--frozen",
            "--no-dev",
            "--extra",
            "video",
            "--no-hashes",
            "--no-emit-project",
            "--output-file",
            str(tmp_path / "dist" / "wheel-requirements.txt"),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert exported.returncode == 0, exported.stderr
    installed = subprocess.run(
        ["uv", "pip", "install", "--python", str(env / "bin/python"),
         "--requirement", str(tmp_path / "dist" / "wheel-requirements.txt"),
         f"{wheel}[video]"],
        capture_output=True,
        text=True,
        check=False,
    )  # fmt: skip
    assert installed.returncode == 0, installed.stderr
    doctor_env = dict(os.environ)
    cached = doctor_env.get("PLAYWRIGHT_BROWSERS_PATH") or str(
        ROOT / "artifacts" / "release" / "browser-cache"
    )
    if Path(cached).exists():
        doctor_env["PLAYWRIGHT_BROWSERS_PATH"] = cached
    doctor = subprocess.run(
        [str(env / "bin/xplico"), "doctor"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env=doctor_env,
    )
    proof = ROOT / "artifacts/e2e/wheel"
    proof.mkdir(parents=True, exist_ok=True)
    (proof / "doctor.log").write_text(doctor.stdout + doctor.stderr)
    assert doctor.returncode == 0, doctor.stderr
    assert "chromium ok" in doctor.stdout, doctor.stdout


def test_source_archive_contains_only_release_files(tmp_path: Path) -> None:
    build = subprocess.run(
        ["uv", "build", "--sdist", "--out-dir", str(tmp_path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert build.returncode == 0, build.stderr
    archive = next(tmp_path.glob("xplico-*.tar.gz"))
    with tarfile.open(archive) as source:
        paths = {
            Path(member.name).relative_to(source.getmembers()[0].name.split("/")[0]).as_posix()
            for member in source.getmembers()
            if member.isfile()
        }
    metadata = {
        "PKG-INFO",
        "pyproject.toml",
        "README.md",
        "LICENSE",
        "uv.lock",
        ".python-version",
        ".gitignore",
    }
    unexpected = {
        path for path in paths if path not in metadata and not path.startswith("src/xplico/")
    }
    assert not unexpected, sorted(unexpected)[:20]
    assert {"pyproject.toml", "README.md", "LICENSE", "src/xplico/cli.py"} <= paths
    assert {
        "src/xplico/explainer/assets/engine.js",
        "src/xplico/explainer/assets/engine.css",
        "src/xplico/explainer/assets/page.js",
        "src/xplico/explainer/assets/page.css",
        "src/xplico/explainer/assets/BOARD.md",
        "src/xplico/explainer/assets/fonts/plus-jakarta-sans-latin.woff2",
        "src/xplico/explainer/assets/fonts/jetbrains-mono-latin.woff2",
        "src/xplico/explainer/assets/fonts/OFL-PlusJakartaSans.txt",
        "src/xplico/explainer/assets/fonts/OFL-JetBrainsMono.txt",
        "src/xplico/skill/SKILL.md",
    } <= paths


def test_pyproject_pins_python_312_for_kokoro_compatibility() -> None:
    import tomllib

    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert pyproject["project"]["requires-python"] == ">=3.12,<3.13"
