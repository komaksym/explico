import json
from pathlib import Path

import pytest

from explico import cli
from explico.explainer.independent import FILES, prepare
from explico.pipeline import _publish_explain


def render(folder: Path) -> None:
    for name in FILES:
        (folder / name).write_text(name)
    lines = [{"new": 12, "old": None, "op": "+"}, {"new": 13, "old": 13, "op": " "}]
    (folder / "map.json").write_text(
        json.dumps({"files": [{"path": "cart.py", "hunks": [{"lines": lines}]}]})
    )


@pytest.mark.parametrize(
    "name", ["map.json", "board.json", "video.mp4", "page.html", "infographic.png"]
)
def test_review_round(tmp_path: Path, name: str) -> None:
    render(tmp_path)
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
            "claims": "cart.py:12 applies discount before tax",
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
    assert "explico audit" in text and "fresh independent reviewer" in text
    assert text.index("explico audit") < text.index("## 9.")


def test_reviewer_cannot_repeat(tmp_path: Path) -> None:
    render(tmp_path)
    prepare(tmp_path)
    response = tmp_path / "response.json"
    submit = ["audit", str(tmp_path), "--submit", str(response), "--author", "writer"]
    for expected in [0, 2]:
        report = json.loads((tmp_path / "review.json").read_text())
        report.update(
            status="passed",
            reviewer="reader",
            evidence={
                "claims": "cart.py:12 applies discount before tax",
                "omissions": "Tax calculation remains unchanged",
                "links": "cart.py pinned hunk",
                "motion": "00:12 title fade clears",
                "graphics": "Checkout labels fit inside boxes",
            },
        )
        response.write_text(json.dumps(report))
        assert cli.main(submit) == expected
        for complete in (False, False, True):
            work = tmp_path.parent / "stage"
            work.mkdir()
            render(work)
            if not complete:
                (work / "video.mp4").unlink()
            _publish_explain(work, tmp_path)
            if not complete:
                assert not (tmp_path / "review.json").exists()
            assert json.loads((tmp_path / "review-request.json").read_text())["reviewers"] == [
                "reader"
            ]


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("claims", "00:12 applies discount before tax"),
        ("claims", "other/cart.py:12 applies discount before tax"),
        ("claims", "cart.py:13 applies discount before tax"),
        ("claims", "cart.py:12 unchecked"),
        ("motion", "Title clears before groups enter"),
        ("motion", "00:02"),
        ("links", "not checked"),
        ("graphics", "looks good"),
        ("omissions", "unchecked"),
    ],
)
def test_bad_pass_does_not_close_round(tmp_path: Path, field: str, bad: str) -> None:
    render(tmp_path)
    prepare(tmp_path)
    response = tmp_path / "response.json"
    submit = ["audit", str(tmp_path), "--submit", str(response), "--author", "writer"]
    receipt = tmp_path / "review.json"
    report = json.loads(receipt.read_text())
    report.update(
        status="passed",
        reviewer="reader",
        evidence={
            "claims": "cart.py:12 applies discount before tax",
            "omissions": "Tax calculation remains unchanged",
            "links": "Cart link opens pinned hunk",
            "graphics": "Checkout labels fit inside boxes",
            "motion": "00:12 title fade clears",
        },
    )
    report["evidence"][field] = bad
    response.write_text(json.dumps(report))
    assert cli.main(submit) == 2
    assert json.loads(receipt.read_text())["status"] == "pending"
    report.update(
        status="changes_requested", findings=[f"Recheck {field} against the rendered checkout"]
    )
    report["evidence"][field] = ""
    response.write_text(json.dumps(report))
    assert cli.main(submit) == 2
    assert json.loads(receipt.read_text())["status"] == "changes_requested"
