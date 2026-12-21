# Recovered historical evidence

Summary. Twenty missing files and the Stage 6 log were recovered from local branch commits. Current implementation files were preserved.

`recovered.json` maps original commit paths to recovered paths and Git blob hashes. All recorded hashes match the source commits and recovery commit `dbcbe63`. PR #47 (`8b38572`) renamed `prc` to `explico`, and PR #50 (`280fb03`) renamed `explico` to `xplico`, in eight of the recovered files, so those eight no longer match the recorded blobs. Keep the record and the renamed evidence bytes as they are; the [retention policy](../../../HYGIENE-RETENTION.md#historical-hash-records-after-the-prc-to-explico-to-xplico-renames) lists the eight files. PR #50 refreshed the media provenance prompt hashes so all five match their current prompts. Nine other evidence files already have exact copies in current history. The complete source branches remain in the local backup bundle.

These files describe historical work, not current product verification. Stage 6's before and after images have different pixel sizes. Its log's shared capture-size claim is inaccurate. Stage 7's original temporary media directories are absent; its committed report survives.

Current checks and product acceptance are reported in `docs/mvp/STATUS.md`. Recovered HTML is evidence. Do not treat it as a current output.
