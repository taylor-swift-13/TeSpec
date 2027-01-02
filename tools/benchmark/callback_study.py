"""Replay archived callback mains with the ordinary, hint-free paired C driver."""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.effects_comparison import check, read, unique
from tools.benchmark.main_study import save, tasks, trial
from tools.qcp_regression import sha

ARCHIVE = ROOT / "regression/qcp-398/callbacks/manifest.json"


def adapt(folder, row):
    """Apply the original -DTARGET binding and supply a freestanding assert."""
    for key in ("parameter", "symbol", "function"):
        check(re.fullmatch(r"[a-zA-Z_]\w*", row[key], re.ASCII), key)
    path = folder / row["archive"]
    check(path.resolve().parent == folder.resolve(), "archive path")
    check(sha(path) == row["archive_sha256"], path)
    header, body = path.read_text().split("\n", 1)
    check(header == "#include <assert.h>", path)
    body, count = re.subn(r"\bTARGET(?=\s*\()", row["function"], body)
    check(count == 1, "expected one TARGET invocation")
    return (
        f"#pragma tespec callback {row['parameter']} {row['symbol']}\n"
        "#define assert(e) ((e) ? (void)0 : __builtin_trap())\n" + body
    )


def match(inputs, archive, *, selected_only=False):
    """Join by source digest, target name and task ID before reading a verdict."""
    rows = unique(read(archive)["inputs"], lambda r: r["id"])
    original = unique(inputs, lambda r: r["id"])
    keys = ([k for k, r in original.items() if r.get("refused") == "callback symbol absent"]
            if selected_only else rows)
    for key in keys:
        check(type(key) is int and key >= 0, "task ID")
        check(key in rows and key in original, (key, "missing callback"))
        row, old = rows[key], original[key]
        check("main" not in old and old.get("refused") == "callback symbol absent", key)
        for field in ("source_sha256", "function"):
            check(old[field] == row[field], (key, field))
        yield old, row


def plan(qcp, archive, out):
    inputs, selected = [], {}
    for old, row in match(read(qcp), archive):
        key = row["id"]
        selected[f"qcp/{key}"] = row
        main = out / "drivers" / f"{key}.c"
        main.parent.mkdir(parents=True, exist_ok=True)
        main.write_text(adapt(archive.parent, row))
        item = dict(old, main=str(main), main_sha256=sha(main))
        del item["refused"]
        inputs.append(item)
    index = out / "drivers.json"
    save(index, inputs)
    return index, selected


def describe(result, row, binary, out):
    """Retain missing arms and distinguish an entry witness from a body VC."""
    task = result["task"]
    (point,) = result["inputs"]
    check(point["capture"] == "ok", (task, point.get("reason")))
    execution = result["paired"]
    check("error" not in execution, (task, execution.get("error")))
    driver = Path(point["driver"])
    entry = driver.with_name("entry.json")
    check(sha(driver) == point["main_sha256"], driver)
    check(sha(entry) == point["entry_sha256"], entry)
    observed = read(entry)
    index = observed["args"][row["parameter"]]
    check(type(index) is int and index > 0, (task, "missing callback"))
    job = Path(execution["job"])
    check(read(job)["binds"] == [dict(id=point["id"], **observed)], job)

    def load(path):
        report = read(path)
        provenance = report["provenance"]
        check(provenance["binary_sha256"] == binary, path)
        check(provenance["source_sha256"] == row["source_sha256"], path)
        check(provenance["job_sha256"] == sha(path.with_name("job.json")), path)
        (case,) = report["results"]
        check(case["id"] == point["id"] and case["arguments"] == observed["args"], path)
        return report, case

    paired, case = load(Path(execution["report"]))
    record = dict(
        row,
        task=task,
        input=point["id"],
        main=driver.relative_to(out).as_posix(),
        main_sha256=point["main_sha256"],
        entry_sha256=point["entry_sha256"],
        **observed,
        paired=case["status"],
        reason=case["reason"],
        same_entry=case["same_entry"],
        complete=bool(case["instance"].get("complete")),
    )
    for mode in ("inline", "modular"):
        verdict = case[mode]
        summary = {"status": verdict["status"], "reason": verdict["reason"]}
        record[mode] = summary
        if mode not in paired["branches"]:
            check(verdict["status"] == "NOT_RUN", (task, mode))
            continue
        branch = paired["branches"][mode]
        check(branch["vc_policy"]["execution_strategy"] == mode, mode)
        _, arm = load(Path(branch["report"]))
        check(
            arm["status"] == verdict["status"] and arm["reason"] == verdict["reason"],
            mode,
        )
        summary.update(
            precondition=arm["precondition_result"],
            original_vcs=len(arm.get("vc_results", [])),
            residual_vcs=arm["residual_vcs"],
            error=arm.get("error"),
        )
    return record


def record(out, archive, digest, selected, results):
    """Extract callback evidence from the same paired jobs as the main table."""
    indexed = unique(results, lambda r: r["task"])
    records = [describe(indexed[task], row, digest, out) for task, row in selected.items()]
    data = {
        "commit": read(archive)["commit"],
        "archive_sha256": sha(archive),
        "binary_sha256": digest,
        "without_hints": True,
        "paired": Counter(r["paired"] for r in records),
        "inputs": records,
    }
    save(out / "callbacks.json", data)
    return data


def run(out, qcp, binary, runtime, archive=ARCHIVE):
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    check(not any(out.iterdir()), "use an empty output directory")
    index, selected = plan(qcp, archive, out)
    groups = tasks(index, None, binary.resolve(), runtime.resolve(), without_hints=True)
    digest = sha(binary)
    check(selected and len(selected) == len(groups), "missing inputs")
    for task, (_, points) in groups:
        ((_, hints),) = points.values()
        check(set(hints) == {"id"}, (task, "unexpected sidecar hints"))
    return record(out, archive, digest, selected, (trial(group, out=out) for group in groups))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    for field in ("qcp", "binary", "runtime"):
        parser.add_argument("--" + field, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(**vars(args))["paired"]))
