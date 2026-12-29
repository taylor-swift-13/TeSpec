# CN runtime trials on FormalEval

Each input induces two runs. The first uses the published CN declaration and implementation. The second appends `false;` to the target's postcondition after the existing obligations. Both runs use the same call and allocation plan. A **detected** input completes the first run and reaches the injected assertion in the second. An earlier failed check, a compiler error or a signal cannot establish detection.

| Available steps | Detected inputs / 273 | Tasks with a detection / 110 | Tasks with all sampled inputs detected / 110 |
|---|---:|---:|---:|
| Native CN | 80 | 35 | 35 |
| Native CN and integer ghost arguments | 82 | 36 | 36 |
| Generated C repair | 81 | 36 | 35 |
| Integer ghost arguments and generated C repair | 143 | 55 | 54 |

The four rows share inputs. The last row uses explicit ghost arguments wherever their projection was unique and retries generated C only after compilation failure. It selects the resulting trial regardless of its verdict. The other 130 inputs comprise 100 link failures, 13 abnormal exits, 7 ownership leak checks on the original declaration, 4 compilation failures, 4 signals and 2 instrumentation failures. The seven leak checks occur in three tasks. Their controls also fail at the injected contradiction, so counting the controls alone would give 150.

## Offline check

From the TeSpec root, run the following command with Python 3.10 or later. The check uses only the standard library.

```sh
python3 -I tools/benchmark/audit_runtime.py
```

[The manifest](manifest.json) records file digests and counts. [The trial table](runtime.jsonl) contains 590 pairs, one per measured `(task, id, variant)`. Each row carries separate hashes for the harness, generated unit, executable, report and edit log of each side, as available. The `negative_` prefix refers to the added postcondition. `negative_target` means the target function failed a postcondition check. `negative_false` also requires the recorded line to be the unique injected assertion in that function. `task_occurrences` counts a task once per outcome seen on its inputs, so a task can contribute to multiple columns.

| Variant | Pairs | Eligibility |
|---|---:|---|
| `cn` | 273 | All sampled inputs |
| `repaired` | 149 | Both native generated units failed to compile |
| `ghost_native` | 85 | A unique integer tuple follows from the input projection |
| `ghost_repaired` | 83 | Both annotated units failed to compile |

For integer ghosts the projection takes top-level linear comparisons, bounds from owned contiguous cells and equalities at indices proved inside those bounds. The solver looks for a second distinct tuple. When that search is unsatisfiable, the driver passes the first tuple with native CN syntax. Fulminate still checks the precondition. The remaining inputs comprise 150 without ghosts, 34 with non-integer ghosts and 4 with inconsistent projected facts.

The repair trial assigns fresh identifiers to malformed ghost tags, resolves forwarding against generated precondition locals, parenthesizes registration in a loop initializer and materializes the corresponding loop variable address. It leaves ambiguous references unresolved. The build links the standard CN runtime with no helper implementations. Each retry records the source report and replays its edits against the original generated C. The offline audit checks the links and the archived statistics. The full audit below additionally reads the logs, drivers, generated C and executables.

## Native build

[Toolchain metadata](toolchain.json) records CN [b4a2f009](https://github.com/rems-project/cn/tree/b4a2f009234d9c80380dbf95a9b2325e36a4705d), Cerberus [c8c085d4](https://github.com/rems-project/cerberus/tree/c8c085d4714ae17095b2e1202fa33c5545d98df1), tool versions, package versions and runtime hashes. The recorded macOS arm64 build used OCaml 4.14.1, an isolated opam switch, Dune's release profile and Apple Clang 21. The CN command-line solver and the Python Z3 library use separate installations.

Start from the TeSpec root with OCaml 4.14.1, opam, GMP development headers, pkg-config, git, make, clang and Python 3 with pip available. Set `PKG_CONFIG_PATH`, `CPATH` and `LIBRARY_PATH` if GMP is in a private prefix. [The initializer](build.sh) creates a fresh directory outside TeSpec, installs the pinned dependencies there, fetches the two upstream revisions and writes `activate` and a local `receipt.json`. The receipt includes absolute executable paths for validation. The archive retains the digest of that machine-specific receipt and omits its paths.

```sh
work=$(mktemp -d)
bash benchmark/formaleval/runtime/build.sh "$work/cn-lab"
python3 -m venv "$work/python"
source "$work/python/bin/activate"
python -m pip install 'z3-solver==4.13.3.0' 'pycparser>=2.22,<3'
source "$work/cn-lab/activate"
cn --version
```

## Reproduce the paired runs

Set `FORMAL_EVAL` to the FormalEval checkout containing `input/humaneval` and `c_verifier_references/cn/manifest.json`. The following commands compile and execute the CN implementations and their controls. Use a fresh output directory.

```sh
out="$work/runs"
receipt="$CN_LAB/receipt.json"
python tools/benchmark/formaleval_cn.py "$out/cn" --root "$FORMAL_EVAL" --receipt "$receipt" --jobs 2
python tools/benchmark/formaleval_repair.py "$out/cn" "$out/repaired" --receipt "$receipt" --jobs 2
python tools/benchmark/formaleval_ghost.py "$out/cn" "$out/ghost" --root "$FORMAL_EVAL" --receipt "$receipt" --jobs 2
python tools/benchmark/formaleval_runtime.py "$out" "$out/runtime.jsonl" --root "$FORMAL_EVAL" --receipt "$receipt"
```

The final command recomputes the projection, compares both drivers to the expected source, replays each recorded edit, validates stage commands and artifact hashes, and locates the failing control assertion. Report digests include elapsed times and local paths. Compare outcomes by task, input and variant across machines.
