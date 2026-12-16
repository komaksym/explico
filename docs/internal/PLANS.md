# PR #10 review fixes, 2026-11-28

## Summary

Validate each P1 and P2 report against the reviewed revision. Fix confirmed
bugs and misleading evidence in separate worktrees, then verify the combined
changes and ask the reviewers to check the new head.

- [ ] Fix explanation publication, image validation, narration, and acquisition.
- [ ] Fix study input handling, process lifecycle, and verification gaps.
- [ ] Reconcile reviewer findings in documentation, fixtures, and test coverage.
- [ ] Run release verification, push the existing PR, and check the new reviews.

## Follow-up on release and retry failures

- [x] Run the release command with a cold online cache, a warm offline cache,
  and a cold offline cache. Keep one behavior test for each mode.
- [x] Separate direct child cleanup from ownership checks on an existing hub.
  Reproduce startup and cleanup failures before testing the change in Chromium.
- [x] Detect intervening writes even when a second tab restores the old value.
  Reproduce the lost-response sequence in Chromium and check disjoint edits.
- [ ] Run the release verifier and request independent review of the pushed SHA.

# Pull request reconciliation, 2026-11-27

## Summary

Keep the existing merge rules. Restore patch coverage on the trust branch
before bringing the later explainer and System View changes onto that base.

- [ ] Reconcile the trust branch with main. Verify its tests, wheel, browser
  smoke checks, and coverage report before checking the new PR head.
- [ ] Reapply the explainer changes after the original trust split. Run the
  installed CLI through System View before promoting the resulting stack.

# Study v3: three Explico artifacts and a study on the operator's own PRs, 2026-10-14

## Summary

The first v2 reading showed four product defects and one study defect. The walkthrough repeats GitHub's header and once said 5/5 CI where GitHub showed 4/5. The interactive map copies PR Lens, which is the baseline aid. No study build attempted an infographic (run.json: status missing, attempts []), yet the aid still published. The HTML page only replays the video. The questions asked for line-level code detail in unfamiliar repos and languages.
v3 ships Explico as three artifacts made from one storyboard: the infographic (high level: what changed in the system and why), the narrated video, and a clickable page that steps through the same scenes and opens each file and hunk. The walkthrough and map are removed. A build without a gated infographic fails.
The study uses the operator's own repos (komaksym), Python only, agent PRs from the last month. The operator reports no PR reading in the last month. Project familiarity can still differ; each reading records prior exposure. Pairs come from one repo with similar size; a coin picks the Explico side. Questions ask what the agent actually did, what could break, and whether to merge. Answer keys cite the pinned source and original diff. The v2 study is archived with its data.
No push, PR or publication without explicit approval (D21).

- [x] A1. Remove the walkthrough, the map and the card from Explico output, docs and skill (worker A; study-aid kit changes belong to worker B). Done in 44dff6c and 1e42273: `explico map` deleted; `map.html`, `doc.html`, `card.html` and `card.png` no longer written; the comment and infographic brief carry no file-count or CI summary; `PRODUCT_OUTPUTS` is video.mp4, page.html, infographic.png. Release and eval checks follow in 329c67e.
- [x] A2. One storyboard drives the video and the clickable page. Done in ae9f77e: `explainer/page.py` renders `page.html` from the video's board and engine: a 16:9 dark stage with one scene at a time, Play/Pause on the video's own narration, Previous/Next, scene strip, arrow and space keys, auto-advance at scene end, code regions that open a hunk panel with the local diff and a PR files link (`#diff-<sha256(path)>R<line>`), a one-line collapsed Not covered summary, and the infographic one click away. Browser proof (d9040c0, `scripts/verify_page.py`, isolated headless agent-browser over local HTTP): PASS, 10 states, all screenshot hashes differ; play advanced narration 0.37 to 1.59 s; report and screenshots in `artifacts/v3-proof/` proof directory `browser/`.
- [x] A3. Infographic required: the build fails without a gated, published infographic (11a9309, `InfographicMissingError`). Proven on the v3 proof PR in `artifacts/v3-proof/`: rebuilt through `explico explain --voice kokoro --infographic <candidate>`, exit 0, the baoyu-infographic candidate passed the gate and is published byte-identical; the Parakeet listening gate passed on the rebuilt video with no lost names. Full suite 1002 passed, 0 skipped; ruff, format and mypy clean; `uv build` succeeds. Limit: the brief depends on git sources; with a git cache the brief gains docstring nodes and this candidate fails as invented.
- [x] B1. Candidate pool: komaksym Python agent PRs from the last month with genuine Lens comments at the pinned head; 3 pairs plus 1 practice pair, same repo, similar size.
- [x] B2. Frozen questions and answer keys, 3 per PR, review level, checked by a second model. GLM reviewed all 24 questions. Its one remaining anchor mismatch was fixed in b9f0709. Current captured original diffs match the candidate revisions.
- [x] A4. Bind high-level infographics to cited storyboard flow, including test-only changes. Two candidate designs and independent review fixes are recorded in .audit/study-v3-storyflow.md. Four endpoint/label defects now fail before drawing. Final normalization review passed all 14 regression cases.
- [x] B3. V2 is preserved with file hashes. Eight matching-revision Lens CI captures and Explico sets are built. Three scored pairs and one separate practice pair are sealed. Rebuilding the outro kept the original questions and assignment seeds. Hosted Lens interactive maps require separate sign-in; captured Lens CI diagrams work locally. GitHub comments and original PR visuals can expose other aids; these limits are disclosed in the seal.
- [ ] B4. Button-level end-to-end pass on a copy of the sealed study, supervised handoff of the live hub, browser screenshots.

Throughput checkpoint:
- Blocking first steps: A3 and B1 are independent; B3 waits for A1 to A3.
- Independent workstreams: worker A owns src/explico/presentation, src/explico/explainer, pipeline.py, evaluation/assets.py and the Explico skill; worker B owns study selection, questions, kit and session code and artifacts/paired-study.
- Shared mutable state: separate worktrees and branches; the parent merges A into B before B3.
- Smallest safe decomposition: A1, A2, A3 as one branch; B1, B2 first, then B3, B4 after the merge.

# Step 1b: Real infographics with a structure brief and a geometric gate, 2026-10-11

## Summary

The published step 1 infographics are stacks of text boxes. Baoyu drew real diagrams, but the OCR gate rejected them. Icon shapes read as letters ("Q", "J", "EN"), one of four reads saw "42" where the image says "12", and the page-level read order mixed wrapped lines from neighboring columns. My prompts then banned icons, arrows and columns, and SKILL.md told agents to "use simple panels".
This step gives the artist real structure to draw and makes the gate judge position-aware evidence.
Measured on the 10 existing candidates: pixel measures of "is this a diagram" (edge density, saturation, thin strokes, connected objects) did not separate text cards from diagrams. A connector between two named boxes did: text cards scored 0 to 0.03. So the diagram check tests arrows between related brief lines, which Explico knows from the code.
No push, PR or publication without explicit approval (D21).

- [x] M1. Structure brief. `infobrief` adds node lines and relations. Calls come from map.json edges added or removed by the PR (production source to target, plus a "N new tests" node). Go call-to-error mappings require the complete pinned head source, with comments and strings excluded. Changed Python docstring summaries parsed from complete pinned base/head files give a before/after pair explicitly labeled as documentation. Board text cannot create relationships. Chips shrink to make room inside MAX_WORDS. brief.json records relations and layout rules. Done: the Look rows go before the headline is cut, and a brief that mixes calls with other arrows uses the legend "Arrows into code names show new calls".
- [x] M2. Gate geometry. OcrWord keeps its box. Brief lines may be covered inside one spatial region (words grouped into text lines, text lines into stacked blocks), as well as in the page stream. An unknown token is a misread when most other reads see an allowed token at the same place. Unknown non-digit tokens of one or two characters need three reads at one place. Unplaced or digit tokens stay strict. Done: on the 10 old candidates the gate now passes the 8 that are drawn correctly and fails the 2 real misspellings ("pnc" for "explico", "onCComplete"). One letter alone on its line, or much taller than its neighbors, counts as an icon. Words every read sees at one place still fail. 3 of the 5 stored session images pass; the other 2 miss lines that no read finds.
- [x] M3. Diagram check. For each relation, Explico finds both line boxes and needs a continuous drawn line across the gap between them, with plain canvas on both sides. A brief with relations fails as "flat" when no relation is drawn. Thresholds are calibrated on rendered test images and on new candidates. Done: pixels come from ffmpeg. Ink is dark or strongly colored pixels outside confident words, with gaps up to about 8 px closed. A relation is drawn when one ink component touches both node boxes and either runs at least 1.5 text heights across the gap along the joining axis, or crosses the center segment twice. This proves visible connecting ink only. It does not prove arrow direction, arrowheads, or correct endpoints; a crossed-path reviewer probe passed. Human image inspection remains required. Calibration: 9 rendered scenes (straight, vertical, elbow, bare text pass; one panel, no arrow, flat panels, touching border, bordered rows fail), the shop diagram and its flat twin, and 19 real pairs from the old candidates all give the expected answer. Border bands measure 4 to 16 px; real connectors measure 108 px or more, or cross twice. Pairs that join only through a central picture do not count.
- [x] M4. Prompt rules and SKILL.md. Remove the "simple panels" fallback. Ask for nodes in separate boxes joined by straight arrows, icons allowed without letters or digits.
- [x] M5. Regenerate the three acceptance infographics with baoyu-infographic, gate them through explico explain, and view every candidate. Seven saved-prompt candidates were generated and viewed directly. The final installed wheel publishes librarysync-98 candidate-03, em-5756 candidate-02 and swarm-116 candidate-02 from acceptance/infographic-final-v3. Their exact phrase, numeric and connecting-ink checks pass. The librarysync before/after pair quotes documentation. Icons remain allowed globally; these candidates use labels and solid arrows. Arrow directions and endpoints were inspected directly.
- [x] M6. Rebuild the acceptance outputs and verify the current hub, walkthroughs, local comment previews and videos in a real browser with screenshots. run-RY6ccP verifies fb4d2c5: lint, format, typecheck, 989 tests with zero skips, wheel/sdist build and installed-wheel smoke passed. The package cache started empty; Chromium and Kokoro weights were reused. All three packets use that wheel, preserve their original revisions and pass infographic and calibrated Parakeet listening gates. Current output hashes match browser-check.json; acceptance/verification.json verifies Git lines, briefs, published image bytes and outputs. Agent-browser hub evidence is acceptance/hub-browser-fb4d2c5. Comments were previewed locally; nothing was posted to GitHub. See .audit/step1b-completion.md for scope and limits.

# Step 1: Kokoro voice, gated infographic and PR Lens map, 2026-10-10

## Summary

Make the acceptance explanations sound and look like the intended product before any study seal.
Kokoro narrates every video, and release checks fail without it.
Each PR gets one AI-drawn infographic. Explico writes its words, and an OCR gate decides whether it is published.
The map is rebuilt on the MIT PR Lens renderer. Explico keeps its player, drawer and hooks.
The three acceptance PRs are rebuilt, checked in a real browser and checked by listening to each video.
Design: .audit/step1-design.md. Push, PR, license, package name and publication stay unapproved.

- [x] S1. Voice lock and release gate. Commits 38174a4 and 972756e. Baseline 815 passed, 0 skipped, at 972756e.
- [x] S2. Design by architect arena and synthesis. Candidate 3 base with three grafts.
- [x] S3. Infographic step: brief, OCR gate, records, embedding, CLI flag and skill loop. The gate needed seven measured changes; see the reconciliation in .audit/step1-design.md.
- [x] S4. Map on PR Lens: converter, vendored bundle and lock, player and deletions. Integrated suite 816 passed, 0 skipped.
- [x] S5. Integrate. Run the full checks, deslop, no-comments and an independent review. Run verify-release.sh from an empty cache.
  - Final run-NYgULN at be2e7fa passed 855 tests with no skips, static checks, build and the installed-wheel browser/Kokoro smoke. The uv package cache started empty. Chromium and Kokoro weights were reused. The checkout matches 281 code and metadata paths. The archive matches 75 included inputs.
  - run-Mu5RiG at 458b4ae passed 853 tests before the independent reviewer found binary Tesseract output. Two CLI failures landed at 03d198a before the fix at be2e7fa. Both now produce tool records and keep the card.
  - [x] Close review defects with regression evidence. Require all OCR readings, remove foreign-word exemptions, check immutable PNG bytes, fit the brief budget, and size the inline image.
  - [x] Keep all changed files navigable, cap graphs without hangs, state graph omissions and failures, and verify bundle pins when vendoring and rendering.
  - Final-code.md confirms all 13 accepted defects. closure.md records the added binary-output correction and comment judgments. Early reviewers that hit HTTP 429 supplied no verdict. Replacement model review and comment passes are complete.
- [x] S6. Rebuild the three acceptance PRs with Kokoro, the new map and a gated infographic inline on the review page.
- [x] S7. Verify in a real browser with screenshots. Listen to each video: audio stream, transcript against the board narration and run.json voice.
  - [x] Actual browser rendering, drawer, tour, inline infographic, phone sizing and video playback for all three cases. All 41 local hub links passed.
  - [x] Visual inspection of 44 inventory images and 39 active-caption samples. Hash and pixel bindings match. Truncated card warnings, small embedded text and faint tertiary text are recorded.
  - [x] Actual audio streams, full transcripts and first-line waveform comparisons favor Kokoro. The source and installed wheel match be2e7fa.
  - [x] Machine listening replaces direct listening, per the user on 2026-10-11. S9 closed it: all three rebuilt videos pass the Parakeet gate, and Whisper base agrees. Evidence: acceptance/listening/results.md.
- [x] S8. Docs, decisions, trail and local commits. Human acceptance stays with the user. .audit/step1-requirement-audit.md keeps direct listening open.
- [x] S9. Spoken-text normalization with a pronunciation gate. Added to the goal by the user on 2026-10-11.
  - [x] Before Kokoro runs, Explico rewrites code tokens into speakable words. Examples: s2e3 becomes "S 2 E 3", ErrNotExist becomes "error not exist", next_episode.py becomes "next episode dot P Y", and camelCase and snake_case split into words. Captions keep the code. Commits 6736af2 and ea3d1da.
  - [x] `explico listen` transcribes the narration and checks that every code token is heard as many times as it is said. It writes listening.json with the engine, model and version.
  - [x] The gate checks itself on each run. Planted good and bad versions of the same tokens, in the same voice, must pass and fail.
  - [x] Use the best recognizer available. Parakeet through Muesli's muesli-cli comes first, at the user's preference. Whisper base is the fallback. Clips are resampled to 16 kHz mono for Parakeet (a864203).
  - [x] verify-release.sh fails when any code token is lost or the controls fail (012649e). Run artifacts/release/verify/run-Zi9CUJ passed from an empty cache: 878 tests, 0 skipped, Parakeet listening passed.
  - [x] Rebuild the three acceptance videos and pass the gate. The first rebuild lost find_next_episode ("fine next episode") and ReadComposeError ("red compose error"). dae9737 pauses after the first word of a code name and respells read as "reed"; the gate still expects the written words. run-Bkni85 at dae9737 passed verify-release.sh from an empty cache: 884 tests, 0 skipped. Its wheel rebuilt all three videos, and each passed `explico listen` with Parakeet (16 of 16 code-name mentions, controls passed). Whisper base also heard all 16.
  - [x] Update acceptance.md, index.html, listening/results.md and verification.json with the gate verdicts. agent-browser rechecked the hub, inline infographics, video playback, walkthroughs, map drawers and tours: acceptance/hub-browser-dae9737. Only audio and timings changed; map, card, comment and infographic files are byte-identical to the be2e7fa build.
  - Known limit: the E2E listening test skips without Muesli or openai-whisper, and the release run rejects skips. A release machine therefore needs Muesli (or openai-whisper) installed.

Done predicate. All tests pass with 0 skipped, and verify-release.sh passes from an empty cache.
Each acceptance PR shows a gated infographic or a recorded fallback, and the PR Lens map with a working drawer and tour.
Each acceptance PR has a Kokoro video whose narration matches its board. Automatic transcripts alone cannot prove that match.
The listening requirement is met when S9 passes on all three acceptance videos and in verify-release.sh. Met at dae9737.

# Trustworthy PR explanations, 2026-10-09

## Summary

Make facts consistent, coverage literal, rendering reliable and installation verifiable with an empty package cache.
Use the assessment's D1 to D17 as regression cases. Prepare three real PRs for the user's acceptance review.
The user is the only human reviewer. Outside reviewers are optional. Publication, license and package-name decisions stay separate.
Final source is 548d8ab. The clean-cache suite and complete acceptance artifact inspection pass.
Human acceptance remains pending. The final record closes the machine work in T7.

- [x] T1. Ground the fact and render paths; save design contracts and failing regression evidence.
- [x] T2. Fix parsing, classification, line counts, shared output statistics, GitHub errors and large-map readability.
- [x] T3. Fix line coverage, board preflight, layout, duration, preview commands and installed instructions.
- [x] T4. Prove clean-cache installation and verification; run full lint, typecheck, tests and build.
  Evidence: artifacts/release/verify/run-uVHho9 at 548d8ab. 812 tests passed with 0 failures, errors or skips from an empty uv cache.
  Ruff, formatting, mypy and build passed. The installed wheel produced all five outputs outside source with no browser errors.
- [x] T5. Preserve three original PR diffs and Explico outputs at matching base and head commits for acceptance.
  Evidence: artifacts/trustworthiness/2026-10-09/acceptance, rebuilt with the 548d8ab wheel and checked in Chromium.
  Each original diff matches its pinned revisions. All five outputs and actual MP4 playback passed.
  Vercel agent-browser clicked all 35 local links and saved screenshots. All 35 passed.
  Proof is acceptance/hub-browser-548d8ab/checks.json. The background session is closed.
- [x] T6. Complete independent model review, inspect browser and video artifacts, document results and commit locally.
  Evidence: .audit/trust-milestone-trail-final-review.md. DeepSeek found no high or medium trail issues.
  Minor evidence gaps were corrected or disclosed. The final documentation and audit reports form one local commit.

Historical review at 6dbb336 reopened T4 and T5. Its regressions passed at b880513.
The later inspection added D18 to D24. Their tests landed at cadf6f9 before fixes at 548d8ab.
The independent final GLM recheck found no correctness findings. No push or PR is authorized.

- [x] T7. Finish the final inspection and rebuild the human acceptance package.
  All 15 regressions pass. The shared caption rule preserves display and speech selection.
  The 548d8ab clean-cache wheel rebuilt all three cases. Input and output hashes match their pinned revisions.
  Direct inspection covers three cards, 21 full-walkthrough segments and 19 decoded video scenes.
  Pixel checks bind every scene to its final MP4 and cover each complete walkthrough screenshot.
  All 35 local links passed in background agent-browser with retained screenshots.
  Corrected earlier evidence claims and retained independent correctness and comment reviews.
  The focused test, lint, formatting, mypy and diff checks pass after the two test comment removals.
  The final record is ready for its local commit. Human acceptance remains open.

Done predicate. Each assessment defect has a passing regression result or a tested and explicit supported limit.
All output formats must use consistent facts and explicit coverage limits.
Board checks must reject render-invalid input before encoding. Browser and video checks must save screenshots.
An installed wheel must produce the offline example outside the source checkout with a fresh package cache.
Each acceptance case binds its original diff and Explico output to the same base and head commits.
Human acceptance remains open until the user supplies it. The milestone does not authorize publication.

Throughput checkpoint. The parent owns contracts, shared facts, integration, live captures and acceptance artifacts.
Workers own rendering and packaging in separate worktrees. Workers write tests before implementation. Final probes reopened join parity, reveal timing, literal path counts, object calls and verification isolation.
Each unit ends in its narrow check. Full package checks follow integration.
Reuse the installed Chromium cache and run browsers headless. No production dependency is planned.

Regression ownership. The parent owns D1 to D6, D8, D15 and D17.
The rendering worker owns D7 and D9 to D13. The packaging worker owns D14 and D16.

# Matched PR evaluation, 2026-10-11

## Summary

Build a usable solo evaluation. Each test has two similar distinct unseen PRs.
One PR uses GitHub plus genuine Coldtea PR Lens CI output. The other uses GitHub plus Explico.
Each PR is read once. Default to three pairs, six PRs, with three frozen questions per PR.
This is an exploratory pilot, not proof of general review speed or accuracy.
Prebuild both tools; record preparation separately from the 20-minute reading deadline.
Keep exposed acceptance packets out. Preserve source revisions, keys, matching rationale,
and tool provenance. Refuse to start with missing Lens output or mismatched revisions.

- [x] Ground existing protocol, scoring, CLI, artifact paths and authentic Lens capture.
- [x] Compare design sketches; select a small typed study/session boundary.
- [x] Write failing end-to-end and failure-case tests before implementation.
- [x] Implement paired kit preparation, randomized sessions, response export and blinded grading.
- [ ] Prepare real unseen matched PR material and independent frozen questions and adjudication.
- [x] Verify the CLI and the actual browser session with screenshots, resume and export.
- [ ] Independent review; fix findings; lint, types, full tests, clean package build and install.
- [ ] Integrate locally, preserve separate push/publication gates, report actual ready state.

Throughput checkpoint:
- Blocking first steps: observe current pairing/scoring contracts and genuine Lens evidence before choosing a kit format.
- Independent workstreams: read-only code and source-material explorers; one exclusive owner for coupled implementation; parent owns kit assembly and integration.
- Shared mutable state: dedicated feature checkout and private study folders; no edits to routing or exposed packets.
- Smallest safe decomposition: keep session state, sealing and response export with one code owner. Source collection and independent instrument preparation produce separate files.

# Repository reconciliation, 2026-10-08

## Summary

Recover all Explico work into one verified local baseline. Preserve experiments and unique branch evidence. Determine GitHub identity from facts. Publish an honest product and verification status.

- [x] Q1. Snapshot refs and pending work; classify branches, worktrees, and release changes.
- [x] Q2. Reconcile retained changes and archive unrelated experiments without deletion.
- [x] Q3. Verify the product and verification skill; resolve independent findings.
- [x] Q4. Commit the baseline and align local main. Sync only to a verified intended remote.
- [x] Q5. Record the tracker resolution, completeness, evidence, and exact remaining gates.

Throughput checkpoint. Parent owns backups, reconciliation, Git mutations, and artifact execution. Separate read-only agents own branch evidence, release/evaluation completeness, source review, and remote discovery. Each writes only its report. Existing worktrees remain intact.

The shared map is `.scratch/reconciliation/map.md`. Remote discovery does not block local consolidation.

# Project verification skill, 2026-10-08

## Summary

Create a Codex project skill at `.agents/skills/verify`. Drive Explico through the real CLI and generated browser pages. Reuse the existing fixture and Playwright dependency. Preserve all earlier release work.

- [x] V1. Inspect commands, fixtures, browser controls, isolation, and repository sync rules.
- [x] V2. Create the skill, five feature recipes, and an executable map driver.
- [x] V3. Execute launch, doctor, map interaction, screenshots, and cleanup. Validate the generated files and run the isolated verifier.
- [x] V4. Commit only these task files. Skip remote sync if no remote exists.

Throughput checkpoint. Parent owns the skill and driver. One independent reviewer checks the new files while the parent runs the driver. Each run owns a unique scratch store and evidence directory. This task does not resolve the unfinished release evaluation.

# Release completion, 2026-10-07

## Final review comparison, 2026-10-08

### Summary

Finish the automatic evidence and independent source review. Prepare three captured PRs for the user's final review. Compare the plain diff, Explico, and genuine available third-party review material. Record exact revisions, tool availability, time, answers, and familiarity. Repeated exposure is a learning effect; the comparison measures usefulness and incremental findings, not an unbiased speed ranking.

- [x] J1. Recover durable readers and measurements; replace the missing reviewer.
- [ ] J2. Finish fresh single-packet readers, grading, and current grounding audits.
- [ ] J3. Fix confirmed defects and run final package checks.
- [x] J4. Prepare PR12, PR16, and PR19 with fixed-revision plain diffs, Explico outputs, and authentic available comparison material.
- [ ] J5. Verify the comparison artifacts and give the user the final human review.

Confirmed blank-scene defect. Eight boards omit statistics and outro reveal cues. The engine correctly keeps uncued elements invisible, but the checker accepted them. Add rejection tests before changing validation. Preserve this scored run. Render corrected boards into a separate run and repeat affected C3/C4 reads.

Throughput checkpoint. Parent owns integration, comparison artifacts, and measurements. Fresh readers own one packet and write durable files under the run's reader-work directory. One independent reviewer owns a separate report. Do not reuse the unavailable Hooke verdict. Human responses remain blank until the user supplies them.

## Continuation, 2026-10-08

### Summary

Finish the interrupted offline rebuild and release verification. Obtain independent reviews of grading and presentation changes. Preserve frozen v1 question selection and reject incomplete reader sets. Keep product acceptance open until fresh readers and human checks meet the existing targets.

- [x] C1. Recover the current source and partial output run; dispatch separate grading and presentation reviewers.
- [x] C2. Finish twelve offline outputs and inspect screenshots through the background browser.
- [x] C3. Resolve confirmed review defects with regressions and rerun relevant checks.
- [x] C4. Run the isolated verifier and inspect installed-wheel evidence.
- [ ] C5. Record fresh evaluation coverage, limitations, and operator gates.

Throughput checkpoint. Reviewers read disjoint source areas and write separate temporary reports. The parent owns rendering, integration, and installed-package verification. Reader packets remain isolated from source files and answer keys. Exploratory batches are archived. Acceptance uses one fresh agent per packet, with dispatch IDs and payload hashes recorded.

## Full release audit, evening continuation

### Summary

Recheck the existing release candidate through its installed CLI. Audit acceptance and package correctness independently. Fix confirmed defects before publication. Keep frozen questions and targets unchanged. Human acceptance and D21 publishing decisions remain required.

### Milestones

- [x] F1. Read project authority and capture the current working-tree baseline.
- [x] F2. Run the isolated release verifier and audit acceptance evidence in parallel.
- [ ] F3. Add regressions for confirmed defects, then fix and check each unit.
- [ ] F4. Inspect installed-wheel screenshots and media, and obtain independent review.
- [ ] F5. Record a precise release status and the remaining operator gates.

Throughput checkpoint. The parent owns installed-package verification and integration. Two independent readers assess acceptance and distribution. Readers do not edit shared files. Further work follows their concrete findings. Audit evidence goes to `.audit/release-full-out.tsv`.

The supplied handoff adds unfinished packet generation to the scope. Its earlier design chose self-contained reader inputs. The worker implements that design in `/private/tmp/explico-packet-work-20261007`, then the parent reviews and integrates it. New payloads exclude answer keys, raw HTML, maps, and videos. Frozen evaluation files remain unchanged.

The current verifier passed 495 tests, then failed while copying E2E files over read-only objects from an earlier attempt. A regression reproduces overwritten run logs. Each invocation now gets a fresh proof directory. `latest-success.txt` is written only after installed-wheel verification succeeds.

The deterministic grade replay records 275 disagreements across 410 non-free-text answers. This does not establish 275 wrong human-style grades. Prose answers and mechanical grading follow different rules. New readers must use canonical answer shapes. Two location grades contradict the script even without normalization. The frozen verdicts remain historical evidence, not a clean release measurement.

## Summary

Prepare a reproducible release candidate for `explico explain`. Preserve existing product fixes and unrelated local experiments. Public publishing remains gated by D21 and the human evaluation in `docs/mvp/EVAL.md`.

## Release predicate

The release source archive contains only the package, build metadata, and public usage documentation. The wheel installs into a clean environment and produces the offline map, card, comment, video, and walkthrough through the real CLI. The isolated release checkout passes lint, format, strict typecheck, tests, and build. Browser screenshots prove the map and walkthrough render. The evaluation scoreboard reports actual results and all unmet targets. Public release additionally requires every frozen EVAL.md target and the human acceptance gates to pass. An independent reviewer checks the final changes and decision trail.

## Milestones

- [x] R1. Audit current implementation, baseline checks, frozen evaluation evidence, and distribution contents.
- [x] R2. Add a failing source-distribution check before changing build configuration. Restrict archive contents and verify wheel assets.
- [x] R3. Complete the evaluation scoreboard and human review packet without changing frozen targets or questions.
- [x] R4. Update explain-first usage and prepare launch drafts with accurate release limitations.
- [x] R5. Run the full verification command in an isolated checkout of the release files. Install the wheel, drive the CLI, inspect video frames, and save browser screenshots.
- [ ] R6. Obtain independent review, resolve confirmed defects, and record remaining operator decisions.

## Baseline and throughput checkpoint

Measured at HEAD `e2477d2` with existing dirty product fixes. The root verification command fails on untracked `jobqueue/`, `tests/test_jobqueue.py`, `analyzer.py`, and `cli.py`. These files are outside the explico package. The built source archive includes those experiments and `.claude/worktrees/`. Keep unrelated files unchanged. Verify the release in an isolated tracked-file copy and check the archive boundary explicitly.

Parent owns packaging tests, build configuration, and runtime checks. Parallel read-only agents own evaluation evidence and CLI architecture. After those findings, delegate documentation or evidence completion only across disjoint file sets. Historical records show repeated product fixes but do not prove three consecutive scored fix rounds. Preserve targets. Reconcile grades before any further tuning. Rigor is high because archive publication exposes files and the product makes code-grounding claims.

## Current findings and next units

The final saved grades contain 480 verdicts. C1 is 20/96, C2 is 24/96, C3 is 45/96, C4 is 67/96, and C5 is 17/96. There are 44 wrong answers. All four absolute targets fail. Only C4 meets the required improvement over the frozen C0 baseline. The existing scoreboard hides these results because it reads a missing aggregate field.

The new stored-map E2E fails without a local git cache. A missing cache becomes the current directory, which the highlighter then treats as a git repository. Preserve the missing cache path to select the existing hunk fallback. Send fallback warnings to stderr so CLI JSON remains valid. Classify stored input directly from the provided map path.

Complete the scoreboard regression and renderer regressions first. Then prepare explain-first documentation and a complete blind human review sheet. Produce audible human samples separately from the frozen silent evaluation outputs. Run the full checks after integrating these units and inspect the installed wheel in a background browser. Independent review remains mandatory.

## Continuation, 2026-10-07

The next run finishes R5 and R6 and investigates every remaining automatic acceptance gap.
Use the current working files as the baseline. Preserve unrelated experiments.
Parent runs the isolated package verifier. Independent readers audit acceptance and distribution.
Save new evidence separately from the frozen scored run. Test confirmed defects before fixing them.
The release predicate stays unchanged. Human responses cannot be supplied by an agent.

## Operator gates

The user must choose the license and public repository name. D21 requires explicit approval before pushing, PyPI publication, or promotional posts. The human session and grader agreement remain measured requirements. Do not claim release readiness while those gates or automatic targets fail.

---

> **Current work (2026-10-06):** the end-to-end MVP. Start at `START-HERE.md`; the plan is `docs/mvp/PLAN.md`. The phases below are history.

# PLANS — hardened GitHub PR comprehension MVP

Run date: 2026-10-04. Authority: `CONTEXT.md`, `docs/design/architecture-checkpoint.md`, `docs/adr/0001-*`, `docs/design/evaluation-protocol.md` (copied with provenance in `docs/PROVENANCE.md`). Those contracts are not reopened here.

## Phase 3 (current): PR map, the visual MVP

### Summary

`explico map <PR>` turns one pull request into an interactive page and a 30-second video that show what the change does to the code's wiring. It works on any public GitHub PR, with no API key and no model calls. Every box and arrow comes from parsing the base and head code, and every one links to the diff lines behind it. The pitch is one sentence: "Your agent wrote 800 lines. Here's what it actually rewired, in 30 seconds, and no AI drew a single arrow."

Why this replaces the text brief as the product:

- Text summaries are a commodity. Any agent writes one for free, and CodeRabbit already draws LLM mermaid diagrams.
- Nobody offers a reliable, clean, interactive picture of a change, or a video of it. "Reliable" is the moat. Computed structure cannot hallucinate.
- A video and a social card spread on Twitter. A paragraph does not.

The brief survives as overlay facts on the map: CI on the head commit, risky surfaces, and description-vs-diff mismatches.

### What one run produces

`explico map --source <github:owner/repo#N | GitHub PR URL | fixture:name> --out artifacts/maps [--video]` writes `<out>/<snapshot short id>/` with these files:

- `map.json`, the `ChangeMap` below;
- `index.html`, one self-contained offline page with no CDN and no network;
- with `--video`, `tour.mp4` (H.264, 30 fps, 1920x1080 frames of a 1280x720 viewport at 1.5x, as long as the tour) and `card.png` (a 1200x630 viewport at 2x, the overview as a social card).

It prints JSON with the paths and the counts.

### The page

- **Header.** It shows the PR title, `repo#N` and the author. Stat chips show files, symbols changed, call sites affected, tests touched, CI on the head commit and risky surfaces.
- **Canvas.** The flow runs left to right. Unchanged callers sit on the left, changed symbols in the middle (layered by call depth inside the change), and unchanged callees on the right. A top lane holds non-code files (CI, config, docs) as chips with risk badges. A bottom lane holds tests.
- **Nodes.** Each node is a card with a status color bar. Added is green, modified amber, deleted red with a struck name, and context grey. A node also shows its name, its file, `+a −r`, its call-site count and an "untested" badge.
- **Edges.** Edges are curves. An added call is green with a flowing dash. A removed call is red and dashed. A kept call is thin grey. A call matched only by name is dotted, and the legend says so.
- **Interaction.** Click a node to open a drawer with that symbol's diff, its callers, its callees and the tests that reference it. Hover dims everything but the node's neighbors. Pan and zoom work.
- **Tour.** "Play" walks the computed steps. The camera eases between nodes, everything else dims under a spotlight, and a caption sits in the lower third. Arrow keys and space step through it.
- **Video hook.** `window.explicoTour = {duration, seek(t)}` renders the exact frame at time `t`. Normal playback calls `seek` from `requestAnimationFrame`. Video export steps `seek` frame by frame, so no frame is dropped.
- **Brand line.** The footer of every screenshot says "PR map · computed from the code, no AI drew this".

### Data shape (`src/explico/changemap.py`)

`ChangeMap(pr, url, title, author, base_sha, head_sha, brief, files, symbols, edges, tour)`:

- `FileNode(path, kind, status, language, sensitive, added, removed, hunks, symbols)`. `language` is None when the file is not parsed (unsupported, opaque or over the size limit).
- `Symbol(id, path, qualname, kind, status, span, base_span, added, removed, hunks, call_sites)`. The id is `path::qualname`, for example `src/shop/cart.py::Cart.subtotal`.
- `Edge(source, target, status, resolution)`. `status` is `added`, `removed` or `kept`. `resolution` is `exact` (same file, an import, or `self`/`this`) or `name` (a unique name in the repo).
- `Step(kind, focus, via)`. `kind` is `overview`, `risky_file`, `entry`, `callee`, `test` or `summary`. Captions are written by the renderer from the step kind and map data, so the domain holds no prose.
- `Hunk(old_start, new_start, lines)` and `DiffLine(op, old, new, text)`.

### Rules

1. **Languages.** Python, JavaScript, TypeScript and TSX, parsed with tree-sitter (`tree-sitter` plus the official grammar wheels) through one registry table that maps an extension to a grammar and its queries. Adding Go or Rust adds a row. A source file over 512 KB, or any file in the generated kind, is not parsed.
2. **Symbols.** These are functions, classes and methods, plus arrow functions and function expressions bound to a name at top level or in a class. A line belongs to the innermost symbol whose span holds it. Top-level lines outside every symbol (imports, constants) stay on the file, not on a symbol.
3. **Status.** A symbol is matched by `path::qualname` between base and head. In head only means added. In base only means deleted. In both, with a changed line inside its head or base span, means modified. Unchanged symbols appear only as context.
4. **Calls.** A call is a call expression whose callee is a bare name, `self.x`, `this.x`, or `obj.x`. Instantiating a class counts as a call to the class. A JSX element whose name starts with a capital letter (`<CartView />`, `<Ui.Button>`) counts as a call to that component. Resolution goes in order:
   1. a definition in the same file;
   2. a name imported from a repo file (Python `from a.b import x`, `import a.b`; JS/TS relative imports with index and extension probing; CommonJS `const x = require("./x")` and `const { a } = require("./x")`);
   3. a method of the enclosing class for `self.x` or `this.x`;
   4. by name (`resolution="name"`), only for `obj.x()` and inherited `self.x()`, and only when exactly one candidate survives these filters:
      - the method name is not a dunder;
      - the receiver is a plain name chain whose root is not bound by an import, so a literal, a call result or `fs` from `require("fs")` never matches;
      - for `obj.x()`, the words of the receiver's last identifier are a subset of the words of the candidate's class name (a method) or of its module's file stem (a top-level function), so `cart.subtotal()` matches `Cart.subtotal` and `download.prepare()` matches `pushbutton_download.prepare`, while `db.execute()` matches nothing;
      - for `self.x()`, the candidate is a method.

   Anything else is dropped. A wrong arrow is worse than a missing one.
5. **Edges shown.** Only edges with at least one changed symbol at an end. Base edges come from the base versions of changed files. A head edge missing from base is added, a base edge missing from head is removed, and the rest are kept.
6. **Context.** Unchanged callers of changed symbols, and unchanged callees whose edge the PR added, removed or touched. A kept call is touched when one of its call lines is a `+` line. A kept call from changed code to an untouched helper is background and is not drawn. At most 6 callers and 6 callees per changed symbol, chosen by edge status (added, removed, touched, kept), then file, then line. `call_sites` counts every resolved call site in the head tree, so the card can say "47 call sites" while drawing 6.
7. **Tests.** A test symbol is any symbol in a test-kind file. A changed code symbol with no live edge from a test symbol has "no direct test". The card and the drawer use exactly that wording, because a test may still reach it through a caller.
8. **Tour.** The order is:
   1. overview, with an empty `focus`;
   2. one step per sensitive file, files the description does not name first, then by path, at most 3;
   3. entry points, which are changed non-test symbols with no changed non-test caller, largest first (`added + removed`), then by id;
   4. after each entry, its changed callees depth-first, each with `via` set to its caller. Callees go in order of the call's head line, removed calls after the rest (by base line), then by id;
   5. remaining changed non-test symbols, by id;
   6. one `test` step whose `focus` is every changed test symbol, by id, at most 6;
   7. summary, with an empty `focus`.

   Each symbol appears once. Removed edges count for traversal, so a deleted function is reached through its former caller. Steps 3 to 5 stop after 10 symbol steps in total, so a tour never runs past about 14 steps and 50 seconds. The summary card counts the changed symbols the tour skipped.
9. **Safety.**
   - Data goes in one `<script type="application/json">` block, with `<`, `>`, `&`, U+2028 and U+2029 escaped.
   - The page builds every PR-controlled string with `textContent` or `createElementNS`, never `innerHTML`.
   - The CSP is `default-src 'none'`, with the one inline script allowed by its sha256 hash.
   - There are no external URLs.
   - The `hostile` fixture must render inert.
10. **Determinism.** The same PR and code give byte-identical `map.json` and `index.html`. Layout is computed in Python from the map and is stable.
11. **Edge routing.** No edge passes through a card that is not one of its ends. The layout computes each edge's waypoints in Python:
    - an edge between adjacent columns crosses the gutter between them;
    - a longer edge crosses each column in between through the free gap nearest its straight line;
    - a test edge rises through the strip above the tests lane, then up the gutter left of its target's column.

    The page draws a smooth path through the waypoints.
12. **Dense maps.** When a map has more than 30 symbols, cards shrink to one-line rows grouped under their file, and only the edges of the hovered, selected or toured symbol are drawn. A map with no symbols says that no function or class changed in a parsed file.
13. **Viewport.** The page opens fitted to the canvas, or to the changed-code lane when fitting the whole canvas would shrink text below legibility. The header never overflows. The title truncates, and the Play button stays visible from 1280 px wide.
14. **Diff text.** Every diff line ends with a newline, and a missing final newline is marked with git's `\ No newline at end of file` line, so the last line of a file never glues onto the next diff line.

### Milestones

- **M0 (blocking, lead).** This plan, `changemap.py` types, the `shop` fixture (a Python and TSX shop with an added function, a modified caller, a deleted function, a removed call, a new test, and a CI workflow edit the body does not mention), and `tests/test_e2e_map.py`, written first. The E2E test fails until M1 and M2 land.
- **M1 (domain, delegate A, `map-domain`).** Owns `src/explico/codegraph.py` (registry, parse, definitions, calls, imports, resolution), the `build_change_map` logic in `src/explico/changemap.py`, their unit tests, and the tree-sitter dependencies in `pyproject.toml`. Check: unit tests on the fixture repo and on hostile and edge inputs.
- **M2 (presentation, delegate B, `map-view`).** Owns `src/explico/presentation/map_layout.py`, `src/explico/presentation/render_map.py` (page, inline CSS and JS, CSP hash, data block), `pipeline.run_map`, `explico map` in `cli.py` (including GitHub PR URLs), and their tests against a hand-built `ChangeMap`. Check: unit tests, plus screenshots of the sample page reviewed by the lead.
- **M3 (lead).** Merge M1 and M2. The E2E passes. Run on real PRs from the corpus (Python and TS), check every drawn edge by hand on 5 PRs, and fix.
- **M4 (video, delegate C).** `--video` through Playwright (an optional `video` extra) with frame-stepped `seek` capture and ffmpeg to `tour.mp4`, plus `card.png`. Check: an E2E that asserts duration, size and codec with ffprobe, run when the extra is installed.
- **M5 (lead).** README "Try it in 10 seconds", a demo page and video from a real public agent PR, and draft tweet copy. Nothing is posted without the user.
- **Later.** A GitHub Action that comments with the card and links the page; Go and Rust; an optional model narration tier.

Throughput checkpoint:

- **Blocking first steps.** M0, so both delegates build on the same frozen types and fixture.
- **Independent workstreams.** M1 and M2 touch disjoint files. `changemap.py` types are frozen at M0, and any change goes through the lead. M1 alone edits `pyproject.toml`. M2 alone edits `pipeline.py` and `cli.py`.
- **Shared mutable state.** None after M0. Each delegate has its own worktree and branch off `visual-map`.
- **Smallest safe decomposition.** Two workers, because domain and presentation meet only at the frozen types. Video waits for the page's `seek` API.

### M3 results (2026-10-04)

M1 and M2 merged into `visual-map` (42d0320, 439a68f). The E2E passes, and the 6 browser tests pass outside the sandbox. Then `explico map` ran on the 19 corpus PRs that change Python, JS or TS. All 19 finished in 3 to 9 s each, GitHub fetch included, and every page loads with no console error.

- **Exact edges.** 820 drawn. 816 have a call of the target's name on a line of the source span. The other 4 are generic calls `f<T>(...)` (3) and one call through a re-export alias, all correct on inspection.
- **Name edges.** 114 drawn, mostly false. Examples are `"".join(...)` to a repo method `join`, `db.execute(...)` to `_ScratchProof.execute`, `res.json()` to a top-level `json` in another file, and `fs.writeFile` (a CommonJS `require`) to a test helper. The true ones had a receiver named after its class or module (`cli_runner.invoke` to `EnvCliRunner.invoke`, `download.prepare` to `pushbutton_download.prepare`). Rule 4.4 now encodes that.
- **Size.** 7 of the 19 PRs change 34 or more symbols. Those maps are unreadable at fit zoom, and their tours run 60 to 226 s. Rules 6, 8, 12 and 13 respond.
- **Routing.** An edge that crosses a column is drawn over the cards in it, so `CartView -> total` reads as `legacy_total -> total`. Rule 11 responds.
- **Header.** At 1280 to 1440 px a long title pushes the Play button off screen. Rule 13 responds.

Next milestones, in parallel from `visual-map`:

- **M3b domain (delegate D, `map-domain2`).** Rules 4, 6, 8 and 14 in `codegraph.py`, `changemap.py` and `gitutil.py`. The shop E2E keeps its counts, because `CartView -> total` is touched.
- **M3c page (lead, `visual-map`).** Rules 7, 11, 12 and 13 in the layout, page script and styles, checked on screenshots of real PRs.
- **M4 (delegate F, `map-video`).** As above. The video module injects its capture styles itself and reads only `window.explicoTour` and stable element ids, so it does not edit the page assets.

### M3b, M3c and M4 results (2026-10-04)

All three landed on `visual-map` (merges 5371d38 and 6a671a7, page commits 316cef0 to 92b464b). The verify passes with 320 tests and none skipped when run outside the sandbox, where Chromium can launch.

- **Name edges.** The 19-PR corpus now draws 100 name edges, against 114 before. Every receiver names its target's class or module (`serving.as_of_date` to `ServingDB`, `cli_runner.invoke` to `EnvCliRunner`, `config.*_rules` to `PolicyConfig`). The false matches from M3 are gone. Exact edges are 782 of 785 with a call line, and the 3 left are the known generic and re-export cases.
- **Size.** Tours run 9 to 53 s, against 60 to 226 s before. Maps over 30 symbols use grouped rows and draw edges on hover only. The page opens at a legible zoom on the changed lane.
- **Routing.** A test samples every route of four maps and fails if any point enters a card. Planted bugs (no passages, a channel through a test card) fail it.
- **Video.** `explico map --video` on SFHacks2026#21 writes a 34 s 1920x1080 H.264 tour in about 85 s, at roughly 70 ms per frame. `card.png` is the page's opening view.
- **Open.** When a context lane splits into two columns (moonproject#216 has 20 callees), the edges to the second column bundle through the gaps of the first. They stay correct but look busy. The fix is a layout choice: allow taller context columns, or shrink context cards to one line.
- **Prior art checked.** [code-review-graph](https://github.com/tirth8205/code-review-graph) (MIT, about 32k stars) builds a tree-sitter call graph of 30+ languages for MCP context, with a force-directed D3 view. It is a candidate language backend but brings MCP, fastmcp and watchdog as hard dependencies, and it graphs a working tree, not base against head. ELK's layered algorithm routes long edges through dummy nodes, as our router does. Inlining elkjs would move layout into the browser and add about 1.4 MB (unmeasured) for little gain at our graph sizes. Existing PR video tools narrate with an LLM over code slides. None computes the call wiring.

## Phase 2 (done): PR brief, the free tier

### Summary

`explico brief` turns one pull request into one GitHub comment. Everything in it is computed from the diff, the PR description and the CI results, so it makes no model calls. It tells a reviewer of an agent-written PR four things in seconds:

- how big the real change is once lockfiles and generated files are set aside;
- whether CI passed on this exact commit;
- where the description and the diff disagree;
- the three places to look first, and why.

It reuses capture, snapshot, inventory and verification as they are. The store, the model pipeline and the HTML view are not involved. Validation means running it on real public agent PRs, then on the user's own repos through a GitHub Action. The 12-pair lab pilot is not part of this phase.

Why this comes first (evidence in `reports/AI code comprehension last three months.md`):

- The AI-written PR description is itself the complaint. Kenton Varda put a moratorium on them. GitHub's own blog calls them "long-yet-shallow". Reddit calls them a slop vector.
- Readers cannot tell a wrong AI assertion from a right one (Kaufman et al. 2026-07-09).
- Maintainers triage in seconds.
- Computed facts cannot hallucinate, cost nothing per PR, and never send code to a vendor.

### Milestones

- **B1.** `explico brief` on a fixture through the CLI, with the E2E test written first. Check: `artifacts/e2e/briefs/<id>/brief.md` is byte-identical on rerun, and verify passes.
- **B2.** Run it read-only on at least 20 public agent PRs (Copilot coding agent, Devin, Claude Code, Codex). Hand-check every flagged item to get precision per check type. Tighten or delete any check below 80% precision. Check: `artifacts/corpus/` holds the briefs and the precision table.
- **B3.** A GitHub Action runs `explico brief` on `pull_request` and creates or updates one comment, found by its marker. It is built and tested locally. Installing it on any repository needs the user's go-ahead.
- **B4.** Install it on the user's own repos, then offer it to maintainers. The signals are installs that stay, and comments saying it caught something. Every external message needs authorization.

Deferred until B4 shows people want it:

- the computed import and call map for the visual view (Python `ast` first);
- the model tier;
- the pilot protocol v2 from the 2026-10-04 interrogate review.

### B1 spec

Data shape. The domain lives in `src/explico/brief.py`. It is pure and reads only `Acquisition`.

- `Brief(pr, title, head_sha, files, checks, mismatches, look_first)`
- `FileChange(path, kind, added, removed, named, sensitive)`
- `Kind`: code, test, docs, config, generated or opaque
- `Mismatch(kind, quote, fact, subjects)`, where kind is `changed_claim_not_in_diff`, `symbol_claim_not_found`, `test_claim_vs_ci` or `tests_claim_no_test_files`. `fact` is our fixed sentence. Anything taken from the PR goes in `subjects`.
- `Pointer(path, reason, lines)`

File kinds and sensitive surfaces are ordered rule tables, not if-chains. The renderer is `src/explico/presentation/render_brief.py`. It sends every untrusted string (path, quote, title, check name) through one code-span helper, so PR content can never produce a mention, link, image or HTML. Output starts with the marker `<!-- explico-brief -->`. `pipeline.run_brief` and `explico brief --source … --out artifacts/briefs` write `<out>/<snapshot short id>/brief.md` and `brief.json`, then print JSON.

Rules:

1. **Kinds.** The first match wins, in this order:
   - opaque inventory item: opaque;
   - lockfiles, snapshots, minified files, `dist/`, `vendor/` and generated code: generated;
   - test paths: test;
   - `.github/`, dependency manifests, Docker, CI files, `*.toml`, `*.ini`, `*.cfg`, YAML, non-lock JSON, `.env*`, `Makefile` and `*.tf`: config;
   - Markdown, rst, txt, `docs/` and LICENSE: docs;
   - anything else: code.
2. **Sensitive surfaces** apply to any kind, and the reason text is ours. They are:
   - secret-scanner allowlists and package registry configs;
   - workflows and other `.github/` files;
   - dependency manifests, shown with up to 3 added lines;
   - Docker and infrastructure;
   - migrations and SQL;
   - paths whose names suggest auth or security;
   - env and secret files;
   - other CI configs.
3. **Claim units.** These are the bullet lines, checkbox lines, table rows and sentences of the title and body, taken after removing fenced code, HTML comments, `<details>` blocks and blockquotes. Bold and underline markers outside code spans are dropped. An unchecked checkbox claims nothing.
4. **`changed_claim_not_in_diff`.** A unit has a change verb (add, update, modify, change, fix, bump, remove, delete, rename, move, replace, create, edit, rewrite, refactor and their inflections) or an arrow (`→` or `->`) outside its code spans. It names a path-like token, meaning one with a slash or a file extension, that matches no changed path. The token must also exist in the base or head tree, so routes, package names and planned files never fire. A path matches by full path, by a suffix on a segment boundary, or by basename. A directory token matches any changed path under it. URLs, domains, package scopes and slash commands are not paths, and `:12` or `#L5` suffixes are stripped.
5. **`symbol_claim_not_found`.** A unit has a create, remove or rename verb (add, create, introduce, new, remove, delete, rename and their inflections). At most 3 words from a fixed list of articles and code nouns sit between the verb and a backticked identifier. The identifier appears in no diff line and no head content of any changed file. `name(args)` is checked as `name`, and a qualified name by its last segment. The check is skipped when any changed file is opaque.
6. **`test_claim_vs_ci`.** A checked checkbox or a sentence claims that tests, lint, typecheck, the build or CI passed. Either a check on this commit failed (failure, timed_out, cancelled, action_required or startup_failure), or no checks ran.
7. **`tests_claim_no_test_files`.** A unit claims tests were added, written or updated, and no test-kind file changed.
8. **Hedges.** Rules 4 and 5 skip a unit that says not, no, never, without, kept, unchanged, untouched, already, would, could or instead. Rules 6 and 7 skip a unit that negates, defers or reports a failure.
9. **Named.** A changed file counts as named when any description token or prose word matches one of these:
   - its path, a path suffix or its basename;
   - its stem or name in any spelling (case, hyphens and underscores ignored, at least 3 characters);
   - every part of its stem of 3 or more characters, as words, plural allowed;
   - the parent directory instead, when the stem is generic (index, page, route, layout, main, mod, init, server, handler, utils, types);
   - a symbol defined or changed in its diff.

   Named only feeds look-first. The brief no longer lists unnamed files, because run 1 showed that list was mostly semantic misses.
10. **Look first.** At most 3 pointers, in a fixed order:
    1. sensitive files the description doesn't name;
    2. other sensitive files;
    3. the largest code change.
11. **Generated files** are counted in a separate total. They never appear in look-first.
12. **Uninspectable files.** The size line says how many changed files could not be inspected (binary, or over the 64 KB inventory limit).

### B2 results (2026-10-04)

Corpus: 28 recent public PRs from small repos, 7 each from the Copilot coding agent, Devin, Claude Code and Codex. The list and runner live outside the repo. Briefs and `runs.json` are under `artifacts/corpus/` (gitignored). All 28 ran in both rounds. Every flag was checked by hand against the PR.

| Check | Run 1 flags, correct | Run 2 flags, correct |
| --- | --- | --- |
| `changed_claim_not_in_diff` | 13, 0 | 0 |
| `symbol_claim_not_found` | 3, 0 | 0 |
| `test_claim_vs_ci` | 3, 3 | 3, 3 |
| `tests_claim_no_test_files` | 0 | 0 |
| sensitive file not in the description (look-first) | not separated | 4, 4 |

Run 1 false positives came from tokens that are not repository paths (routes, domains, package scopes, number fragments, `file.py::symbol`), table rows and bold markers merged into one unit, data names read as symbols, and negated sentences. Rules 3, 4, 5 and 8 above are the fixes. Run 2 found no real description-vs-diff disagreement, so the recall of rules 4, 5 and 7 is unmeasured.

What held up:

- **Unbacked test claims.** All 3 are Devin PRs that report local test runs as passing while no CI ran on the head commit.
- **Unmentioned risky surfaces.** Three PRs change a CI workflow without mentioning it, and one changes the secret-scanner allowlist (`.gitleaksignore`).

Corpus facts:

- 12 of 28 PRs claim tests, lint or the build passed. CI on the same commit backs 9 of them, none is contradicted, and 3 have no CI.
- 8 of 28 have no CI on the head commit.
- 7 of 28 touch a sensitive surface, and 6 touch CI workflows.
- 9 of 28 contain a file the brief cannot inspect.
- None contain generated files.

Premise finding: these agents did not misstate which files they changed. The brief's value is a quiet, precise card of claims against evidence and risky surfaces, not a lie detector.

## Phase 1 (done): MVP

## TLDR

1. Build the full MVP as a Python 3.12 package `explico` (stdlib + numpy for the protocol's PCG64) with one real entry point, the `explico` CLI, that turns a GitHub PR source into a published, hash-identified review view (overview, required infographic, evidence-adjacent claims, selected table/flow/prose artifacts) plus recorded reviewer decisions.
2. Contracts implemented in code: Code Comparison Identity separate from per-check Verification Evidence Identity; Source Basis / Snapshot identities; Git-tree Change Surface Inventory (real `git`); Semantic Input Manifest; bounded 3-attempt timed capture with unknown-consistency; Claim Validation with mechanical vs model-assessed basis; many-to-many Coverage Ledger with closure falsification; inert presentation with URL/output checks; PublishedViewIdentity; atomic canonical publication; freshness reconciliation + local CAS decisions; solo evaluation protocol engine.
3. Live GitHub: a real REST/`git` adapter implementing the same `PullRequestSource` contract is included but **unverified live** (no credentials were exercised). All development and E2E use clearly labelled deterministic local fixtures (real local git repos, fixture provider data, fixture model). Fixture behaviour is never reported as live verification.
4. Models: the comprehension and validator model clients are protocol-typed. Only deterministic **fixture models** ship; they are labelled `fixture` in every artifact. No real LLM adapter is wired (deferred).
5. Out of scope: video, non-GitHub sources, autonomous merge, permanent quiz/merge gate, cross-revision semantic reuse, running the pilot (no pilot results are claimed), PR publishing/deployment.
6. Deferred follow-ups: live LLM adapters, live GitHub run, web server UI for decisions (CLI + static HTML for MVP), frozen treatment-ID registration for a real cohort.

## High-Level Flow

```text
explico review --source fixture:<name> | github:<owner/repo#N>
  │
  ▼ acquisition/  PullRequestSource.observe()  ──► capture.capture_bundle (≤3 attempts, drift check)
  │                                               └─ ObservationBundle {resources, interval, consistency}
  ▼ identity.py   CodeComparisonIdentity (repo, PR, head, base tip, merge-base)   [no check data]
  ▼ inventory.py  git diff-tree over pinned commits ─► ChangeSurfaceInventory (opaque items kept)
  ▼ verification.py  per-check VerificationEvidenceIdentity + eligibility (gaps for missing/conflicting)
  ▼ manifest.py   SemanticInputManifest (content-addressed records)
  ▼ snapshot.py   SourceBasisIdentity ─► SourceSnapshot (ReviewSnapshotIdentity)
  ▼ comprehension.py  ModelClient.generate (untrusted) ─► candidate concepts/claims/coverage
  ▼ validation.py  deterministic checks + independent assessor ─► ValidatedSemanticArtifact
  ▼ coverage.py   many-to-many ledger + closure falsification ─► gaps
  ▼ presentation/ typed doc ─► html/svg/table/prose renderers ─► output checks ─► hashes
  ▼ publication.py  PublishedViewIdentity; sqlite UNIQUE(publication_key) atomic canonicalize
  ▼ reviewer.py   freshness reconcile ─► CAS decision (snapshot_id, view_id) ─► reviewer state
  ▼ artifacts/<run>/{index.html, infographic.svg, semantic.json, snapshot.json, manifest.json}

evaluation/  protocol.py (assignment, roster seal) → scoring.py → analysis.py (PCG64 bootstrap, scenarios)
```

## Milestones (each ends in a verified state)

- [x] M0 Workspace: docs copied with provenance, uv project, PLANS.md.
- [x] M1 Identity + models core: canonical hashing, branded ids, frozen models. Tests: hash stability/order independence, identity layering (check change ⇒ basis change, comparison unchanged).
- [x] M2 Acquisition: `PullRequestSource` contract, fixture source building real local git repos, GitHub live adapter (unverified), `inventory.py` (add/del/mod/mode/symlink/submodule/binary/LFS/opaque), `capture.py` (drift ≤3 attempts, unknown consistency), verification eligibility + gaps.
- [x] M3 Manifest + Snapshot: manifest, SourceBasis, snapshot identities; late context ⇒ new snapshot.
- [x] M4 Comprehension + Validation + Coverage: model protocols, fixture models, claim validation (mechanical vs model-assessed, scope witnesses, disagreement ⇒ inference/gap), many-to-many ledger, closure falsification, adversarial fixtures.
- [x] M5 Presentation: typed document, inert HTML/SVG/table/prose renderers, URL policy, output validator, infographic always; hostile markup/URL tests per renderer; relation direction + epistemic-state preservation.
- [x] M6 Publication + reviewer state + freshness: PublishedViewIdentity, sqlite atomic canonical key, freshness reconcile (match/stale/unknown + deadline), CAS decisions.
- [x] M7 Evaluation engine: assignment, three-item instrument scoring, fallback, PCG64 bootstrap, adverse/favorable scenarios, decision rule. Acceptance examples from the protocol as tests. (Delegated to a subagent; reviewed by me.)
- [x] M8 CLI + E2E: `explico review|decide|status|eval-analyze`; E2E test through CLI ending in `artifacts/e2e/` repeatable artifact.
- [x] M9 Independent validation by a fresh-context agent (finite: one pass, fix confirmed defects), docs (README), final verify: ruff, mypy --strict, pytest, build.

## Review hub methods, 2026-10-11

Summary: separate artifact acceptance from the matched PR evaluation. The three exposed
packets support quality acceptance only. Each scored PR must be unseen and read once.
Keep the existing light theme and packet bytes. The study size and comparison arms need
reconciliation before a scored run; this change does not select or start that run.

- [x] Reproduce the same-PR usefulness instructions through the real hub builder.
- [x] Separate acceptance and matched evaluation in the builder, worksheet and launch notes.
- [x] Preserve existing human worksheet entries across rebuilds; exclude the three exposed cases.
- [x] Rebuild the current local hub; verify both sections and local navigation in a real browser.
- [x] Run lint, types, tests and build; retain screenshot and regression evidence.

Verification is retained in `artifacts/verification/review-hub-method` in the readiness checkout.
The full suite passed 992 tests with zero failures, errors, or skips. Lint, formatting, strict types,
wheel, and source distribution passed. Thirteen agent-browser screenshots cover desktop and mobile
instructions, links, the worksheet, inspection evidence, map, walkthrough, and three muted videos.
All 1,573 packet files and 47 original links are preserved. A second live rebuild is byte-identical.
The independent source review found one stale scoring sentence in the launch notes; it is corrected.
The reviewer found no other actionable defect. The scored study remains unprepared.

Throughput checkpoint:
- Blocking first steps: inspect the generator and existing worksheet before changing instructions.
- Independent workstreams: one writer owns the linked generator and worksheet; parent owns integration proof.
- Shared mutable state: isolated feature worktree, separate from routing and the live acceptance folder.
- Smallest safe decomposition: one worker keeps instructions consistent across generated and saved content.

Model routing is handled separately. Existing publication and human acceptance gates remain in force.

## Verify command

`uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest && uv build`

## Progress log

- 2026-10-04 00:36 start. 00:45 M0–M4+M7 (6/10), 52 tests. 00:52 M5–M6 (8/10), 93 tests. 00:55 M8 E2E green, full verify green (97 tests, build ok). M9 independent validation running.
- 01:05 Independent validator (fresh context, one finite pass) reported 1 CRITICAL + 2 MAJOR: mechanical checks not bound to claim text/kind and able to close coverage; assessor crash not contained; losing publication overwrote the canonical bundle. All three fixed test-first and re-verified with the validator's own repro scripts. Final verify: ruff, format, mypy strict, 101 tests, build all pass. 10/10.
- Decisions: Python 3.12 + stdlib + numpy (PCG64 fixed by protocol); SQLite for atomic publication/CAS; static HTML/SVG with no script (CSP `default-src 'none'`); fixture models and fixture sources are labelled in every artifact.

---

# Clean rebaseline and hillclimb, 2026-10-07 (continued)

## Summary

Rebuild all 12 PR outputs with current source into a new run, re-read with fresh readers on materialized packets, and hillclimb comprehension against the frozen targets. Frozen questions, targets, grades, and outputs stay unchanged. Grade-audit review shows the deterministic replay disagrees with reviewers 275/410 times, so reviewer grades remain the instrument of record and product tuning follows reviewer-marked wrong answers only.

## Milestones

- [ ] H1. Rebuild 12 outputs with current source and frozen boards into `eval/runs/2026-10-07-rebaseline/`, then materialize packets with hashes.
- [ ] H2. Fresh readers score pilot PRs (11, 12, 17, 19) on all conditions, then the other 8. Grade and record a clean scoreboard.
- [ ] H3. Trace each misleading answer to its causing output and fix at source, test-first. One commit per accepted win.
- [ ] H4. Complete measurement evidence: timing medians, OCR diagnosis, judge check and grounding audit on current outputs.
- [ ] H5. Independent review, launch docs, full verifier, commit. Operator gates (license, repo name, push, PyPI, human session) stay with the user.

Q4/Q5 outcome, 2026-10-08: baseline committed on verification-skill; local main fast-forwarded (ancestor, no unique commits). No remote is configured, so no push or PR exists. Ticket 01 resolved. Ticket 02 stays blocked on the human repository-identity decision. Ticket 03 stays open for human review. Final independent recheck of the four source fixes is pending; narrow tests, lint, types, and the 572-test package check pass.

# PR continuous integration, 2026-10-19

## Summary

Implement reliable PR continuous integration per user policy: public repositories use rulesets; private repositories use CI plus global agent merge instruction, no paid upgrade. This clone is currently public with no CI on main. Add one always-triggered CI workflow with a stable named job that runs lint, mypy, tests, build, and a real CLI end-to-end render. Support media tests with ffmpeg and Playwright Chromium in CI. Keep the required check context stable for the public main ruleset. Do not alter rulesets from this clone.

## Milestones

- [ ] C1. Add failing workflow validation test that requires the stable workflow file, stable job name, always-on triggers, and verification steps including lint, mypy, tests, build, ffmpeg, Chromium, and real CLI E2E.
- [ ] C2. Add always-triggered CI workflow with stable names and media support, then turn the validation test green.
- [ ] C3. Run the repository verification command, inspect the workflow file, deslop the diff, commit explicit task files, and record agent delivery verification.

Throughput checkpoint. This worker owns only its isolated clone. No subagent fan-out: one small sequential change owns one checkout, so parallel writers would share mutable state. Parent owns rulesets, integration, visual, push, and PR.

Independent review found two runner prerequisites. The existing zero-skip release verifier needs macOS sips and tesseract for OCR. Frozen sync also needs an online constrained wheel installation to populate offline resolution metadata. Use the macOS runner and prepare that cache before the unchanged release verifier. New regression tests cover both prerequisites. Restrict push runs to main and cancel superseded PR runs.
# Codecov enforcement, 2026-10-25

## Summary

Collect coverage from the existing isolated release test run. Upload its XML report with GitHub OIDC. Require 80% coverage of changed executable lines through Codecov after a real status appears. Keep overall coverage informational.

## Milestones

- [x] Add failing regression checks for report generation, upload wiring, and policy.
- [x] Add the development coverage dependency, report settings, upload, and operator documentation.
- [ ] Verify the report through the real release verifier and open an exact-head PR.
- [ ] Confirm Codecov processing and its GitHub status before requiring `codecov/patch` in the live ruleset.

## Throughput checkpoint

- Blocking first steps. Inspect current workflows, the existing music-saver coverage PR, and rulesets before edits.
- Independent workstreams. Explico reporting and shared ruleset support use separate writing worktrees. The parent investigates music-saver and owns live ruleset writes.
- Shared mutable state. Each writer owns one checkout. The parent applies remote settings after integration.
- Smallest safe decomposition. Reuse Explico's existing release test run. Do not add a second full test suite.

---

# Explico output v5, 2026-10-15

## Summary

Rebuild the Explico output after the operator's v4 review of linkedin-mdp #33. One five-color key for infographic, video and page. Every page reference links to its GitHub line. The page explains every changed unit, including CI steps and tests. Videos stay at 150 s or less. Opus 5.5 authors three PRs (linkedin-mdp #5, linkedin-automation #22, leads-discovery #43); a judge labels every claim; the notes hub serves the result with per-PR cost. Report: `artifacts/output-v5/REPORT.md` (local, gitignored).

## Milestones

- [x] V1. Units, reading path, box and receipt links, five-color key (b7557fa, 5892d7b).
- [x] V2. OCR gate reads colored header bars through dark-ink reads (57c0e52).
- [x] V3. Author, judge and fix three boards; render with Kokoro; Parakeet listen passes; videos 111 to 134 s.
- [x] V4. Link every bare reference the click audit found (c580959).
- [x] V5. Live notes hub: handoff check, browser pass and click audits pass; cost per PR $1.98 to $3.52.
