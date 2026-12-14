"""One independent verdict per published explainer."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal
from uuid import uuid4

FILES = ("map.json", "board.json", "video.mp4", "page.html", "infographic.png")
CHECKS = ("claims", "omissions", "links", "graphics", "motion")


def fingerprints(folder: Path) -> dict[str, str]:
    hashes = {}
    for name in FILES:
        with (folder / name).open("rb") as stream:
            hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return hashes


def read(path: Path) -> dict[str, object]:
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data


def prepare(folder: Path, previous: Path | None = None) -> None:
    old = previous or folder
    reviewers = []
    if (old / "review-request.json").is_file():
        request = read(old / "review-request.json")
        reviewers = list_of_strings(request.get("reviewers"))
    if (old / "review.json").is_file():
        reviewer = read(old / "review.json").get("reviewer")
        if isinstance(reviewer, str) and reviewer:
            reviewers.append(reviewer)
    if not all((folder / name).is_file() for name in FILES):
        if reviewers:
            (folder / "review-request.json").write_text(
                json.dumps({"reviewers": reviewers}, indent=2)
            )
        return
    binding = {"round": uuid4().hex, "sha256": fingerprints(folder)}
    (folder / "review-request.json").write_text(
        json.dumps(dict(binding, reviewers=reviewers), indent=2)
    )
    template = dict(
        binding, status="pending", reviewer="", findings=[], evidence=dict.fromkeys(CHECKS, "")
    )
    (folder / "review.json").write_text(json.dumps(template, indent=2))


def required(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing {field}")
    return value.strip()


def list_of_strings(value: object) -> list[str]:
    if not isinstance(value, list):
        raise ValueError("Expected a list of strings")
    return [required(item, "entry") for item in value]


@dataclass(frozen=True)
class Verdict:
    status: Literal["passed", "changes_requested"]
    reviewer: str
    author: str
    evidence: dict[str, str]
    findings: list[str]


CITATION = re.compile(r"(?<![\w./-])([^\s:()\[\],]+?)(?::|#L)([1-9]\d*)\b")
TIME = re.compile(r"\b(?:\d+:[0-5]\d(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:s|seconds?))\b", re.I)
PLACEHOLDER = re.compile(
    r"\b(?:unchecked|unverified|todo|tbd|placeholder|skipped|not (?:checked|reviewed|verified|tested)|looks good|n/a)\b",
    re.I,
)


def validate_pass(folder: Path, checks: dict[str, str]) -> None:
    for key, value in checks.items():
        observation = CITATION.sub("", TIME.sub("", value))
        if PLACEHOLDER.search(value) or len(re.findall(r"[^\W\d_]+", observation)) < 3:
            raise ValueError(f"Record a specific observation for {key}")
    if not TIME.search(checks["motion"]):
        raise ValueError("Cite video time in motion")
    change_map = json.loads((folder / "map.json").read_text())
    changed = {
        (file["path"], line["new"] if line["op"] == "+" else line["old"])
        for file in change_map["files"]
        for hunk in file["hunks"]
        for line in hunk["lines"]
        if line["op"] in ("+", "-")
    }
    citations = CITATION.findall(TIME.sub("", checks["claims"]))
    if not citations or any((path, int(number)) not in changed for path, number in citations):
        raise ValueError("Cite changed file:line from map.json in claims")


def audit(folder: Path, submit: Path | None, author: str | None) -> Verdict:
    request = read(folder / "review-request.json")
    receipt = folder / "review.json"
    current = read(receipt)
    if submit and current.get("status") != "pending":
        raise ValueError("Review closed. Rerender before another submission.")
    report = read(submit) if submit else current
    round_id = required(request.get("round"), "round")
    hashes = fingerprints(folder)
    if (
        request.get("sha256") != hashes
        or report.get("sha256") != hashes
        or report.get("round") != round_id
    ):
        raise ValueError("Stale review. Rerender and request a new review.")
    status = report.get("status")
    if status != "passed" and status != "changes_requested":
        raise ValueError("Independent review pending or invalid")
    writer = required(author if submit else current.get("author"), "author")
    reviewer = required(report.get("reviewer"), "reviewer")
    previous = list_of_strings(request.get("reviewers"))
    if reviewer.casefold() in {name.casefold() for name in [writer, *previous]}:
        raise ValueError("A fresh independent reviewer is required")
    evidence = report.get("evidence")
    if not isinstance(evidence, dict) or set(evidence) != set(CHECKS):
        raise ValueError(f"Expected evidence for {', '.join(CHECKS)}")
    if not all(isinstance(value, str) for value in evidence.values()):
        raise ValueError("Expected text for each evidence field")
    checks = {key: evidence[key].strip() for key in CHECKS}
    if status == "passed":
        validate_pass(folder, checks)
    findings = list_of_strings(report.get("findings"))
    if bool(findings) != (status == "changes_requested"):
        raise ValueError("Request changes for all unresolved findings")
    verdict = Verdict(status, reviewer, writer, checks, findings)
    if submit:
        staged = folder / f".review-{uuid4().hex}"
        staged.write_text(
            json.dumps(dict(asdict(verdict), round=round_id, sha256=hashes), indent=2)
        )
        staged.replace(receipt)
    return verdict
