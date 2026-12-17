from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import pytest

# Video renders spawn several browser and ffmpeg threads per worker, so xdist's
# one-worker-per-core default oversubscribes an 8+ core host.
os.environ.setdefault("PYTEST_XDIST_AUTO_NUM_WORKERS", str(min(8, os.cpu_count() or 1)))

from explico.fixture_source import FIXTURE_EPOCH, FixtureSource
from explico.model import PrRef
from explico.scenarios import SCENARIOS


class FakeClock:
    def __init__(self, start: float = FIXTURE_EPOCH) -> None:
        self.now = start

    def __call__(self) -> float:
        self.now += 1.0

        return self.now


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def make_source(tmp_path: Path) -> Callable[[str], tuple[FixtureSource, PrRef]]:
    def make(name: str) -> tuple[FixtureSource, PrRef]:
        return SCENARIOS[name](tmp_path)

    return make
