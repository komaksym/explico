"""Focused checks for the shared sync Playwright and asyncio test harness."""

from __future__ import annotations

import asyncio

import pytest

import conftest


def test_asyncio_run_keeps_real_semantics_inside_a_running_loop() -> None:
    async def inner() -> int:
        return 7

    async def outer() -> None:
        coro = inner()
        with pytest.raises(RuntimeError, match="cannot be called from a running event loop"):
            asyncio.run(coro)
        coro.close()

    asyncio.run(outer())


def test_sync_playwright_block_closes_pages_and_restores_loop_state() -> None:
    sync_api = pytest.importorskip("playwright.sync_api")

    async def value() -> int:
        return 7

    with sync_api.sync_playwright() as driver:
        browser = driver.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        page.set_content("<p>ready</p>")
        assert page.inner_text("p") == "ready"
        assert asyncio.run(value()) == 7
        with context.expect_page() as opened:
            page.evaluate("window.open('about:blank')")
        popup = opened.value
        popup.set_content("<p>popup</p>")
        assert popup.inner_text("p") == "popup"
        assert page.inner_text("p") == "ready"

    assert page.is_closed()
    with pytest.raises(RuntimeError, match="no running event loop"):
        asyncio.get_running_loop()
    assert asyncio.run(value()) == 7


def test_sync_playwright_blocks_reuse_the_worker_browser() -> None:
    sync_api = pytest.importorskip("playwright.sync_api")

    with sync_api.sync_playwright() as driver:
        first = driver.chromium.launch()
        first_page = first.new_page()
        first_page.set_content("<p>first</p>")
    browser = conftest._shared_state["browser"]

    with sync_api.sync_playwright() as driver:
        second = driver.chromium.launch()
        second_page = second.new_page()
        second_page.set_content("<p>second</p>")
        assert second_page.inner_text("p") == "second"

    assert conftest._shared_state["browser"] is browser
    assert first_page.is_closed()
    assert second_page.is_closed()
