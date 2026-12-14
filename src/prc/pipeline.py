"""Controller orchestration: acquire, analyze, present, publish, reconcile, record."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import shutil
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from prc.brief import Brief, build_brief
from prc.capture import Clock, capture_bundle
from prc.changemap import ChangeMap, build_change_map
from prc.controller import ModelSuite, analyze, semantic_artifact_id
from prc.explainer import render as explain_render
from prc.explainer.check import verify_board
from prc.explainer.evidence import load_beside
from prc.explainer.page import render_page as render_explain_page
from prc.explainer.review import review
from prc.explainer.themes import DEFAULT_LOOK
from prc.explainer.timing import estimate as estimate_seconds
from prc.explainer.timing import predict as predict_seconds
from prc.explainer.voice import Backend
from prc.explainer.voice import select as select_voice
from prc.freshness import FreshnessReport, StoredBasis, reconcile
from prc.gitutil import GitError, list_paths, read_blob
from prc.identity import PublicationKey, SemanticArtifactId, content_id, sha256_hex, to_jsonable
from prc.model import PrRef
from prc.presentation import infographic, review_graphic
from prc.presentation.build import build_document
from prc.presentation.check import (
    check_document,
    check_entry,
    check_html,
    check_svg,
)
from prc.presentation.comment import render_comment as render_pr_comment
from prc.presentation.render_brief import render_brief
from prc.presentation.render_entry import render_entry
from prc.presentation.render_html import render_html
from prc.presentation.render_svg import render_flow, render_infographic
from prc.presentation.versions import PRESENTATION_POLICY_VERSION, RENDERER_VERSIONS
from prc.semantics import ValidatedSemanticArtifact
from prc.snapshot import Acquisition, build_snapshot
from prc.source import PullRequestSource
from prc.store import Store
from prc.verification import EligibilityPolicy

ENTRY_LINK = "index.html"


@dataclass(frozen=True, slots=True)
class RenderedView:
    view_id: str
    files: dict[str, bytes]
    hashes: dict[str, str]


@dataclass(frozen=True, slots=True)
class ReviewResult:
    snapshot_id: str
    semantic_id: str
    view_id: str
    won_canonicalization: bool
    consistency: str
    gap_count: int
    out_dir: Path
    files: tuple[str, ...]


def render_view(
    acquisition: Acquisition, artifact: ValidatedSemanticArtifact, semantic_id: SemanticArtifactId
) -> RenderedView:
    doc = build_document(acquisition, artifact, semantic_id)
    check_document(doc, artifact)
    infographic_svg = render_infographic(doc.infographic)
    flow_svg = render_flow(doc.infographic)
    markup = render_html(doc, infographic_svg, flow_svg, ENTRY_LINK)
    entry = render_entry(doc, ENTRY_LINK)

    for svg in (infographic_svg, flow_svg):
        if svg is not None:
            check_svg(svg)

    check_html(markup)
    check_entry(entry, ENTRY_LINK)
    files = {
        "index.html": markup.encode(),
        "infographic.svg": infographic_svg.encode(),
        "entry.md": entry.encode(),
    }

    if flow_svg is not None:
        files["flow.svg"] = flow_svg.encode()

    hashes = {name: sha256_hex(data) for name, data in sorted(files.items())}
    view_id = content_id(
        "published-view",
        {
            "semantic": semantic_id,
            "presentation_policy": PRESENTATION_POLICY_VERSION,
            "renderers": RENDERER_VERSIONS,
            "artifacts": hashes,
        },
    )

    return RenderedView(view_id, files, hashes)


def run_review(
    source: PullRequestSource,
    ref: PrRef,
    store: Store,
    suite: ModelSuite,
    clock: Clock,
    policy: EligibilityPolicy,
    out_root: Path,
) -> ReviewResult:
    bundle = capture_bundle(source, ref, clock)
    acquisition = build_snapshot(
        bundle, source.label, source.live_verified, source.repo_path(ref), policy
    )
    snapshot = acquisition.snapshot
    artifact = analyze(acquisition, suite)
    semantic_id = semantic_artifact_id(artifact)
    view = render_view(acquisition, artifact, semantic_id)
    key = PublicationKey(
        content_id(
            "publication",
            [snapshot.snapshot_id, snapshot.comprehension_version, snapshot.validation_version],
        )
    )
    supporting = {record_id: text.encode() for record_id, text in acquisition.records.items()}
    canonical_id, view_id, won = store.publish(
        pr_key=ref.key,
        snapshot_id=snapshot.snapshot_id,
        snapshot_body=snapshot,
        publication_key=key,
        semantic_id=semantic_id,
        semantic_body=artifact,
        view_id=view.view_id,
        files=view.files,
        supporting=supporting,
    )
    files = store.view_files(view_id)
    semantic = store.canonical_semantic(key)
    extras = {
        "snapshot.json": store.snapshot_body(snapshot.snapshot_id),
        "manifest.json": to_jsonable(acquisition.manifest),
        "semantic.json": semantic,
        "view.json": {
            "snapshot_id": snapshot.snapshot_id,
            "semantic_id": canonical_id,
            "view_id": view_id,
            "artifact_hashes": {name: sha256_hex(data) for name, data in sorted(files.items())},
            "source": {"label": source.label, "live_verified": source.live_verified},
        },
    }
    out_dir = _write_bundle(out_root, view_id, files, extras)

    return ReviewResult(
        snapshot.snapshot_id,
        canonical_id,
        view_id,
        won,
        snapshot.consistency,
        len(semantic["gaps"]),
        out_dir,
        tuple(sorted({*files, *extras})),
    )


@dataclass(frozen=True, slots=True)
class BriefResult:
    snapshot_id: str
    brief: Brief
    path: Path


def _acquire_brief(
    source: PullRequestSource, ref: PrRef, clock: Clock, policy: EligibilityPolicy
) -> tuple[Acquisition, Path, Brief]:
    from prc.source import SourceError

    bundle = capture_bundle(source, ref, clock)
    if bundle.consistency != "stable":
        raise SourceError(bundle.gaps[-1])
    repo = source.repo_path(ref)
    acquisition = build_snapshot(bundle, source.label, source.live_verified, repo, policy)
    comparison = acquisition.snapshot.comparison
    known = frozenset(list_paths(repo, comparison.merge_base_sha)) | frozenset(
        list_paths(repo, comparison.head_sha)
    )

    return acquisition, repo, build_brief(acquisition, known)


def run_brief(
    source: PullRequestSource,
    ref: PrRef,
    clock: Clock,
    policy: EligibilityPolicy,
    out_root: Path,
) -> BriefResult:
    acquisition, _, brief = _acquire_brief(source, ref, clock, policy)
    snapshot_id = acquisition.snapshot.snapshot_id
    out_dir = _write_bundle(
        out_root,
        snapshot_id,
        {"brief.md": render_brief(brief).encode()},
        {"brief.json": to_jsonable(brief)},
        replace=True,
    )

    return BriefResult(snapshot_id, brief, out_dir / "brief.md")


@dataclass(frozen=True, slots=True)
class MapResult:
    snapshot_id: str
    map: ChangeMap
    json: Path


def run_map(
    source: PullRequestSource,
    ref: PrRef,
    clock: Clock,
    policy: EligibilityPolicy,
    out_root: Path,
) -> MapResult:
    acquisition, repo, brief = _acquire_brief(source, ref, clock, policy)
    url = f"https://github.com/{ref.owner}/{ref.repo}/pull/{ref.number}"
    change_map = dataclasses.replace(
        build_change_map(acquisition, repo, brief), url=url if source.live_verified else None
    )
    snapshot_id = acquisition.snapshot.snapshot_id
    out_dir = _write_bundle(
        out_root,
        snapshot_id,
        {},
        {"map.json": to_jsonable(change_map)},
        replace=True,
    )

    return MapResult(snapshot_id, change_map, out_dir / "map.json")


def _write_bundle(
    out_root: Path,
    view_id: str,
    files: dict[str, bytes],
    extras: dict[str, object],
    replace: bool = False,
) -> Path:
    out_dir = out_root / view_id.rsplit(":", 1)[-1][:16]

    if out_dir.exists() and not replace:
        return out_dir

    out_root.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=out_root))

    for name, data in files.items():
        (staging / name).write_bytes(data)

    for name, body in extras.items():
        (staging / name).write_text(json.dumps(body, indent=2, sort_keys=True, ensure_ascii=False))

    if replace:
        shutil.rmtree(out_dir, ignore_errors=True)

    try:
        staging.rename(out_dir)
    except OSError:
        shutil.rmtree(staging)

    return out_dir


def run_status(
    source: PullRequestSource,
    ref: PrRef,
    store: Store,
    policy: EligibilityPolicy,
    clock: Clock,
) -> tuple[str, str, FreshnessReport]:
    current = store.current(ref.key)

    if current is None:
        raise LookupError(f"no review recorded for {ref.key}")

    snapshot_id, view_id = current
    body = store.snapshot_body(snapshot_id)
    stored = StoredBasis(
        str(body["basis_id"]),
        {str(name): str(digest) for name, digest in body["basis_components"]},  # type: ignore[attr-defined]
    )

    return snapshot_id, view_id, reconcile(source, ref, stored, policy, clock)


def run_decide(
    source: PullRequestSource,
    ref: PrRef,
    store: Store,
    policy: EligibilityPolicy,
    clock: Clock,
    *,
    expected_snapshot_id: str,
    expected_view_id: str,
    reviewer: str,
    decision: str,
    confidence: int | None,
    note: str,
) -> tuple[int, FreshnessReport]:
    """Reconcile the full basis at the write boundary, then CAS-record the human decision."""

    _, _, report = run_status(source, ref, store, policy, clock)
    decision_id = store.record_decision(
        pr_key=ref.key,
        expected_snapshot_id=expected_snapshot_id,
        expected_view_id=expected_view_id,
        reviewer=reviewer,
        decision=decision,
        confidence=confidence,
        note=note,
        freshness=report,
    )

    return decision_id, report


class InfographicMissingError(RuntimeError):
    """No gated infographic was published for a board build."""


class ExplainCheckError(RuntimeError):
    """A board that failed the checker, one line per error."""


@dataclass(frozen=True, slots=True)
class ExplainResult:
    out_dir: Path
    map_json: Path
    board_json: Path | None
    video: Path | None
    page_html: Path | None
    comment_md: Path
    run_json: Path
    duration: float
    estimate: float
    check_passed: bool
    infographic: Path | None = None


def _live_map_dict(
    source: PullRequestSource, ref: PrRef, clock: Clock, policy: EligibilityPolicy
) -> tuple[dict[str, object], ChangeMap, Path]:
    acquisition, repo, brief = _acquire_brief(source, ref, clock, policy)
    url = f"https://github.com/{ref.owner}/{ref.repo}/pull/{ref.number}"
    change_map = dataclasses.replace(
        build_change_map(acquisition, repo, brief), url=url if source.live_verified else None
    )

    return to_jsonable(change_map), change_map, repo


def explain_slug(ref: PrRef, head_sha: str) -> str:
    """One output folder per head: files from an older head never mix with a newer one."""
    return f"{ref.owner}-{ref.repo}-{ref.number}-{head_sha[:12]}"


def _change_map_from_stored(stored: dict[str, object]) -> ChangeMap:
    """Rebuild render inputs from a stored map.json. No network, no acquisition."""
    from typing import Any, cast

    from prc.brief import Brief, Check, FileChange, Mismatch
    from prc.changemap import ChangeMap, DiffLine, Edge, FileNode, Hunk, Step, Symbol

    raw_brief = cast(dict[str, Any], stored["brief"])
    from prc.brief import Delta, calls_external, is_shipped_code, kind_of, pointers_of, reason_of

    raw_files_for_brief = cast(list[Any], stored["files"])
    captured_files = {f["path"]: f for f in raw_brief["files"]}
    deltas: dict[str, Delta] = {}
    brief_files = []
    for f in raw_files_for_brief:
        diff_text = "\n".join(
            f"+{ln['text']}" for h in f["hunks"] for ln in h["lines"] if ln["op"] == "+"
        )
        captured = captured_files.get(f["path"], {})
        sensitive = reason_of(f["path"]) or (
            "external calls"
            if is_shipped_code(f["path"])
            and (calls_external(diff_text, "") or captured.get("sensitive") == "external calls")
            else None
        )
        delta = Delta(f["path"], f["kind"] == "opaque", f["added"], f["removed"], diff_text, "")
        deltas[f["path"]] = delta
        brief_files.append(
            FileChange(
                f["path"],
                kind_of(delta),
                f["added"],
                f["removed"],
                bool(captured.get("named", False)),
                sensitive,
            )
        )
    brief = Brief(
        pr=str(raw_brief["pr"]),
        title=str(raw_brief["title"]),
        head_sha=str(raw_brief["head_sha"]),
        files=tuple(brief_files),
        checks=tuple(Check(**c) for c in raw_brief["checks"]),
        mismatches=tuple(Mismatch(**mm) for mm in raw_brief["mismatches"]),
        look_first=pointers_of(tuple(brief_files), deltas),
    )

    def hunks(raw: Any) -> Any:
        return tuple(
            Hunk(h["old_start"], h["new_start"], tuple(DiffLine(**ln) for ln in h["lines"]))
            for h in raw
        )

    raw_files = cast(list[Any], stored["files"])
    brief_by_path = {f.path: f for f in brief.files}
    files = tuple(
        FileNode(
            f["path"],
            brief_by_path[f["path"]].kind,
            f["status"],
            f["language"],
            brief_by_path[f["path"]].sensitive,
            f["added"],
            f["removed"],
            hunks(f["hunks"]),
            tuple(f["symbols"]),
        )
        for f in raw_files
    )
    raw_symbols = cast(list[Any], stored["symbols"])
    symbols = tuple(
        Symbol(
            s["id"],
            s["path"],
            s["qualname"],
            s["kind"],
            s["status"],
            tuple(s["span"]) if s["span"] else None,
            tuple(s["base_span"]) if s["base_span"] else None,
            s["added"],
            s["removed"],
            hunks(s["hunks"]),
            s["call_sites"],
        )
        for s in raw_symbols
    )
    raw_edges = cast(list[Any], stored["edges"])
    edges = tuple(Edge(**e) for e in raw_edges)
    raw_tour = cast(list[Any], stored["tour"])
    tour = tuple(Step(s["kind"], tuple(s["focus"]), s["via"]) for s in raw_tour)
    return ChangeMap(
        pr=str(stored["pr"]),
        oversized_tests_added=int(cast(Any, stored.get("oversized_tests_added", 0))),
        url=cast(Any, stored.get("url")),
        title=str(stored["title"]),
        author=str(stored["author"]),
        base_sha=str(stored["base_sha"]),
        head_sha=str(stored["head_sha"]),
        brief=brief,
        files=files,
        symbols=symbols,
        edges=edges,
        tour=tour,
    )


def load_map_dict(
    source: PullRequestSource,
    ref: PrRef,
    clock: Clock,
    policy: EligibilityPolicy,
    map_path: Path | None = None,
) -> tuple[dict[str, object], dict[str, object], ChangeMap, Path]:
    """The map a board reads: the stored one when given, else live."""
    if map_path is not None:
        stored = json.loads(map_path.read_text())
        change_map = _change_map_from_stored(stored)
        repo = Path(f"prototypes/mdp/store/git-cache/{ref.owner}__{ref.repo}__{ref.number}.git")
        reconciled = to_jsonable(change_map)
        return reconciled, reconciled, change_map, repo
    live_dict, change_map, repo = _live_map_dict(source, ref, clock, policy)
    return live_dict, live_dict, change_map, repo


def _publish_explain(work: Path, out: Path, *, failed_gate: bool = False) -> Path:
    lock = out.parent / f".{out.name}.lock"
    lock.mkdir()
    backup: Path | None = None
    committed = False
    try:
        if out.is_symlink() or (out.exists() and not out.is_dir()):
            raise RuntimeError(f"Explain output must be a real directory: {out}")
        if failed_gate and out.exists():
            evidence = Path(tempfile.mkdtemp(prefix=f"{out.name}-failed-", dir=out.parent))
            try:
                record = work / "run.json"
                run = json.loads(record.read_text())
                for key in ("page", "comment"):
                    if run[key] is not None:
                        run[key] = str(evidence / Path(run[key]).name)
                record.write_text(json.dumps(run, indent=2, sort_keys=True))
                work.rename(evidence)
            except (OSError, ValueError):
                evidence.rmdir()
                raise
            return evidence
        from prc.explainer.independent import FILES, prepare

        if not failed_gate and all((work / name).is_file() for name in FILES):
            prepare(work, out)
        backup = Path(tempfile.mkdtemp(prefix=".explain-backup-", dir=out.parent))
        previous = backup / "previous"
        if out.exists():
            out.rename(previous)
        try:
            work.rename(out)
            committed = True
        except OSError:
            if previous.exists():
                try:
                    previous.rename(out)
                except OSError as error:
                    raise RuntimeError(
                        f"Cannot restore explain output; recover {previous}"
                    ) from error
            raise
    finally:
        if backup is not None and (committed or not (backup / "previous").exists()):
            try:
                shutil.rmtree(backup)
            except OSError as error:
                print(f"warning: backup cleanup failed at {backup}: {error}", file=sys.stderr)
        try:
            lock.rmdir()
        except OSError as error:
            print(f"warning: lock cleanup failed at {lock}: {error}", file=sys.stderr)
    return out


def _artifact_receipt(path: Path) -> dict[str, object]:
    """Filename receipt for run.json: byte count and sha256 of the staged file."""
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return {"bytes": size, "sha256": digest.hexdigest()}


def run_explain(
    source: PullRequestSource,
    ref: PrRef,
    clock: Clock,
    policy: EligibilityPolicy,
    out_root: Path,
    board_path: Path | None = None,
    map_path: Path | None = None,
    voice: str = "auto",
    git_dir: str | None = None,
    infographics: Sequence[Path] = (),
    look_name: str = DEFAULT_LOOK,
    local_infographic: bool = False,
) -> ExplainResult:
    used, live_dict, change_map, repo = load_map_dict(source, ref, clock, policy, map_path)
    map_source = "stored" if map_path is not None else "live"
    stored_head = used["head_sha"]

    backend: Backend = select_voice(voice)
    slug = explain_slug(ref, str(used["head_sha"]))
    out_dir = out_root / slug
    out_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".explain-", dir=out_root) as staging:
        work = Path(staging) / slug
        work.mkdir()
        rebuilt = to_jsonable(change_map)
        (work / "map.json").write_text(json.dumps(rebuilt, indent=2, sort_keys=True))

        check_passed, board_out, video, page_out, duration, estimate, predicted, warnings = (
            False,
            None,
            None,
            None,
            0.0,
            0.0,
            0.0,
            [],
        )
        check_detail: dict[str, object] = {"passed": False, "board": None}
        board: dict[str, Any] | None = None
        if board_path is not None:
            board = json.loads(board_path.read_text())
            evidence = load_beside(map_path)
            try:
                facts = verify_board(board, used, evidence)
            except SystemExit as error:
                raise ExplainCheckError(str(error)) from error
            check_passed = True
            check_detail = {
                "passed": True,
                "receipts": facts["receipts"],
                "covered": facts["covered"],
                "changed": facts["changed"],
                "tests_added": facts["tests_added"],
            }
        sources: dict[str, str] = {}
        directory = Path(git_dir) if git_dir is not None else repo
        for file in rebuilt.get("files", []):
            if file["path"].endswith((".go", ".py")) and file["status"] != "deleted":
                try:
                    sources[file["path"]] = read_blob(
                        directory, f"{stored_head}:{file['path']}"
                    ).decode("utf-8")
                    if file["path"].endswith(".py") and file["status"] != "added":
                        sources["base:" + file["path"]] = read_blob(
                            directory, f"{rebuilt['base_sha']}:{file['path']}"
                        ).decode("utf-8")
                except (GitError, OSError, UnicodeDecodeError):
                    continue
        try:
            if local_infographic:
                if board is None or infographics:
                    raise ExplainCheckError("Local infographic needs a board and no other PNG")
                info_brief = review_graphic.brief(used, board, review(board, used, directory))
            else:
                info_brief = infographic.infobrief(rebuilt, rebuilt.get("brief"), board, sources)
        except ValueError as error:
            raise ExplainCheckError(f"infographic: {error}") from error
        if board is not None:
            estimate = estimate_seconds(board)
            rendered = explain_render.render(
                board,
                used,
                facts,
                work,
                backend,
                git_dir if git_dir is not None else (str(repo) if repo.exists() else None),
                evidence_dir=map_path.parent
                if evidence is not None and map_path is not None
                else None,
                look_name=look_name,
            )
            board_out = out_dir / "board.json"
            (work / "board.json").write_text(json.dumps(board, indent=2, sort_keys=True))
            duration, warnings = rendered.duration, rendered.layout_warnings
            video = out_dir / "video.mp4"
            predicted = predict_seconds(board, backend)
        info_dir = work / "infographic"
        info_dir.mkdir(parents=True, exist_ok=True)
        if local_infographic:
            if duration > 120:
                raise ExplainCheckError("Shorten the local review to 120 seconds or less")
            local = info_dir / "local.png"
            review_graphic.draw(info_brief, local)
            infographics = [local]
        infographic.write_brief_json(info_brief, info_dir / "brief.json")
        records: list[dict[str, object]] = []
        published_path: Path | None = None
        published_sha: str | None = None
        graphic_bytes: bytes | None = None
        for n, cand in enumerate(infographics):
            raw = infographic.read_png(cand)
            snapshot = info_dir / f"candidate-{n + 1:02d}.png"
            snapshot.write_bytes(raw)
            verdict = infographic.gate(snapshot, info_brief)
            sha = sha256_hex(raw)
            records.append(
                {
                    "bytes": len(raw),
                    "constants": verdict.detail.get("constants"),
                    "invented": [[tok, conf] for tok, conf in verdict.invented],
                    "missing": [[line, list(toks)] for line, toks in verdict.missing],
                    "modes": verdict.detail.get("modes"),
                    "failed_modes": verdict.detail.get("failed_modes"),
                    "name": cand.name,
                    "relations": verdict.detail.get("relations"),
                    "sha256": sha,
                    "tesseract": verdict.detail.get("tesseract"),
                    "verdict": verdict.verdict,
                }
            )
            if published_path is None and verdict.verdict == "pass":
                (work / "infographic.png").write_bytes(raw)
                published_path = out_dir / "infographic.png"
                published_sha = sha
                graphic_bytes = raw
        (info_dir / "check.json").write_text(json.dumps(records, indent=2, sort_keys=True))
        if infographics:
            info_status = "passed" if published_path is not None else "failed"
        else:
            info_status = "missing"
        if board is not None:
            render_explain_page(
                board,
                used,
                work,
                duration,
                has_video=True,
                infographic=graphic_bytes,
                git_dir=git_dir if git_dir is not None else (str(repo) if repo.exists() else None),
                look_name=look_name,
            )
            page_out = out_dir / "page.html"

        comment_md = out_dir / "comment.md"
        (work / "comment.md").write_text(
            render_pr_comment(
                rebuilt,
                rebuilt.get("brief"),
                board,
                infographic=published_path is not None,
                disclosure=review_graphic.DISCLOSURE
                if local_infographic
                else infographic.DISCLOSURE,
            )
        )

        artifacts = {
            name: _artifact_receipt(work / name) if (work / name).is_file() else None
            for name in ("board.json", "video.mp4", "page.html", "infographic.png")
        }
        run = {
            "source": source.label,
            "pr": used["pr"],
            "live_head_sha": live_dict["head_sha"] if map_path is None else None,
            "stored_head_sha": stored_head,
            "map_source": map_source,
            "board": str(board_path) if board_path else None,
            "check": check_detail,
            "check_passed": check_passed,
            "voice": backend.name,
            "look": look_name,
            "estimate_seconds": round(estimate, 2),
            "predicted_seconds": round(predicted, 2),
            "duration": round(duration, 2),
            "duration_seconds": round(duration, 2),
            "fps": explain_render.FPS,
            "page": str(page_out) if page_out else None,
            "comment": str(comment_md),
            "artifacts": artifacts,
            "infographic": {
                "status": info_status,
                "verdict": (
                    "pass" if published_path is not None else ("fail" if infographics else None)
                ),
                "published_sha256": published_sha,
                "attempts": [
                    {key: record[key] for key in ("name", "sha256", "verdict")}
                    for record in records
                ],
            },
            "layout_warnings": warnings,
        }
        run_json = out_dir / "run.json"
        (work / "run.json").write_text(json.dumps(run, indent=2, sort_keys=True))

        failed_gate = board is not None and published_path is None
        published_dir = _publish_explain(work, out_dir, failed_gate=failed_gate)

        if failed_gate:
            raise InfographicMissingError(
                "prc explain: no gated infographic published (status: " + info_status + "). "
                "Generate one candidate with the baoyu-infographic technical profile from "
                + str(published_dir / "infographic" / "brief.json")
                + " and re-run with --infographic <png>; evidence in "
                + str(published_dir / "infographic" / "check.json")
                + ". The build fails instead of publishing without a gated infographic."
            )

        return ExplainResult(
            out_dir,
            out_dir / "map.json",
            board_out,
            video,
            page_out,
            comment_md,
            run_json,
            duration,
            estimate,
            check_passed,
            infographic=published_path,
        )
