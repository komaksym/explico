# System View flight test: swarm-deploy#116

This folder records the first System View board. The pull request is [swarm-deploy/swarm-deploy#116](https://github.com/swarm-deploy/swarm-deploy/pull/116), "Add shared faults package and structured compose errors".

`board.py` is the source for `board.json`. Edit the Python file and regenerate the JSON. The six scenes cover the title, two part maps, the error path, added tests, and the outro. The page shows scene receipt links and a separate diff-line link for each test list item.

The loader uses three typed errors for the main Compose file. A read failure gives `ReadComposeError`, invalid YAML gives `ParseComposeError`, and schema or service-linking issues give `ValidateComposeError`. Missing referenced env files, configs, and secrets still return I/O errors.

From the repository root, use the recorded map and the infographic at the path below. The infographic follows the board's `storyboard-flow` brief and shows `init job check → compose loader → compose errors`.

```sh
FLIGHT=docs/flight-tests/system-view-swarm-deploy-116
MAP=tests/data/trustworthiness/swarm-116/map.json
BOARD="$FLIGHT/board.json"
PNG="$FLIGHT/infographic/infographic.png"
OUT=artifacts/system-view-swarm-deploy-116

uv run --locked python "$FLIGHT/board.py"
uv run --locked explico board check "$BOARD" --map "$MAP"
uv run --locked explico explain --source 'github:swarm-deploy/swarm-deploy#116' \
  --map "$MAP" --board "$BOARD" --voice none --infographic "$PNG" --out "$OUT"
```

`tests/test_e2e_infographic.py` generates a separate candidate and runs the same CLI path against the recorded map.

See [ADR 0002](../../adr/0002-system-view-as-a-second-explanation-level.md) for the decision and its open gaps.
