import json
from pathlib import Path

import pytest

from prc import cli
from prc.explainer.independent import prepare


@pytest.mark.parametrize(
    "name", ["map.json", "board.json", "video.mp4", "page.html", "infographic.png"]
)
def test_review_round(tmp_path: Path, name: str) -> None:
    for file in ("map.json", "board.json", "video.mp4", "page.html", "infographic.png"):
        (tmp_path / file).write_text(file)
    command = ["audit", str(tmp_path)]
    assert cli.main(command) == 2
    prepare(tmp_path)
    assert cli.main(command) == 2
    receipt = tmp_path / "review.json"
    report = json.loads(receipt.read_text())
    assert report["status"] == "pending"
    response = tmp_path / "response.json"
    submit = [*command, "--submit", str(response), "--author", "writer"]
    report.update(
        status="passed",
        reviewer="writer",
        evidence={
            "claims": "cart.py:12 applies discount",
            "omissions": "coverage excludes unchanged tax",
            "links": "page source opens cart.py:12",
            "graphics": "PNG arrows end at checkout",
            "motion": "00:12 title leaves before groups enter",
        },
    )
    response.write_text(json.dumps(report))
    assert cli.main(submit) == 2
    report["reviewer"] = "child-1"
    report["evidence"]["motion"] = " "
    response.write_text(json.dumps(report))
    assert cli.main(submit) == 2
    report["evidence"]["motion"] = "00:12 overlapping scenes"
    report.update(status="changes_requested", findings=["Separate outgoing and incoming scenes"])
    response.write_text(json.dumps(report))
    assert cli.main(submit) == 2
    assert json.loads(receipt.read_text())["status"] == "changes_requested"
    report.update(status="passed", findings=[])
    response.write_text(json.dumps(report))
    assert cli.main(submit) == 2
    prepare(tmp_path)
    assert cli.main(submit) == 2
    report.update(round=json.loads(receipt.read_text())["round"], reviewer="child-2")
    report["evidence"]["motion"] = "00:12 outgoing title clears before groups"
    response.write_text(json.dumps(report))
    assert cli.main(submit) == 0
    assert cli.main(command) == 0
    (tmp_path / name).write_text("changed")
    assert cli.main(command) == 2


def test_installed_loop(tmp_path: Path) -> None:
    assert cli.main(["skill", "install", "codex", "--dest", str(tmp_path)]) == 0
    text = (tmp_path / "AGENTS.md").read_text()
    assert "prc audit" in text and "fresh independent reviewer" in text
    assert text.index("prc audit") < text.index("## 9.")


def test_reviewer_cannot_repeat(tmp_path: Path) -> None:
    for name in ("map.json", "board.json", "video.mp4", "page.html", "infographic.png"):
        (tmp_path / name).write_text(name)
    prepare(tmp_path)
    response = tmp_path / "response.json"
    submit = ["audit", str(tmp_path), "--submit", str(response), "--author", "writer"]
    for expected in [0, 2]:
        report = json.loads((tmp_path / "review.json").read_text())
        report.update(
            status="passed",
            reviewer="reader",
            evidence={
                "claims": "cart.py:12 applies discount",
                "omissions": "tax unchanged",
                "links": "cart.py pinned hunk",
                "motion": "00:12 fade clears",
                "graphics": "labels fit",
            },
        )
        response.write_text(json.dumps(report))
        assert cli.main(submit) == expected
        prepare(tmp_path)
