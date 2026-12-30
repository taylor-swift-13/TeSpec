"""Turn the fixed QCP regression's recorded inputs into one-call C mains.

Append a generated main.c to the original translation unit. TESPEC_CELL and
TESPEC_REGION let a recorder map real C addresses back to the archived heap.
The generator never executes the program or reads the recorded return/exit.
An inferred storage layout is a test candidate. Replay must check Require.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from spectest.main_export import (
    PREAMBLE,
    WIDTH,
    Driver,
    Unsupported,
    driver_text,
    global_roots,
    literal,
    pointee,
    spelling,
)
from tools.qcp_regression import active_suite, sha

__all__ = [
    "PREAMBLE",
    "WIDTH",
    "Driver",
    "Unsupported",
    "global_roots",
    "literal",
    "pointee",
    "prepare",
    "spelling",
]


def prepare(runs, out):
    _, roster, refs = active_suite()
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for row in roster:
        key = row["id"]
        folder = runs / key
        job_file, report_file = folder / "job.json", folder / "report.json"
        job = json.loads(job_file.read_bytes())
        report = json.loads(report_file.read_bytes())
        layout = report.get("layout", {})
        source = Path(job["source"])
        bind = refs[key]["bind"]
        if (
            job["function"] != row["function"]
            or (job["spec"] or "") != row["spec"]
            or job["binds"] != [bind]
            or job["qcp"]["execution"] != "inline"
        ):
            raise ValueError(f"unexpected input for {key}")
        item = {
            "id": int(key),
            "function": row["function"],
            "source": str(source),
            "job": str(job_file),
            "report_sha256": sha(report_file),
        }
        for label, path in (("source", source), ("job", job_file)):
            field = label + "_sha256"
            item[field] = sha(path)
            if item[field] != layout.get(
                "original_" + field, report["provenance"][field]
            ):
                raise ValueError(f"stale {label} for {key}")
        manifest.append(item)
        (result,) = report["results"]
        raw = (result.get("instance") or {}).get("initial_memory")
        if raw is None:
            raw = bind.get(
                "memory", result.get("memory_search", {}).get("plan", {}).get("cells")
            )
        if raw is None:
            raise ValueError(f"missing initial memory for {key}")
        path = out / "cases" / key / "main.c"
        try:
            main, assumptions = driver_text(job, result, bind.get("args", {}), raw)
        except Unsupported as exc:
            item["refused"] = str(exc)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(main)
        item.update(
            main=str(path),
            main_sha256=sha(path),
            assumptions=assumptions,
        )
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runs", type=Path, required=True, help="fixed inline batch's runs folder"
    )
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args()
    items = prepare(options.runs.resolve(), options.out.resolve())
    print(f"Generated {sum('main' in x for x in items)} of {len(items)} C mains")
