"""xplico doctor: one line per dependency, ok or missing, with the install command."""

from __future__ import annotations

import os
import shutil
import sys

from xplico.install import playwright_install, tool_install
from xplico.presentation import infographic


def _system_install_hint() -> str:
    if sys.platform.startswith("linux"):
        return "sudo apt install ffmpeg tesseract-ocr"
    if sys.platform == "darwin":
        return "brew install ffmpeg tesseract"
    return "install ffmpeg and tesseract with your OS package manager (for example `winget`)"


def _ffmpeg() -> str:
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return "ffmpeg ok"

    return f"ffmpeg missing. Install it (for example `{_system_install_hint()}`)."


def _chromium() -> str:
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        return (
            f"chromium missing. Run `{tool_install()}`, then run "
            f"`{playwright_install()}`. In a repo checkout, run "
            f"`uv sync --python 3.12 --extra video` and `uv run {playwright_install()}`."
        )

    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as driver:
            driver.chromium.launch().close()
    except Exception as error:  # noqa: BLE001
        return f"chromium missing ({str(error).splitlines()[0]}). Run `{playwright_install()}`."

    return "chromium ok"


def _voice() -> str:
    from xplico.explainer.voice import KOKORO_INSTALL_HINT, SAY, available

    kokoro_hint = KOKORO_INSTALL_HINT
    if sys.platform.startswith("linux"):
        kokoro_hint += (
            " On Linux, install `espeak-ng` (`sudo apt install espeak-ng`) and pass "
            "`--torch-backend=cpu` to `uv pip install` to avoid CUDA wheels."
        )

    parts = []
    parts.append(
        "kokoro ok"
        if available("kokoro")
        else "kokoro missing (voice packages or spaCy `en_core_web_sm` unavailable). " + kokoro_hint
    )
    parts.append("say ok" if available("say") else f"say missing ({SAY} not on this machine)")
    parts.append("none ok (silent estimate, always works)")

    return "voice " + ", ".join(parts)


def _tesseract() -> str:
    version = infographic.tesseract_version()
    if not version:
        return (
            "tesseract missing or unavailable. "
            "With a board, `xplico explain` exits 2 and publishes no infographic. "
            f"Install it (for example `{_system_install_hint()}`)."
        )
    return f"{version} ok"


def _token() -> str:
    return "GITHUB_TOKEN " + ("set" if os.environ.get("GITHUB_TOKEN") else "unset")


def report() -> str:
    lines = [
        f"python {sys.version.split()[0]} ok",
        _ffmpeg(),
        _chromium(),
        _tesseract(),
        _voice(),
        _token(),
    ]

    return "\n".join(lines) + "\n"
