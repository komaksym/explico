"""Shared Playwright and xplico install commands for doctor and renderer errors."""

from __future__ import annotations

import sys


def playwright_install() -> str:
    if sys.platform.startswith("linux"):
        return "playwright install --with-deps chromium"
    return "playwright install chromium"


def tool_install() -> str:
    return (
        "uv tool install --python 3.12 --with-executables-from playwright "
        '"xplico[video] @ git+https://github.com/komaksym/xplico"'
    )
