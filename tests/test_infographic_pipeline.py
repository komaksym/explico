from __future__ import annotations

import json
from pathlib import Path

import pytest

from explico import cli, pipeline
from explico.explainer import render as explain_render
from explico.fixture_source import FixtureSource
from explico.identity import sha256_hex
from explico.model import PrRef
from explico.presentation import infographic as gate
from explico.verification import EligibilityPolicy
from test_infographic import blank_png

ROOT = Path(__file__).resolve().parents[1]


def test_explain_cli_reports_invalid_panels_before_rendering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    board_path = tmp_path / "board.json"
    board = json.loads((ROOT / "tests/data/boards/shop.json").read_text())
    board["infographic"] = {"mode": "panels", "headline": "Cart totals", "panels": []}
    board_path.write_text(json.dumps(board))
    renders: list[bool] = []

    def render(*args: object, **kwargs: object) -> explain_render.Rendered:
        renders.append(True)
        return explain_render.Rendered(1.0, 1, [], [])

    monkeypatch.setattr(explain_render, "render", render)
    assert (
        cli.main(
            [
                "explain",
                "--source",
                "fixture:shop",
                "--board",
                str(board_path),
                "--voice",
                "none",
                "--out",
                str(tmp_path / "out"),
            ]
        )
        == 2
    )
    assert "infographic: panels infographic needs 2 to" in capsys.readouterr().err
    assert not renders


def test_explain_gates_an_immutable_snapshot_and_records_readings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    candidate = blank_png(tmp_path / "candidate.png")
    captured = candidate.read_bytes()
    data = ROOT / "tests/data/explainer/maps/pr12.json"

    def check(path: Path, brief: gate.InfographicBrief) -> gate.GateDecision:
        candidate.write_bytes(b"changed while OCR ran")
        assert path.read_bytes() == captured
        return gate.GateDecision("pass", (), (), {"modes": {"psm-3": 18}, "failed_modes": []})

    monkeypatch.setattr(gate, "gate", check)
    result = pipeline.run_explain(
        FixtureSource(repo=tmp_path, resources={}),
        PrRef("acme", "shop", 1),
        lambda: 0.0,
        EligibilityPolicy(),
        tmp_path / "out",
        map_path=data,
        voice="none",
        infographics=(candidate,),
    )
    assert (result.out_dir / "infographic.png").read_bytes() == captured
    checks = json.loads((result.out_dir / "infographic/check.json").read_text())
    assert checks[0]["sha256"] == sha256_hex(captured)
    assert checks[0]["modes"] == {"psm-3": 18}
    assert checks[0]["failed_modes"] == []
    assert "Upload `infographic.png`" in (result.out_dir / "comment.md").read_text()
