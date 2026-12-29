"""Run both cardinality checks on the jobs from contract_regression.py."""

import argparse
import csv
import json
import shutil
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import z3

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from spectest import core
from spectest.auto_route import scoped_prelude
from spectest.contract_branch import checked_branch
from spectest.contract_domain import transfer
from spectest.contract_entry import establish, incompatible_stores
from spectest.contract_image import refute
from spectest.contract_synthesis import synthesize
from spectest.contract_terms import Terms
from tools.contract_regression import check
from tools.contract_review import binding, difference
from tools.qcp_regression import sha


def run(task):
    base, dest, _row = task
    job = json.loads((base / "job.json").read_bytes())
    fixed = next(b for b in job["binds"] if b["id"] == "open")
    free = {"id": "unbound", "check": "function"}
    check(dict(job, binds=[free, dict(fixed, id="fixed", check="function")]), dest)


def replay(folder, name, expected):
    path = folder / (name + ".smt2")
    # Rechecking an exported formula loses the original solver's term
    # order. Give two arithmetic engines the same formula and a shared
    # time budget. A definitive answer (in either direction) ends replay.
    text = path.read_text()
    start = time.monotonic()
    for arithmetic in (None, 2):
        solver = z3.Solver(ctx=z3.Context())
        # Reading SMT-LIB may initialize the solver. Set the engine first.
        if arithmetic is not None:
            solver.set("smt.arith.solver", arithmetic)
        left = 30000 - int((time.monotonic() - start) * 1000)
        if left <= 0:
            break
        solver.set(timeout=min(15000, left) if arithmetic is None else left)
        solver.from_string(text)
        answer = solver.check()
        if answer == expected:
            return
        if answer != z3.unknown:
            raise ValueError(f"replayed {path} as {answer}, expected {expected}")
    raise ValueError(f"undecided replay of {path}, expected {expected}")


@contextmanager
def context(base, job, folder):
    """Reload the export and its dependency scope for each certificate."""
    data = json.loads((folder / "frontend.json").read_bytes())
    c = data["contract"]
    source = Path(job["source"])
    config = core._parse_qcp_config(job, base, source.parent)
    code = core.source_with_local_includes(
        source, config.include_dirs, primary_source=source.read_text(errors="replace")
    )
    imports = core._source_coq_imports(code)
    rules = Terms(data["target_layout"], imports, source, config, {})
    deps = {"qcip_root": str(config.qcip_root), "opaque_imports": imports}
    with scoped_prelude({"vc": deps}, set(), [{"path": str(c), "goal": ""}]):
        yield c, rules


def contradict(c, side):
    broken = dict(c, **{side: []})
    for item in c[side]:
        branch = checked_branch(item)
        facts = ("0 == 1", *branch.facts)
        lo, hi = branch.match.span("pure")
        text = item["text"]
        arm = dict(item, text=text[:lo] + "; ".join(facts) + text[hi:])
        if checked_branch(arm).facts != facts:
            raise ValueError("invalid negative control")
        broken[side].append(arm)
    return broken


def reconstruct(base, job, folder):
    with context(base, job, folder) as (c, rules):
        proof = json.loads(json.dumps(synthesize(c, rules)))
        if synthesize(contradict(c, "ensure"), rules):
            raise ValueError(f"impossible exit received a cover at {folder}")
        return proof


def reconstruct_entry(base, job, folder, proof):
    with context(base, job, folder) as (c, rules):
        raw = (
            {"id": "unbound"}
            if folder.name == "unbound"
            else next(b for b in job["binds"] if b["id"] == "open")
        )
        case = core._job_bind_cases(dict(job, binds=[raw]))[0]
        layout = {
            k: rules.layout[k]
            for k in ("architecture_bits", "byte_order", "memory_rules")
        }
        if not establish(c, case, rules, layout, 2000, expected=proof):
            raise ValueError(f"stale input certificate at {folder}")
        # Search without the old pins, so a failure cannot be attributed to
        # the changed receipt. Every branch now contains a contradiction.
        if establish(contradict(c, "require"), case, rules, layout, 2000):
            raise ValueError(f"impossible entry received a witness at {folder}")
        answer = {"export": sha(folder / "frontend.json"), "proof": proof}
        if conflict := incompatible_stores(c, case, rules, layout, proof):
            answer["conditional_conflict"] = conflict
        return answer


def audit(task):
    base, dest, row = task
    job = json.loads((base / "job.json").read_bytes())
    old, new = (json.loads((d / "report.json").read_bytes()) for d in (base, dest))
    if any(new[k] != old[k] for k in ("source_sha256", "executor_sha256", "function")):
        raise ValueError(f"source or engine changed for {base}")
    out = {k: row[k] for k in ("id", "source", "function", "spec")}
    counts = Counter()
    empty = []
    certificates = {}
    entries = {}
    for r in new["results"]:
        scope = r["id"]
        folder = dest / "contracts" / scope
        ref = "unbound" if scope == "unbound" else "vary"
        if (
            row[ref + "_frontend.json_sha256"]
            and sha(folder / "frontend.json") != row[ref + "_frontend.json_sha256"]
        ):
            raise ValueError(f"export changed for {folder}")
        out[scope + "_function"] = r["status"]
        out[scope + "_pair_replay"] = ""

        def pinned(*models, folder=folder, scope=scope):
            source = json.loads((folder / "frontend.json").read_bytes())["contract"]
            binds = [binding(w, source, representation=False) for w in models]
            return check(
                dict(job, binds=binds),
                dest / ("pinned-" + scope + "-" + str(len(binds))),
            )

        for name in ("unique", "total"):
            item = r.get("checks", {}).get(name, r)
            if name == "unique" and row[ref] != item["relation"]:
                raise ValueError(f"changed uniqueness answer for {folder}")
            key = scope + "_" + name
            out[key] = item["status"]
            out[key + "_reason"] = (
                item["reason"].splitlines()[0] if item["status"] == "UNKNOWN" else ""
            )
            block = item.get("bounds", {}).get("relation", {})
            method = block.get("decision", "")
            if name == "total":
                out[key + "_entry"] = item["entry"]
                out[key + "_method"] = method
                out[key + "_residual"] = (
                    next(iter(block.get("unresolved", [])), "").split("\n")[0]
                    if item["status"] == "UNKNOWN"
                    else ""
                )
            d = folder / name
            if item["entry"] in {"SAT", "UNSAT"}:
                replay(d, "entry", z3.sat if item["entry"] == "SAT" else z3.unsat)
                counts["entry"] += 1
            if "entry_proof" in item:
                if item["entry"] != "SAT":
                    raise ValueError(f"entry decision mismatch at {folder}")
                if scope in entries and entries[scope]["proof"] != item["entry_proof"]:
                    raise ValueError(
                        f"checks used different entry certificates at {folder}"
                    )
                if scope not in entries:
                    entries[scope] = reconstruct_entry(
                        base, job, folder, item["entry_proof"]
                    )
                    counts["constructed"] += 1
                    counts["negative_entry"] += 1
                if name == "total" and item.get("conditional_conflict") != entries[
                    scope
                ].get("conditional_conflict"):
                    raise ValueError(f"failed conflict replay for {folder}")
            if item["status"] not in ("PASS", "FAIL"):
                continue
            if item["entry"] != "SAT":
                raise ValueError(f"missing legal entry at {d}")
            if method == "synthesis":
                cover = block["cover"]
                if (
                    name != "total"
                    or item["status"] != "PASS"
                    or not cover
                    or reconstruct(base, job, folder) != cover
                ):
                    raise ValueError(f"incomplete or stale exit cover at {d}")
                certificates[scope] = {
                    "export": sha(folder / "frontend.json"),
                    "cover": cover,
                }
                counts[method] += 1
                counts["negative_control"] += 1
                continue
            if method == "capacity":
                with context(base, job, folder) as (c, rules):
                    opened = dict(
                        c,
                        ensure=[
                            *c["ensure"],
                            {"text": "PROP[] LOCAL[] SEP[]", "exists": []},
                        ],
                    )
                    proof = json.loads(json.dumps(refute(c, rules)))
                    if (
                        scope != "unbound"
                        or name != "total"
                        or item["status"] != "FAIL"
                        or not proof
                        or proof != block["exclusion"]
                        or refute(contradict(c, "require"), rules)
                        or refute(opened, rules)
                    ):
                        raise ValueError(f"invalid capacity exclusion at {d}")
                empty.append(
                    {
                        "id": row["id"],
                        "scope": scope,
                        "compressed": proof,
                        "export": sha(folder / "frontend.json"),
                    }
                )
                counts[method] += 1
                continue
            if method == "subheap":
                source = json.loads((folder / "frontend.json").read_bytes())["contract"]
                if not block["transport"] or transfer(source) != block["transport"]:
                    raise ValueError(f"invalid resource match at {d}")
                counts["subheap"] += 1
                continue
            if method == "fixed_extension":
                replay(d, "extension", z3.sat)
                counts["extension"] += 1
                continue
            replay(d, "relation", z3.sat if item["status"] == "FAIL" else z3.unsat)
            counts["relation"] += 1
            if name != "total":
                if item["status"] == "FAIL":
                    pair = item["witness"], item["alternative"]
                    difference(*pair)
                    answers = pinned(*pair)
                    if len(answers) != 2 or any(
                        x["relation"] != "ADMITTED" for x in answers
                    ):
                        raise ValueError(f"pair replay failed for {d}")
                    out[scope + "_pair_replay"] = "2"
                    counts["outputs"] += 2
                continue
            if item["status"] == "PASS":
                if (d / "coverage.smt2").exists():
                    replay(d, "coverage", z3.unsat)
                    counts["coverage"] += 1
                continue
            evidence = dest.parent / "evidence" / row["id"] / scope
            evidence.mkdir(parents=True)
            hashes = {}
            for proof, expected in (("candidate", z3.sat), ("extensions", z3.unsat)):
                replay(d, proof, expected)
                counts[proof] += 1
                file = proof + ".smt2"
                shutil.copyfile(d / file, evidence / file)
                hashes[file] = sha(d / file)
            w = item["witness"]
            finding = {"id": row["id"], "scope": scope, "input": w, "sha256": hashes}
            (answer,) = pinned(w)
            if (answer["entry"], answer["relation"]) != ("SAT", "REJECTED"):
                raise ValueError(f"pinned declaration admitted an output for {d}")
            finding["pinned"] = answer["relation"]
            empty.append(finding)
    return (
        out,
        counts,
        empty,
        certificates,
        entries,
    )


def replay_archive(base, dest, archive):
    """Recheck previous model choices even when a new run chose other addresses."""
    entries = json.loads(archive.read_bytes())
    count = 0
    for ident, scopes in entries.items():
        if not ident.isdecimal() or not scopes.keys() <= {"unbound", "fixed"}:
            raise ValueError("invalid declaration or binding label")
        folder = base / ident
        job = json.loads((folder / "job.json").read_bytes())
        for scope, certificate in scopes.items():
            export = dest / ident / "contracts" / scope
            if (
                reconstruct_entry(folder, job, export, certificate["proof"])
                != certificate
            ):
                raise ValueError(f"entry archive differs at {export}")
            count += 1
    print(f"Reconstructed {count} archived entry certificates.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("batch", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument(
        "--replay-entries",
        type=Path,
        metavar="ARCHIVE",
        help="check pinned certificates against an existing run",
    )
    args = p.parse_args()
    base, dest = args.batch.resolve(), args.output.resolve()
    if args.replay_entries:
        return replay_archive(base, dest, args.replay_entries)
    dest.mkdir(parents=True)
    with (base / "contracts.csv").open() as f:
        tasks = [(base / r["id"], dest / r["id"], r) for r in csv.DictReader(f)]
    t = time.monotonic()
    with ProcessPoolExecutor(args.jobs) as pool:
        for _ in pool.map(run, tasks):
            pass
    # Keep transient solver timeouts visible. One serial retry at the
    # original budget for every timed out uniqueness check, regardless of
    # its previous answer. Retain the complete first report.
    for task in tasks:
        _, folder, row = task
        results = json.loads((folder / "report.json").read_bytes())["results"]
        if any(
            r.get("checks", {}).get("unique", r).get("reason")
            == "solver_unknown:timeout"
            for r in results
        ):
            print("serial uniqueness retry", row["id"], flush=True)
            folder.rename(folder.with_name(folder.name + "-first"))
            run(task)
    print(f"{len(tasks)} declarations in {time.monotonic() - t:.2f}s", flush=True)
    counts = Counter()
    rows, holes = [], []
    covers = {}
    entries = {}
    with ProcessPoolExecutor(args.jobs) as pool:
        for row, count, empty, certificates, inputs in pool.map(audit, tasks):
            if inputs:
                entries[row["id"]] = inputs
            if certificates:
                covers[row["id"]] = certificates
            rows.append(row)
            counts.update(count)
            holes.extend(empty)
    print("Replay", counts)
    with (dest / "results.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for name, compressed in (("capacity", True), ("empty", False)):
        subset = [h for h in holes if ("compressed" in h) == compressed]
        (dest / (name + ".json")).write_text(json.dumps(subset, indent=2) + "\n")
    (dest / "entries.json").write_text(
        json.dumps(entries, indent=2, sort_keys=True) + "\n"
    )
    (dest / "covers.json").write_text(
        json.dumps(covers, indent=2, sort_keys=True) + "\n"
    )
    for key in ("unbound", "fixed"):
        print(key, Counter((x[key + "_total"], x[key + "_unique"]) for x in rows))
        print("total", Counter(x[key + "_total_method"] for x in rows))


if __name__ == "__main__":
    main()
