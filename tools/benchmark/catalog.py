"""Index the reviewed CN–QCP plans without moving or rewriting evidence."""

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
from tools.benchmark.catalog_pages import TOOLS, counts, pages
from tools.benchmark.catalog_results import bind_results, observations
from tools.benchmark.paired_auto import INDEX, load_snapshot
from tools.benchmark.current_test_plan import (
    load_current_plan,
    select_qcp_input,
    sha256,
)
from tools.benchmark.evaluation_expectations import expected

BENCH = ROOT / "benchmark"
PAIRED = BENCH / "cn-qcp"
REVIEW = BENCH / "results/cn-qcp-contract-review.json"
LOCK = ROOT / "arxiv/benchmark-support/selection/fulminate-source-lock.json"


def read(path):
    return json.loads(path.read_bytes())


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def path_at_root(name):
    path = (ROOT / name).resolve()
    require(
        path.is_relative_to(ROOT) and path.is_file(),
        f"Missing or external file: {name}",
    )
    return path


def verify_contract(path, function, fingerprint):
    """Reproduce the review's annotation digest, including its absent-contract sentinel."""
    text = re.sub(
        r"/\*(?!@).*?\*/|//[^\n]*",
        " ",
        path.read_text(encoding="utf-8"),
        flags=re.DOTALL,
    )
    # Mask annotations and literals to find file-scope declarators. Calls
    # inside a body can have their own QCP binding annotations.
    code = re.sub(
        r"""/\*@.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""",
        lambda m: " " * len(m[0]),
        text,
        flags=re.DOTALL,
    )
    pattern = r"\b" + re.escape(function) + r"\s*\([^;{}]*\)(\s*)[;{]"
    annotations = set()
    for hit in re.finditer(pattern, code):
        if code.count("{", 0, hit.start()) != code.count("}", 0, hit.start()):
            continue
        annotation = text[hit.start(1) : hit.end(1)]
        if annotation.strip():
            annotations.add(" ".join(annotation.split()))
        elif hit[0].endswith("{"):
            annotations.add("(no contract)")
    hashes = {hashlib.sha256(a.encode()).hexdigest() for a in annotations}
    require(
        hashes == {fingerprint}, f"Contract review mismatch for {path} / {function}"
    )


def verified_source(variant, lang):
    source = variant["files"][lang]
    require(
        sha256(path_at_root(source["path"])) == source["sha256"],
        f"Changed {lang} source: {source['path']}",
    )
    origin = source["provenance_path"]
    return {
        **source,
        "origin": origin,
        "origin_kind": variant["kind"],
        "origin_sha256": sha256(path_at_root(origin)),
    }


def case_row(pair, case, pointer, selected):
    require(
        case["precondition_valid"] is True,
        f"Invalid entry: {pair['group']}/{case['id']}",
    )
    fixture = case.get("qcp_input_fixture", {})
    return {
        "group": pair["group"],
        "pair_id": pair["pair_id"],
        "case_id": case["id"],
        "cn_function": pair["cn_function"],
        "qcp_function": pair["qcp_function"],
        "scope": pair["scope"],
        "value_json": json.dumps(
            case["value"], ensure_ascii=False, separators=(",", ":")
        ),
        "qcp_input_id": digest([pair["group"], pair["qcp_variant"], case["id"]])[:16],
        "plan_pointer": pointer,
        "expected_fulminate": expected(case, "fulminate_test"),
        "expected_tespec_inline": expected(case, "tespec_on", "inline"),
        "expected_tespec_modular": expected(case, "tespec_on", "modular"),
        "expected_fault": case.get("expected_crash_fault_code", ""),
        "qcp_fixture": fixture.get("path", ""),
        "input_sha256": digest(
            [case["value"], case["cn_body"], case["binds"], selected["sha256"]]
        ),
    }


def group_records(group, review, batch, stats):
    base = BENCH / "programs" / group
    plan_path = base / "evaluation-plan.json"
    plan, oracle_hash = load_current_plan(plan_path)
    manifest = read(base / "manifest.json")
    require(
        plan["program_group"] == manifest["program_group"] == group,
        f"Group mismatch: {group}",
    )
    variants = {}
    for entry in manifest["variants"]:
        v = read(path_at_root(entry["manifest"]))
        require(
            v["id"] == entry["id"] and v["id"] not in variants,
            f"Invalid variant: {entry}",
        )
        variants[v["id"]] = v
    primary = manifest["primary_variant"]
    primary_cn = plan.get("primary_cn_variant", primary)
    primary_qcp = plan.get("primary_qcp_variant", primary)
    require(
        primary == primary_cn and primary is not None, f"Unresolved primary: {group}"
    )
    reviews = {(x["cn"], x["qcp"], x["function"]): x for x in review}
    require(len(reviews) == len(review), f"Duplicate review: {group}")
    pairs = []
    cases = []
    cn_ids = set()
    qcp_inputs = {}
    details = []
    for index, pair in enumerate(plan["pairings"]):
        cn, qcp = pair["cn_variant"], pair["qcp_variant"]
        function = pair.get("function", plan["function"])
        key = (cn, qcp, function)
        require(key in reviews, f"Missing or duplicate pairing: {group} {key}")
        entry = reviews.pop(key)
        scope = entry["scope"]
        comparison = pair.get("contract_comparison")
        if comparison:
            require(
                comparison["same_contract_comparison"] == (scope == "source_reviewed"),
                f"Conflicting review: {key}",
            )
        cn_source = verified_source(variants[cn], "cn")
        qcp_source = verified_source(variants[qcp], "qcp")
        verify_contract(
            path_at_root(entry["cn_declaration"]),
            entry["cn_function"],
            entry["cn_contract_sha256"],
        )
        verify_contract(
            path_at_root(qcp_source["path"]), function, entry["qcp_contract_sha256"]
        )
        pair_id = group + "-" + digest([group, *key])[:16]
        pointer = f"/pairings/{index}"
        require(pair["cases"], f"No cases: {key}")
        pairs.append(
            {
                "group": group,
                "pair_id": pair_id,
                "cn_function": entry["cn_function"],
                "qcp_function": function,
                "scope": scope,
                "primary_variants": int((cn, qcp) == (primary_cn, primary_qcp)),
                "cases": len(pair["cases"]),
                "cn_variant": cn,
                "qcp_variant": qcp,
                "cn_source": cn_source["path"],
                "qcp_source": qcp_source["path"],
                **{
                    lang + "_" + key: src[key]
                    for lang, src in (("cn", cn_source), ("qcp", qcp_source))
                    for key in ("origin", "origin_kind", "origin_sha256")
                },
                "cn_declaration": entry["cn_declaration"],
                "plan_pointer": pointer,
                "cn_sha256": cn_source["sha256"],
                "qcp_sha256": qcp_source["sha256"],
            }
        )
        for n, case in enumerate(pair["cases"]):
            cid = case["id"]
            require((cn, cid) not in cn_ids, f"Duplicate CN input: {group}/{cn}/{cid}")
            cn_ids.add((cn, cid))
            source = select_qcp_input(ROOT, qcp_source, case, function)
            row = case_row(pairs[-1], case, f"{pointer}/cases/{n}", source)
            # Two CN variants can point at one QCP execution. Keep both rows,
            # and require the shared job and its expectations to agree.
            job = (
                function,
                source,
                case["binds"],
                row["expected_tespec_inline"],
                row["expected_tespec_modular"],
                row["expected_fault"],
            )
            require(
                qcp_inputs.setdefault((qcp, cid), job) == job,
                f"Conflicting QCP input: {group}/{qcp}/{cid}",
            )
            cases.append(row)
            details.append((pairs[-1], case, source, row))
    require(
        not reviews and any(x["primary_variants"] for x in pairs),
        f"Incomplete pairing: {group}",
    )
    result = path_at_root(f"benchmark/results/{group}/result-cost.md")
    summary = {
        "group": group,
        "pairs": len(pairs),
        "cases": len(cases),
        "qcp_inputs": len(qcp_inputs),
        "primary_cn_variant": primary_cn,
        "primary_qcp_variant": primary_qcp,
        "plan": plan_path.relative_to(ROOT).as_posix(),
        "results": result.relative_to(ROOT).as_posix(),
        "plan_sha256": sha256(plan_path),
        "fault_oracle_sha256": oracle_hash or "",
    }
    cn, auto = observations(summary, pairs, batch)
    require(len(auto) == 2 * len(qcp_inputs), f"Execution count mismatch: {group}")
    for detail in details:
        bind_results(*detail, cn, auto)
    summary.update(
        auto_results=stats["path"], auto_executions=stats["executions"],
        auto_matches=stats["matches"], auto_completed=stats["completed"],
        archive_matches=stats["archive"]["matches"],
        before_matches=stats.get("before", {}).get("matches", ""),
        fulminate_matches=sum(r["fulminate_match"] for r in cases),
    )
    for mode, counts_ in stats["strategies"].items():
        summary[mode + "_matches"] = counts_["matches"]
    for pair in pairs:
        inputs = [row for row in cases if row["pair_id"] == pair["pair_id"]]
        for tool in TOOLS:
            pair["actual_" + tool] = counts(inputs, tool)
    return summary, pairs, cases


def csv_text(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def upstream_sources(pairs):
    lock = read(LOCK)
    prefix = "arxiv/fulminate-cn/"
    originals = {
        prefix + name
        for name in lock["files"]
        if name.startswith("src/examples/") and name.endswith(".c")
    }
    linked = {x["cn_origin"] for x in pairs if x["cn_origin_kind"] == "original_cn"}
    require(
        linked == originals and len(linked) == lock["all_c_input_count"],
        "CN roster does not match the upstream source lock",
    )
    for name, checksum in lock["files"].items():
        require(
            sha256(path_at_root(prefix + name)) == checksum,
            f"Changed upstream file: {name}",
        )
    return {
        "repository": lock["repository"],
        "branch": lock["branch"],
        "revision": lock["revision"],
        "files": len(linked),
        "lock": LOCK.relative_to(ROOT).as_posix(),
        "lock_sha256": sha256(LOCK),
    }


def catalog():
    review = read(REVIEW)
    names = [x["program_group"] for x in read(BENCH / "programs/index.json")["groups"]]
    require(
        len(names) == len(set(names)) and set(names) == review["groups"].keys(),
        "Review does not cover all groups",
    )
    groups = []
    pairs = []
    cases = []
    auto, batches = load_snapshot(names)
    for group in sorted(names):
        summary, targets, inputs = group_records(
            group, review["groups"][group], batches[group], auto["groups"][group]
        )
        groups.append(summary)
        pairs.extend(targets)
        cases.extend(inputs)
    counts = Counter(x["scope"] for x in pairs)
    require(
        counts == review["scope_counts"]
        and counts.keys() <= review["scope_notes"].keys(),
        "Review scope mismatch",
    )
    require(len({x["pair_id"] for x in pairs}) == len(pairs), "Duplicate pair ID")
    require(
        len({x["qcp_input_id"] for x in cases}) == sum(x["qcp_inputs"] for x in groups),
        "Duplicate execution digest",
    )
    paired = {
        "suite": "cn-qcp",
        "auto": {
            "path": INDEX.relative_to(ROOT).as_posix(), "sha256": sha256(INDEX),
            "executor": auto["executor"], **auto["summary"],
            "matching_groups": sum(g["auto_matches"] == g["auto_executions"] for g in groups),
        },
        "fulminate_matches": sum(r["fulminate_match"] for r in cases),
        "upstream": upstream_sources(pairs),
        "protocol": "benchmark/protocol.json",
        "protocol_sha256": sha256(BENCH / "protocol.json"),
        "review": REVIEW.relative_to(ROOT).as_posix(),
        "review_sha256": sha256(REVIEW),
        "program_groups": len(groups),
        "function_pairs": len(pairs),
        "case_pairs": len(cases),
        "distinct_qcp_inputs": sum(x["qcp_inputs"] for x in groups),
        "scopes": {
            s: {
                "pairs": counts[s],
                "cases": sum(x["cases"] for x in pairs if x["scope"] == s),
            }
            for s in sorted(counts)
        },
    }
    index = {"schema": "tespec-benchmark-catalog/v2", "primary": paired}
    outputs = dict(pages(BENCH, groups, pairs, cases, paired["upstream"], paired["auto"]))
    for name, rows in [("groups", groups), ("pairs", pairs), ("cases", cases)]:
        path = PAIRED / f"{name}.csv"
        paired[name] = path.relative_to(ROOT).as_posix()
        outputs[path] = csv_text(rows)
    outputs[BENCH / "index.json"] = json.dumps(index, indent=2) + "\n"
    return outputs, index, pairs, cases


def check_catalog(*, write=False):
    outputs, index, pairs, cases = catalog()
    for path, content in outputs.items():
        if write:
            path.write_bytes(content.encode())
        elif not path.exists() or path.read_bytes() != content.encode():
            raise ValueError(
                f"Stale catalog: {path}. Review the change before using --write."
            )
    return index, pairs, cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        action="store_true",
        help="Regenerate the paired catalog, program pages and CSV tables",
    )
    parser.add_argument("--group", help="List the reviewed pairs for one group")
    args = parser.parse_args()
    try:
        index, pairs, _ = check_catalog(write=args.write)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    if args.group:
        visible = [x for x in pairs if x["group"] == args.group]
        if not visible:
            parser.error("Unknown program group")
        print(csv_text(visible), end="")
    else:
        print(json.dumps(index, indent=2))


if __name__ == "__main__":
    main()
