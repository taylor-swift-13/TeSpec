"""One row per C main. Repeat and loop-budget outcomes never replace the first run."""

import argparse
import csv
import io
import re
import sys
from operator import itemgetter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.depth_study import limited
from tools.benchmark.effect_study import SUITES, check, read, unique

PANEL = Path("paper/evidence/streams-c-main.csv")
KEY = ("suite", "task", "input")
HASHES = ("source_sha256", "main_sha256", "entry_sha256")
IDENTITY = (*KEY, "function", "spec")
ARMS = ("inline", "inline_reason", "modular", "modular_reason")
OUTCOMES = (*ARMS, "paired", "reason", "complete")
TRIALS = ("repeat_paired", "depth_loop_limit", "depth_paired")
FIELDS = (*IDENTITY, "driver", *HASHES, *OUTCOMES, *TRIALS)


def _runs(data, name):
    for suite, folder in SUITES.items():
        with (data / folder / name).open(newline="", encoding="utf-8") as stream:
            for row in csv.DictReader(stream):
                check(row["suite"] == suite, folder)
                yield row


def _additional(data, name):
    rows = read(data / PANEL.parent / name)["inputs"]
    return unique(rows, lambda r: (*r["task"].split("/"), r["input"]))


def render(data: Path) -> bytes:
    """Reconstruct the released table from the audited per-run evidence alone."""
    first = unique(_runs(data, "streams.csv"), itemgetter(*KEY))
    repeat = unique(_runs(data, "streams-repeat.csv"), itemgetter(*KEY))
    callbacks = _additional(data, "streams-callbacks.json")
    depth = _additional(data, "streams-depth.json")
    check(first and first.keys() == repeat.keys(), "repeat inputs")
    check(
        callbacks.keys() == {k for k, r in first.items() if r["entry"] == "callback"},
        "callback mains",
    )
    check(
        depth.keys()
        == {k for k, r in first.items() if r["entry"] == "C" and limited(r, "after_")},
        "loop-budget retries",
    )

    buf = io.StringIO()
    writer = csv.DictWriter(buf, FIELDS, lineterminator="\n")
    writer.writeheader()
    for key in sorted(first):
        r, second = first[key], repeat[key]
        fixed = ("entry", "function", "spec", "limits", *HASHES)
        check(all(r[f] == second[f] for f in fixed), key)
        row = {f: r[f] for f in IDENTITY}
        if key in callbacks:
            # Neither numeric replay observed a C call. Only the recovered
            # main supplies results, and it has no independent repeat.
            call = callbacks[key]
            check(all(call[f] == r[f] for f in ("function", "source_sha256")), key)
            row.update(
                driver="callback_main",
                paired=call["paired"],
                reason=call["reason"],
                complete=int(call["complete"]),
            )
            for arm in ("inline", "modular"):
                row[arm] = call[arm]["status"]
                row[arm + "_reason"] = call[arm]["reason"]
        else:
            check(r["entry"] == "C", key)
            call = r
            row.update(driver="main", repeat_paired=second["after_paired"])
            row.update({f: r["after_" + f] for f in OUTCOMES})
        check(all(re.fullmatch("[a-f0-9]{64}", call[f]) for f in HASHES), key)
        row.update({f: call[f] for f in HASHES})
        if key in depth:
            retry = depth[key]
            check(all(retry[f] == row[f] for f in HASHES), key)
            row.update(
                depth_loop_limit=retry["trial_limit"], depth_paired=retry["paired"]
            )
        writer.writerow(row)
    return buf.getvalue().encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT)
    data = parser.parse_args().data
    (data / PANEL).write_bytes(render(data))
