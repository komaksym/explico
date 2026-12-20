# Provenance

Copied 2026-10-04 from the design/audit workspace (unchanged, read-only source). Historical audits were intentionally not copied. The design status lines inside these files say "implementation not started"; that checkpoint was superseded by the human's explicit implementation handoff.

| Local file | Source path | SHA-256 |
|---|---|---|
| CONTEXT.md | /Users/koval/dev/Codex/2026-10-03/https-x-com-karpathy-status-2105819303471976479/CONTEXT.md | fabc58e409241691caa02cca11a0679d36c571d0199e573a40860bcf080c55c3 |
| docs/design/architecture-checkpoint.md | /Users/koval/dev/Codex/2026-10-03/https-x-com-karpathy-status-2105819303471976479/outputs/architecture-checkpoint.md | 8efeccb1ab65c90a458bbc42568e13495cfa0416cce78e534e5dce5e4b82be40 |
| docs/design/synthesis-note.md | /Users/koval/dev/Codex/2026-10-03/https-x-com-karpathy-status-2105819303471976479/outputs/synthesis-note.md | 32419b47c94d1c53af1374d1e5f254949f0dc63d4c8bd228f62dbb32dc95d34f |
| docs/adr/0001-separate-semantic-truth-presentation-and-reviewer-state.md | /Users/koval/dev/Codex/2026-10-03/https-x-com-karpathy-status-2105819303471976479/docs/adr/0001-separate-semantic-truth-presentation-and-reviewer-state.md | 1427297ae6d0c7a2010bbc2a32c87c0f16726510d73a36babff3c30904f634bb |
| docs/design/evaluation-protocol.md | /Users/koval/dev/Codex/2026-10-03/https-x-com-karpathy-status-2105819303471976479/work/critical-only/evaluation-protocol.md | 34df9519ea322f657df4673ba125f465a90f0591c19a85fa97d768866c2db1d3 |
| docs/design/closure-final-report.md | /Users/koval/dev/Codex/2026-10-03/https-x-com-karpathy-status-2105819303471976479/work/critical-only/final-report.md | e521d09e702103f5440e7622a3796d6782fec0971efe9cd20d5e27f6db3c41bb |
| docs/design/closure-verifier.md | /Users/koval/dev/Codex/2026-10-03/https-x-com-karpathy-status-2105819303471976479/work/critical-only/cycle-1/verifier.md | 738b24651a0dcd73934ce7e86926ac38ff03e944c0b580812737110c3f9e3ce3 |
| docs/design/source-PLANS.md | /Users/koval/dev/Codex/2026-10-03/https-x-com-karpathy-status-2105819303471976479/work/PLANS.md | fa56b269f332ccd34e8aeb80166903e3e4f31877de2bd8cc93f1d809d906517c |

## Vendored code

Added 2026-10-10. scripts/vendor-prlens.mjs rebuilds the bundle and checks every hash below. src/explico/presentation/map_assets/prlens.lock.json holds the same pins.

The browser bundle replaces unused manifest exports with small shims to remove `node:crypto`.
Explico uses only the rendered SVG and hit-target atlas, not the renderer's asset manifests.
Golden validation uses the unmodified pinned schema before bundling. Python validates each page contract.
The license header remains in the bundle. Rendering checks its recorded hash before embedding it.

Maintainer regression checks use `scripts/verify_prlens_vendor.py` through pytest.
Set `EXPLICO_VENDOR_TARBALLS` and `EXPLICO_VENDOR_NODE_MODULES` to the pinned offline inputs first.
These explicit checks need Node.js. They do not run in the default Python test suite.

| Local file | Source | SHA-256 |
|---|---|---|
| src/explico/presentation/map_assets/prlens.bundle.js | npm @coldtea/pr-lens-renderer 0.3.2 (MIT, license header kept), bundled with esbuild 0.25.10. Tarball SHA-256 c6c7ca978643392574cde90bddaf3031a3bb3d7cf664f86b8a8819e1731638a1. The schema package @coldtea/pr-lens-schema 0.7.0 (MIT, tarball SHA-256 540133ec9b8196a10bb578fe8692e17641dd84161fc3b47800fc207ff523e8b5) and zod 4.6.5 validate the GraphDoc goldens at vendoring time and are not shipped. | 036f2ae251209bf7649b09afcd6d8ac4ace457d2b6023ad9fa4ab83d6f1f80b4 |
