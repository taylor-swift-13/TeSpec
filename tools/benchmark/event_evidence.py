"""Reconstruct paired first events from the public evidence or a fresh run.

Offline, use only the grouping, order and target layouts from the event
archive. Rebuild the C drivers, specialized terms, obligations, receipts and
summary using the separately audited entry evidence. Only --coverage confirms
which batches actually ran and whether both live reports held these receipts.
--runtime rechecks event order in Rocq. With --coverage it also rechecks
the prerequisites. Only --executor launches new Require probes.
"""

import argparse
import csv
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_first_event as event
from spectest import auto_safety as safety
from spectest.core import bundled_qcip_root, specialize_entry_source
from spectest.execution_pair import _same_entry
from spectest.layout import validated_layout
from spectest.safety_entry import _digest
from tools.benchmark import access_refutations, check_prefix
from tools.benchmark import denial_evidence as denial
from tools.benchmark import realization_evidence as realized
from tools.benchmark.denial_evidence import canonical
from tools.benchmark.effects_comparison import check, read, sha

ARMS = realized.access.ARMS


def observation(work, report, point, branches, diagnostic):
    """Recompute both terms from the frozen C source and the actual capture."""
    key = point["id"]
    inputs = work / "inputs" / key
    entry = read(inputs / "entry.json")
    cases = {arm: branches[arm][key] for arm in ARMS}
    check(
        inputs.resolve().is_relative_to(work.resolve())
        and _same_entry(cases["inline"], cases["modular"]) is True
        and canonical(point["arguments"]) == canonical(entry["args"]),
        (key, "different call entries"),
    )
    original = realized.inspect(work, report, point, branches, diagnostic)
    access = access_refutations.observe(work, report, point, branches, diagnostic)
    if diagnostic["kind"] == "denied_access":
        check(set(access) == set(ARMS), (key, "missing Require proof"))
    source = ROOT / original["source"]
    items = {}
    for arm, case in cases.items():
        path = Path(report["branches"][arm]["report"])
        branch = read(path)
        provenance = branch["provenance"]
        check(
            branch["function"] == report["function"]
            and Path(branch["source"]).resolve() == source
            and sha(source) == provenance["source_sha256"]
            and canonical(case["arguments"]) == canonical(entry["args"])
            and canonical(case["bindings"]) == canonical(point["bindings"])
            and "safety_check" in case
            and canonical(case["safety_check"])
            == canonical(point[arm]["safety_check"]),
            (key, arm, "changed branch or receipt"),
        )
        if diagnostic["kind"] == "safety_vc":
            native = safety._context(case, report["function"])
            witness, proof = safety.safety_vc(case, native, report["function"])
            check(
                canonical(witness) == canonical(diagnostic["witness"])
                and safety.digest(proof) == diagnostic["program_sha256"],
                (key, arm, "different original safety obligation"),
            )
        items[arm] = event.item(branch, case)
    paired = event.paired(point["inline"], point["modular"], point["same_entry"])
    check(
        paired["status"] == "REFUTED"
        and canonical(paired) == canonical(point["prefix_safety"]),
        (key, "missing or inconsistent paired event"),
    )
    return {
        "task": work.name,
        "function": report["function"],
        "main": inputs / "main.c",
        "original": original,
        "diagnostic": diagnostic,
        "access": access,
        "cases": cases,
        "items": items,
        "paired": paired,
    }


def prerequisites(folder, evidence, *, runtime=None, executor=None):
    """Audit the denial, realization and local-access chain once per panel."""
    series = folder.name
    files = {
        "legacy": folder / "legacy.json",
        "denials": evidence / f"{series}-denials.json",
        "realized": evidence / f"{series}-realized.json",
        "access_entries": evidence / f"{series}-access-entries.json",
    }
    with (folder / "legacy.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    diagnostics = read(files["denials"])
    full = read(files["realized"])
    access = read(files["access_entries"])
    parents = access["receipts"]
    # This audit verifies the published source/entry witnesses, full
    # diagnostic table, replayed C prefix, and each Require proof batch.
    review = access_refutations.audit(
        folder,
        evidence,
        {key: dict.fromkeys(ARMS, rec) for key, rec in parents.items()},
        runtime=runtime,
        executor=executor,
    )
    check(
        full["schema"] == "tespec-paired-realizations/v1"
        and full["arms"] == list(ARMS)
        and not access["one_sided"]
        and not access["summary"]["uncovered"]
        and canonical(review) == canonical(access),
        "unmatched prerequisite evidence",
    )
    if runtime:
        realized.audit(rows, diagnostics["receipts"], full["records"], runtime)
    return (
        rows,
        diagnostics,
        full["records"],
        parents,
        {name: sha(path) for name, path in files.items()},
    )


def source_item(key, function, original, diag, parent, runtime):
    """Translate the specialized C body without consulting the event archive."""
    prior = original["receipt"]
    entry = json.loads(original["capture"])
    args = entry["args"]
    logical = prior["entry"].get("bindings", {})
    bindings = {name: value for name, value in logical.items() if name not in args}
    path = (ROOT / original["source"]).resolve()
    check(path.is_relative_to(ROOT / "benchmark/programs"), "foreign C unit")
    unit, _ = specialize_entry_source(
        path.read_text(), function, bindings, argument_bindings=args
    )
    check(
        safety.digest(unit) == diag["source_sha256"] == prior["source_sha256"],
        (key, "changed specialized source"),
    )
    ctx = {
        "generated_source": str(path),
        "vc": {"qcip_root": str(runtime or bundled_qcip_root())},
    }
    functions, _ = event.parsed_functions(ctx, unit)
    tree = event._Translate().tree(functions[function], args)
    # realized.audit compared the complete replay to an independent
    # interpretation of this source, including argument slots and frames.
    replay = prior["replay"]
    bound = {
        "arguments": args,
        "bindings": bindings,
        "private": replay["private"],
        "frame": replay["frame"],
    }
    access = diag["kind"] == "denied_access"
    check((parent is not None) == access, (key, "wrong proof parent"))
    return {
        "id": key,
        "source_sha256": safety.digest(unit),
        "input_sha256": _digest(bound),
        "parent_sha256": _digest(parent if access else prior),
        "compiler_sha256": diag["compiler_sha256"],
        "prelude_sha256": diag["prelude_sha256"],
        "claim": "denied_local_access" if access else "signed_overflow",
        "operation": replay["operation"],
        "tree": tree,
        "own": bound["private"],
        "frame": bound["frame"],
    }


def archive_plan(saved, key, arm):
    """Read batch membership and ABI only. Never submit archived terms."""
    links = saved["records"][key]["arms"]
    check(set(links) == set(ARMS), (key, "missing arm"))
    index = links[arm]["batch"]
    check(type(index) is int and 0 <= index < len(saved["batches"]), "batch index")
    group = saved["batches"][index]
    digest = group["layout_sha256"]
    check(digest in saved["layouts"], (key, "missing batch layout"))
    layout = saved["layouts"][digest]
    check(_digest(layout) == digest, (key, "changed batch layout"))
    return group["inputs"], layout


def plans(key, sample, live, saved):
    """Bind a shared, validated layout and a separate partition for each arm."""
    layout = None
    groups = {}
    for arm in ARMS:
        if live is not None:
            case = live["cases"][arm]
            batch, abi = case["safety_check"]["batch"], case["target_layout"]
        else:
            batch, abi = archive_plan(saved, key, arm)
        validated_layout(abi)
        check(
            abi["architecture_bits"] == 32
            and abi["byte_order"] == "big"
            and abi["memory_rules"] == "naive_C_Rules"
            and (layout is None or canonical(abi) == canonical(layout)),
            (key, "different or unsupported layout"),
        )
        layout, groups[arm] = abi, batch
    sample.update(layout=layout, groups=groups, live=live)


def samples_from(rows, expected, originals, parents, runtime, *, live=None, saved=None):
    """Use the same reconstructed terms for online and offline verification."""
    index = {
        "entry_" + r["qcp_input_id"]: r for r in rows if r["latest_paired"] == "CRASH"
    }
    reported = live if live is not None else saved["records"]
    check(
        index.keys() == expected.keys() == originals.keys() == reported.keys(),
        "different CRASH population",
    )
    # driver_texts regenerates each main from the paired CN body, rejects
    # mismatched target functions and checks both body and main digests.
    drivers = check_prefix.driver_texts(index, originals, originals)
    samples = {}
    for key, record in originals.items():
        row, diag = index[key], expected[key]
        function = row["qcp_function"]
        check(
            row["latest_same_entry"] == "True"
            and all(row["latest_" + arm] == "CRASH" for arm in ARMS),
            (key, "not a shared stop"),
        )
        item = source_item(key, function, record, diag, parents.get(key), runtime)
        task = safety.digest(record["source"])[:16] + "_" + function
        observed = None
        if live is not None:
            observed = live[key]
            check(
                task == observed["task"]
                and function == observed["function"]
                and drivers[key].encode() == observed["main"].read_bytes()
                and canonical(diag) == canonical(observed["diagnostic"])
                and canonical(record) == canonical(observed["original"])
                and all(
                    canonical(item) == canonical(observed["items"][a])
                    and canonical(parents.get(key))
                    == canonical((observed["access"] or {}).get(a))
                    for a in ARMS
                ),
                (key, "different C call, entry, or proof parent"),
            )
        sample = {
            "task": task,
            "function": function,
            "item": item,
            "original": record,
            "diagnostic": diag,
            "main_sha256": safety.digest(drivers[key]),
        }
        plans(key, sample, observed, saved)
        samples[key] = sample
    return samples


def check_batches(samples, runtime=None):
    """Rebuild every receipt. A shared proof needs identical terms and ABI."""
    proofs, indices, layouts = [], {}, {}
    links = {k: {} for k in samples}
    views = {k: {} for k in samples}
    for arm in ARMS:
        seen = set()
        for key, sample in sorted(samples.items()):
            if key in seen:
                continue
            batch = sample["groups"][arm]
            check(
                isinstance(batch, list)
                and all(type(k) is str for k in batch)
                and key in batch
                and 0 < len(set(batch)) == len(batch) <= 16
                and not seen.intersection(batch)
                and set(batch) <= samples.keys()
                and all(samples[k]["groups"][arm] == batch for k in batch)
                and all(samples[k]["task"] == sample["task"] for k in batch)
                and all(
                    canonical(samples[k]["layout"]) == canonical(sample["layout"])
                    for k in batch
                ),
                (key, arm, "broken event batch"),
            )
            items = [samples[k]["item"] for k in batch]
            result = {
                "compiler_sha256": items[0]["compiler_sha256"],
                "prelude_sha256": items[0]["prelude_sha256"],
                "assumptions": [],
                "goal_sha256": safety.digest(safety.HEADER),
                "program_sha256": safety.digest(event.program(items)),
            }
            layout = sample["layout"]
            layouts[_digest(layout)] = layout
            proof = dict(inputs=batch, layout_sha256=_digest(layout), **result)
            identity = canonical(proof)
            if identity not in indices:
                if runtime:
                    vc = {"qcip_root": str(runtime.resolve())}
                    group = [
                        ({"id": it["id"], "vc": vc, "target_layout": layout}, it)
                        for it in items
                    ]
                    verified = event.verify(group, time.monotonic() + 30)
                    check(
                        canonical(verified) == canonical(result), (key, "proof replay")
                    )
                indices[identity] = len(proofs)
                proofs.append(proof)
            for i, (k, it) in enumerate(zip(batch, items, strict=True)):
                receipt = event.receipt(it, result, batch, i)
                live = samples[k]["live"]
                if live is not None:
                    actual = live["cases"][arm]["safety_check"]
                    check(
                        canonical(receipt) == canonical(actual),
                        (k, arm, "changed receipt"),
                    )
                views[k][arm] = {"status": "CRASH", "safety_check": receipt}
                links[k][arm] = {
                    "batch": indices[identity],
                    "position": i,
                    "parent_sha256": it["parent_sha256"],
                    "receipt_sha256": _digest(receipt),
                }
            seen.update(batch)
        check(seen == samples.keys(), (arm, "incomplete proof partition"))
    prefix = {}
    for key, arms in views.items():
        paired = event.paired(arms["inline"], arms["modular"], True)
        live = samples[key]["live"]
        check(
            paired["status"] == "REFUTED"
            and (live is None or canonical(paired) == canonical(live["paired"])),
            (key, "inconsistent event pair"),
        )
        prefix[key] = paired
    return proofs, links, prefix, layouts


def publication(series, rows, binary, references, samples, runtime):
    batches, links, prefix, layouts = check_batches(samples, runtime)
    records = {}
    for key, sample in sorted(samples.items()):
        original = sample["original"]
        records[key] = {
            "task": sample["task"],
            "function": sample["function"],
            "source": original["source"],
            "source_sha256": sha(ROOT / original["source"]),
            "main_sha256": sample["main_sha256"],
            "entry_sha256": safety.digest(original["capture"]),
            "diagnostic_sha256": _digest(sample["diagnostic"]),
            "realization_sha256": _digest(original["receipt"]),
            "parent_assumptions": original["receipt"]["assumptions"],
            "prefix_safety": prefix[key],
            "arms": links[key],
        }
    stopped = [r for r in rows if r["latest_paired"] == "CRASH"]
    summary = {
        "inputs": len(records),
        "pairs": len(stopped),
        "batches": len(batches),
        "arm_receipts": sum(len(v) for v in links.values()),
        "distinct_calls": len(
            {
                (s["source_sha256"], s["main_sha256"], s["entry_sha256"])
                for s in records.values()
            }
        ),
        "causes": Counter(
            p["operation"].get("kind", "SignedOverflow") for p in prefix.values()
        ),
        "claims": Counter(p["claim"] for p in prefix.values()),
        "paired": Counter(r["latest_paired"] for r in rows),
    }
    return {
        "schema": "tespec-paired-first-events/v1",
        "series": series,
        "scope": (
            "First local obstruction at the captured entry. "
            "Batch assumptions cover event order only. "
            "Functional verdicts are unchanged."
        ),
        "binary_sha256": binary,
        "theory_sha256": sha(ROOT / "spectest/FirstEvent.v"),
        **{f"{name}_sha256": value for name, value in references.items()},
        "summary": summary,
        "layouts": layouts,
        "batches": batches,
        "records": records,
    }


def audit(series, coverage=None, *, runtime=None, executor=None, archive=None):
    folder = ROOT / "benchmark/comparison" / series
    evidence = ROOT / "paper/evidence"
    rows, diagnostics, originals, parents, hashes = prerequisites(
        folder,
        evidence,
        runtime=runtime if coverage is not None or executor else None,
        executor=executor,
    )
    hashes.update(
        panel=sha(folder / "legacy.csv"),
        access=sha(folder / "access.json"),
        safety=sha(evidence / f"{series}-safety.json"),
    )
    binary = diagnostics["binary_sha256"]
    saved, live = None, None
    if coverage is None:
        saved = read(archive or evidence / f"{series}-first.json")
    else:
        live = denial.collect(coverage, rows, binary, inspect=observation)
    samples = samples_from(
        rows,
        diagnostics["receipts"],
        originals,
        parents,
        runtime,
        live=live,
        saved=saved,
    )
    result = publication(series, rows, binary, hashes, samples, runtime)
    if saved is not None:
        check(canonical(result) == canonical(saved), "different archived events")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", default="events")
    parser.add_argument(
        "--coverage", type=Path, help="also check the original live reports"
    )
    parser.add_argument("--runtime", type=Path, help="recompile with this QCP runtime")
    parser.add_argument(
        "--executor", type=Path, help="rerun the archived Require probes"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--write",
        nargs="?",
        const="",
        metavar="PATH",
        help="archive evidence from --coverage or check an existing identical archive",
    )
    mode.add_argument(
        "--check", type=Path, help="check this archive instead of <series>-first.json"
    )
    args = parser.parse_args()
    if not re.fullmatch("[a-z0-9_-]+", args.series):
        parser.error("invalid series")
    if args.executor and not args.runtime:
        parser.error("--executor requires --runtime")
    if args.write is not None and not args.coverage:
        parser.error("--write requires --coverage")
    result = audit(
        args.series,
        args.coverage.resolve() if args.coverage else None,
        runtime=args.runtime,
        executor=args.executor,
        archive=args.check,
    )
    if args.write is not None:
        path = (
            Path(args.write)
            if args.write
            else ROOT / "paper/evidence" / f"{args.series}-first.json"
        )
        if not path.exists():
            with path.open("x") as stream:
                json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
                stream.write("\n")
        check(canonical(read(path)) == canonical(result), "different published events")
    if args.check and args.coverage:
        check(
            canonical(read(args.check)) == canonical(result),
            "different archived events",
        )
    print(json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
