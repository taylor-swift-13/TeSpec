"""Materialize one shared input from the checked CN–QCP plan in a fresh folder."""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.benchmark.catalog import (
    BENCH,
    ROOT,
    check_catalog,
    load_current_plan,
    read,
    require,
    sha256,
)
from tools.benchmark.organize_tespec_routes import inputs, make_test_job


def export(pair_id, case_id, folder, strategy="inline"):
    _, pairs, cases = check_catalog()
    pair = next((p for p in pairs if p["pair_id"] == pair_id), None)
    row = next(
        (c for c in cases if (c["pair_id"], c["case_id"]) == (pair_id, case_id)), None
    )
    require(pair and row, "No such pair and input in the main suite")
    group = pair["group"]
    base = BENCH / "programs" / group
    plan, _ = load_current_plan(base / "evaluation-plan.json")
    _, _, idx, _, n = row["plan_pointer"].split("/")
    case = plan["pairings"][int(idx)]["cases"][int(n)]
    tasks, links, _ = inputs(group)
    key = (pair["qcp_variant"], case_id, strategy)
    require(
        pair["cn_variant"] in links[key] and case["id"] == case_id,
        "Input association changed",
    )
    variants = read(base / "manifest.json")["variants"]
    variant = next(v for v in variants if v["id"] == pair["cn_variant"])
    cn = read(ROOT / variant["manifest"])["files"]["cn"]
    source = ROOT / cn["path"]
    require(sha256(source) == pair["cn_sha256"], "Changed CN source")
    # Render the declared plan body. Historical instrumentation adapters
    # can differ, so this export never imports an old execution verdict.
    prefix = re.split(
        r"\nint main\s*\(", source.read_text(encoding="utf-8"), maxsplit=1
    )[0]
    harness = (
        prefix
        + "\nint main(void) /*@ ensures return == 0i32; @*/ { "
        + case["cn_body"]
        + " return 0; }\n"
    )
    folder.mkdir(parents=True, exist_ok=False)
    driver = folder / "fulminate.cn.c"
    driver.write_text(harness, encoding="utf-8")
    job, _, _, _ = make_test_job((key, tasks[key]), folder)
    metadata = {
        "suite": "cn-qcp",
        "pair": pair,
        "input": row,
        "plan_case": case,
        "cn_include_dirs": [str(ROOT / x) for x in cn.get("include_dirs", [])],
        "cn_harness_sha256": sha256(driver),
        "job_sha256": sha256(job),
        "execution": strategy,
    }
    (folder / "pair.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pair_id")
    parser.add_argument("case_id")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strategy", choices=("inline", "modular"), default="inline")
    args = parser.parse_args()
    try:
        export(args.pair_id, args.case_id, args.output.resolve(), args.strategy)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
