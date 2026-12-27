# Checkpoint: intelligent composition engine

Branch `claude/intelligent-composition-engine`, local only, on top of `137c3d5` (the recoverable baseline). Nothing is pushed.
What it does and what was measured: `docs/EDITORIAL_COMPOSITION.md`.

## State on disk (gitignored, private: never commit)

| Path | Content |
|---|---|
| `artifacts/composition/baseline/` | hashes of the references and manual candidates before any change; HTML hashes of the 14 reference compiles; cost of the manual path |
| `artifacts/composition/real/` | composed builds `<name>-<paper>/` with evidence, one summary `.json` each, contact sheets |
| `artifacts/composition/benchmark/` | design memory, `gate.json`, `holdout.json`, `scaling.json`, `resources-*.json` |
| `artifacts/composition/calibration/` | balance and integrity of the approved references |
| `artifacts/composition/tools/` | `chain.sh` and its logs; `reg/_done` lists finished steps with their exit codes |

## Resume

```bash
bash artifacts/composition/tools/chain.sh
```

It skips finished builds (same engine sources and content) and finished test files. Without that folder:

```bash
.venv/bin/python scripts/composition_validate.py
```

```bash
.venv/bin/python -m pytest tests/test_composition_core.py tests/test_composition_controls.py tests/test_composition_stress.py tests/test_composition_candidate.py
```

```bash
for s in train gate holdout scaling; do .venv/bin/python scripts/composition_benchmark.py $s || break; done
```

Return to the state before this work: `git switch claude/charming-archimedes-2guzc9`.

## Rules that still apply

QA stays REPORT_ONLY. Do not tune anything on the held-out families (`tests/fixtures/composition/holdout.json` freezes them). One renderer at a
time; a work folder is locked by the session that uses it. `artifacts/candidates/` is read, never written.
