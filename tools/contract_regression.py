"""Check declaration queries on prototypes and a frozen QCP corpus without executing C."""

import argparse
import csv
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from spectest.core import bundled_qcip_root, bundled_qcp_binary, run_job
from tools.qcp_regression import ACTIVE, EXAMPLES, active_suite, prepare, sha


def check(job, path):
    path.mkdir(parents=True, exist_ok=False)
    source = path / "job.json"
    source.write_text(json.dumps(job, indent=2) + "\n")
    report = run_job(source, path)
    for item in report["results"]:
        if item["execution"] != "NOT_RUN":
            raise ValueError("unexpected body execution")
    return report["results"]


def proposals():
    def cell(v):
        return [{"address": 4096, "type": "int", "value": v}]

    for v in (-(2**31), -1, 0, 1, 7, 2**31 - 1):
        w = v + 1 if v < 2**31 - 1 else v - 1
        for ret, final in ((v, cell(v)), (w, cell(v)), (v, cell(w)), (v, [])):
            yield {"memory": cell(v), "outcome": {"return": ret, "memory": final}}


def controlled(root, binary):
    predictions = {"read": {0}, "weak": {0, 2}, "lost": {3}}
    for fn, allowed in predictions.items():
        binds = [
            dict(x, expect="admit" if i % 4 in allowed else "reject")
            for i, x in enumerate(proposals())
        ]
        job = {
            "query": "contract",
            "function": fn,
            "source": str(ROOT / "examples/contracts/observations.c"),
            "qcp": {"binary": str(binary)},
            "binds": binds,
        }
        rows = check(job, root / fn)
        if len(rows) != len(binds) or any(x["status"] != "PASS" for x in rows):
            raise ValueError(f"unexpected membership in {fn}")
        print(fn, Counter(x["relation"] for x in rows))


def variants(binding):
    """Change just one observable. The original footprint order is irrelevant."""
    result = binding["outcome"]
    if type(result["return"]) is int:
        yield binding | {
            "id": "flip_return",
            "outcome": result | {"return": result["return"] ^ 1},
        }
    cells = sorted(result["memory"], key=lambda c: c["address"])
    if cells:
        yield binding | {"id": "drop_cell", "outcome": result | {"memory": cells[1:]}}
        if type(cells[0]["value"]) is int:
            first = cells[0] | {"value": cells[0]["value"] ^ 1}
            yield binding | {
                "id": "flip_cell",
                "outcome": result | {"memory": [first, *cells[1:]]},
            }


def obstacle(result):
    """Preserve the original binding error separately from the transfer failure."""
    if result["relation"] != "UNKNOWN":
        return ""
    reason = result["reason"]
    if reason.startswith("unsupported_binding_type:"):
        typed = result.get("constructor_error", "")
        product = result.get("product_error", "").removeprefix(
            "unsupported_product_context:"
        )
        if typed.startswith(("function_valued_alias:", "higher_order_binding:")):
            return typed
        if product and product != "ambiguous_or_missing_product_signature":
            return product
    if reason == "incomplete_constructor_cover":
        gaps = result.get("constructor_cover", {}).get("unresolved", ())
        return gaps[-1] if gaps else "uncovered_constructor_shapes"
    return reason


def one(task):
    row, job, reference, observation, root = task
    folder = root / row["id"]
    # External bodies have no interpretation in a declaration query.
    fixed = {k: v for k, v in reference["bind"].items() if k != "externals"}
    qcp = {k: job["qcp"][k] for k in ("binary", "include_dirs", "qcip_root")}
    binds = [dict(fixed, id="open"), dict(fixed, id="vary", vary="outcome")]
    binds.append({"id": "unbound", "vary": "outcome"})
    if observation is not None:
        binds.append({**fixed, **observation, "id": "observed"})
        binds.extend(variants(binds[-1]))
    results = check({**job, "query": "contract", "binds": binds, "qcp": qcp}, folder)
    item = {k: row[k] for k in ("id", "source", "function", "spec")}
    for result in results:
        kind = result["id"]
        if kind in ("vary", "unbound") and result["relation"] == "ADMITTED":
            first, other = result["witness"], result["alternative"]
            if any(
                json.dumps(first[k], sort_keys=True)
                != json.dumps(other[k], sort_keys=True)
                for k in ("initial_bytes", "args", "values", "require_branch")
            ):
                raise ValueError(f"entry changed for {row['id']}")
            if first.get("globals") != other.get("globals"):
                raise ValueError(f"global addresses changed for {row['id']}")
            if all(
                json.dumps(first[k]) == json.dumps(other[k])
                for k in ("return_value", "final_bytes")
            ):
                raise ValueError(f"missing difference for {row['id']}")
            (folder / (kind + ".json")).write_text(
                json.dumps([first, other], indent=2) + "\n"
            )
        out = folder / "contracts" / kind
        if kind == "unbound":
            item["unbound_relations"] = len(result.get("inductive_relations", {}))
            item["unbound_product_arrays"] = len(result.get("product_arrays", {}))
            item["unbound_obstacle"] = obstacle(result)
            item["unbound_ground_checks"] = result.get("finite_models", {}).get(
                "checked", 0
            )
            item["unbound_order_keys"] = len(result.get("ordered_dependencies", ()))
            item["unbound_operators"] = result.get("symbolic_constraints", {}).get(
                "operators", 0
            )
            info = result.get("functional_dependencies", {})
            item["unbound_folds"] = len(result.get("predicate_invariants", {}))
            item["unbound_dependencies"] = len(info.get("rules", ())) + len(
                info.get("order", {})
            )
            item["unbound_constructor_shapes"] = result.get(
                "constructor_cover", {}
            ).get("shapes", 0)
            item["unbound_global_objects"] = (
                len(
                    json.loads((out / "frontend.json").read_bytes())["contract"].get(
                        "globals", []
                    )
                )
                if (out / "frontend.json").is_file()
                else 0
            )
        eligibility = result["core"]
        item[kind + "_core"] = int(eligibility["eligible"])
        item[kind + "_core_reason"] = eligibility["reason"] or ""
        item[kind + "_entry"] = result["entry"]
        item[kind] = result["relation"]
        bounds = result.get("bounds", {})
        for stage, suffix in (("entry", "_entry"), ("relation", "")):
            report = bounds.get(stage, {})
            key = kind + suffix
            item[key + "_decision"] = report.get("decision", "")
            item[key + "_partial"] = int(bool(report.get("unresolved")))
        item[kind + "_reason"] = (
            result["reason"] if result["relation"] == "UNKNOWN" else ""
        )
        for name in ("frontend.json", "entry.smt2", "relation.smt2"):
            path = out / name
            item[kind + "_" + name + "_sha256"] = sha(path) if path.is_file() else ""
    return item


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--binary", type=Path, default=bundled_qcp_binary())
    p.add_argument("--runtime", type=Path, default=bundled_qcip_root())
    p.add_argument("--examples", type=Path, default=EXAMPLES)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--prototypes-only", action="store_true")
    p.add_argument(
        "--declarations-only",
        action="store_true",
        help="omit all archived execution observations and their mutations",
    )
    args = p.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    controlled(root, args.binary.resolve())
    if args.prototypes_only:
        return
    manifest, rows, refs = active_suite()
    obs = {}
    if not args.declarations_only:
        obs = json.loads((ACTIVE / "observations.json").read_text())
        with (ACTIVE / "results.csv").open() as f:
            previous = {x["id"]: x for x in csv.DictReader(f)}
        if set(obs) != {k for k, v in previous.items() if v["inline_complete"] == "1"}:
            raise ValueError("observations do not match completed inputs")
    tasks = prepare(manifest, rows, args.examples, args.binary, args.runtime)
    queries = [(r, j, refs[r["id"]], obs.get(r["id"]), root) for r, j in tasks]
    with ProcessPoolExecutor(args.jobs) as pool:
        data = list(pool.map(one, queries))
    # Use the same single retry as the downstream cardinality audit. Preserve
    # the original evidence and never select a result by a prior verdict.
    for i, row in enumerate(data):
        if any(
            row.get(k + "_reason") == "solver_unknown:timeout"
            for k in ("vary", "unbound")
        ):
            folder = root / row["id"]
            print("serial uniqueness retry", row["id"], flush=True)
            folder.rename(folder.with_name(folder.name + "-first"))
            data[i] = one(queries[i])
    with (root / "contracts.csv").open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for d in data for k in d)),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(data)
    for action in ("flip_return", "flip_cell", "drop_cell"):
        print(action, Counter((x["observed"], x[action]) for x in data if action in x))
    print("Open outcomes", Counter(x["open"] for x in data))
    pairs = {}
    for key in ("vary", "unbound"):
        print(key, Counter(x[key] for x in data))
        pairs[key] = {
            row["id"]: json.loads((root / row["id"] / (key + ".json")).read_text())
            for row in data
            if row[key] == "ADMITTED"
        }
    (root / "variations.json").write_text(json.dumps(pairs, indent=1) + "\n")
    if args.declarations_only:
        return
    print(
        "Observations",
        Counter(
            (x.get("observed", "absent"), previous[x["id"]]["inline"]) for x in data
        ),
    )


if __name__ == "__main__":
    main()
