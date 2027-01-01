"""The prefix ablation must preserve the complete cold proof workload."""

import unittest
from copy import deepcopy
from hashlib import sha256

from tools.benchmark import prefix_replay as replay

digest = replay.digest
BINARY = digest("engine")


def example():
    candidates, selected = [], []
    for group in ("A", "B"):
        head = [group, digest(group)]
        for i in range(5):
            task = group + str(i)
            row = {
                "task": task,
                "input": "x",
                "runtime_sha256": digest("runtime"),
                "compiler_sha256": digest("coqc"),
                "dependencies": [head, [task, digest(task)]],
                "support": [["Lib", digest("library")]],
                "goal": ["goal", digest(["program", task])],
                **{
                    k + "_sha256": digest([k, task])
                    for k in ("main", "entry", "goal", "proof", "receipt")
                },
            }
            candidates.append(row)
        selected.extend(
            sorted(
                candidates[-5:], key=lambda r: sha256(r["task"].encode()).hexdigest()
            )[:4]
        )

    samples = []
    for n, enabled in enumerate((False, True, True, False), 1):
        commands, checks = [], []
        for i, r in enumerate(selected):
            head, leaf = r["dependencies"]
            units = [head, leaf] if not enabled or i in (0, 4) else [leaf]
            if i == 0:
                units += r["support"]
            for unit in units + [r["goal"]]:
                commands.append([*unit, digest(["log", unit])])
            checks.append([r["receipt_sha256"], r["compiler_sha256"], commands[-1][-1]])
        samples.append(
            {
                "enabled": enabled,
                "commands": commands,
                "checks": checks,
                "wall_seconds": n,
                "cpu_seconds": n * 2,
            }
        )
    datasets = sorted([digest("first"), digest("second")])
    manifest = digest("manifest")
    return {
        "schema": replay.SCHEMA,
        "binary_sha256": BINARY,
        "datasets": datasets,
        "manifest_sha256": manifest,
        "inputs_sha256": digest([BINARY, manifest, datasets, candidates]),
        "candidates": candidates,
        "tasks": [r["task"] for r in selected],
        "samples": samples,
        "summary": {
            k: {"compilations": v, "wall_seconds": 2.5, "cpu_seconds": 5}
            for k, v in (("disabled", 25), ("enabled", 19))
        },
    }


class PrefixReplayTests(unittest.TestCase):
    def test_distinct_closures_and_all_goals(self):
        record = example()
        self.assertEqual(replay.audit(record, BINARY), record["summary"])
        rows = replay.select(record["candidates"])
        # Another name for a closure does not buy a second sample.
        duplicate = dict(rows[0], task="extra")
        self.assertEqual(
            {r["goal"][1] for r in rows},
            {r["goal"][1] for r in replay.select([duplicate, *rows])},
        )

    def test_a_full_closure_does_not_populate_its_terminal_prefix(self):
        first = example()["candidates"][0]
        second = dict(
            first, dependencies=first["dependencies"] + [["tail", digest("tail")]]
        )
        self.assertEqual(
            list(replay._expected([first, second], True)).count(
                first["dependencies"][-1]
            ),
            2,
        )

    def test_evidence_changes_are_rejected(self):
        record = example()
        with self.assertRaises(ValueError):
            replay.audit(record, digest("other engine"))
        for change in (
            lambda r: r["tasks"].reverse(),
            lambda r: r["datasets"].pop(),
            lambda r: r["candidates"][0].update(main_sha256=digest("other main")),
            lambda r: r["samples"].pop(),
            lambda r: r["samples"][1].update(enabled=False),
            lambda r: r["samples"][2].update(cpu_seconds=float("nan")),
            lambda r: r["samples"][0]["commands"].pop(0),
            lambda r: r["samples"][2]["commands"].pop(-1),
            lambda r: r["samples"][1]["commands"][0].__setitem__(2, digest("changed")),
            lambda r: r["samples"][3]["checks"].pop(),
            lambda r: r["samples"][1]["checks"][0].__setitem__(1, digest("compiler")),
            lambda r: r["summary"]["enabled"].update(compilations=18),
            lambda r: r.pop("summary"),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                altered = deepcopy(record)
                change(altered)
                replay.audit(altered, BINARY)
