"""Join the recorded four-tool observations to the reviewed input identities."""

import hashlib
import json
from collections import Counter

from tools.benchmark.current_test_plan import sha256
from tools.benchmark.organize_tespec_routes import ROOT, read, reusable_row


def check(condition, context):
    if not condition:
        raise ValueError(f"Evidence mismatch: {context}")


def evidence(name):
    path = (ROOT / name).resolve()
    check(path.is_relative_to(ROOT) and path.is_file(), name)
    return path


def receipt(ref, plan_hash=None):
    path = evidence(ref["path"])
    data = read(path)
    if sha256(path) != ref["sha256"]:
        # A plan-only rebind appends metadata. Reproduce the exact pinned
        # bytes, including the execution rows, before accepting this form.
        meta = data.get("plan_metadata_rebinding")
        check(meta and plan_hash and meta["current_plan_sha256"] == plan_hash, path)
        check(meta["tasks_sha256_before"] == meta["tasks_sha256_after"], path)
        original = {k: v for k, v in data.items() if k != "plan_metadata_rebinding"}
        raw = json.dumps(original, ensure_ascii=False, separators=(",", ":")) + "\n"
        check(hashlib.sha256(raw.encode()).hexdigest() == ref["sha256"], path)
    return data


def verification(base, lang, current, gold, primary):
    if gold:
        ref = gold[lang + "_verification"]
        result = receipt(ref)
        path = ref["path"]
        verdict = result["status"]
    else:
        path = f"{base}/{lang}/results.json"
        ref = current.get("primary_results", {}).get(lang)
        if ref:
            check(ref["path"] == path, ref)
        result = receipt(ref) if ref else read(evidence(path))
        verdict = result["verdict"]
    source = result.get("source")
    if not source and "standalone_receipt" in result:
        source = receipt(result["standalone_receipt"])["source"]
    checksum = (
        source.get("sha256")
        if isinstance(source, dict)
        else result.get("source_sha256")
    )
    variant = primary[lang + "_variant"]
    check(result.get("primary_variant", variant) == variant, path)
    if lang == "qcp" and current.get("qcp_status"):
        verdict = current["qcp_status"]
        path = f"{base}/result-cost.json"
    elif checksum != primary[lang + "_sha256"]:
        verdict = "STALE_SOURCE"
    return {lang + "_verdict": verdict, lang + "_evidence": path}


def records(path, pointer, rows, key):
    index = {}
    for n, row in enumerate(rows):
        identity = key(row)
        check(identity not in index, (path, identity))
        index[identity] = (row, f"{path}#{pointer}/{n}")
    return index


def cn_key(row):
    return row.get("cn_variant", row.get("variant")), row.get(
        "case", row.get("case_id")
    )


def qcp_key(row):
    return row["variant"], row["case"], row["strategy"]


def observations(summary, pairs):
    group = summary["group"]
    base = f"benchmark/results/{group}"
    current = read(evidence(f"{base}/result-cost.json"))["current_evaluation"]
    gold_ref = current.get("gold_validation")
    gold = receipt(gold_ref) if gold_ref else None
    primary = next(pair for pair in pairs if pair["primary_variants"])
    for lang in ("cn", "qcp"):
        summary.update(verification(base, lang, current, gold, primary))

    if gold:
        path = gold_ref["path"]
        cn = records(path, "/fulminate/rows", gold["fulminate"]["rows"], cn_key)
        auto = records(
            path, "/tespec/executions", gold["tespec"]["executions"], qcp_key
        )
        return cn, auto
    ref = current["executions"]
    batch = receipt(ref, summary["plan_sha256"])
    check(batch["group"] == group, ref)
    pointer = ref.get("pointer", "/executions")
    rows = batch
    for part in pointer.lstrip("/").split("/"):
        rows = rows[int(part)] if isinstance(rows, list) else rows[part]
    auto = records(ref["path"], pointer, rows, qcp_key)
    for item in current["strategies"]:
        if "auto_statuses" in item:
            counts = Counter(
                x["effective_status"] for x in rows if x["strategy"] == item["strategy"]
            )
            check(counts == item["auto_statuses"], (group, item["strategy"]))

    path = f"{base}/fulminate/results.json"
    ref = current.get("primary_results", {}).get("fulminate")
    if ref:
        check(ref["path"] == path, ref)
    results = receipt(ref) if ref else read(evidence(path))
    field = "cases" if "cases" in results else "runs"
    cn = records(path, "/" + field, results[field], cn_key)
    # Some compact receipts only retain part of the runs. Resolve the
    # remaining inputs by their original CN identity, never by list order.
    if len(cn) < summary["cases"]:
        path = results["evidence"]
        for key, value in records(
            path, "/runs", read(evidence(path))["runs"], cn_key
        ).items():
            cn.setdefault(key, value)
    alignment_path = ROOT / base / "evidence/contract-alignment.json"
    if alignment_path.exists():
        alignment = read(alignment_path)
        check(alignment["plan"]["sha256"] == summary["plan_sha256"], alignment_path)
        ref = alignment["evidence_reuse"]["fulminate"]
        archive = receipt(ref)["runs"]
        for link in alignment["rows"]:
            if not link["repaired_pairing"]:
                continue
            n = link["fulminate_archive_row"]
            key = cn_key(link)
            check(key not in cn and 0 <= n < len(archive), link)
            # Reuse only as authorised by the explicit cross-variant map.
            original = archive[n]
            check(original["variant"] == link["cn_variant"], link)
            cn[key] = (original, f"{ref['path']}#/runs/{n}", link)
    return cn, auto


def bind_results(pair, case, selected, row, cn, auto):
    key = pair["cn_variant"], case["id"]
    check(key in cn, key)
    result, ref, *mapping = cn[key]
    if mapping:
        check(mapping[0]["qcp_variant"] == pair["qcp_variant"], ref)
        check(result["plan_case"]["cn_body"] == case["cn_body"], ref)
    else:
        qcp = result.get("paired_qcp_variant", result.get("qcp_variant"))
        check(qcp is None or qcp == pair["qcp_variant"], ref)
    check(result.get("initial", case["value"]) == case["value"], ref)
    source_hash = result.get("cn_source_sha256", result.get("source_sha256"))
    check(source_hash is None or source_hash == pair["cn_sha256"], ref)
    test = result.get("runtime_test", result.get("fulminate_test", {}))
    status = (
        result.get("raw_actual")
        or result.get("actual")
        or result.get("status")
        or test.get("status")
    )
    check(status, ref)
    row["actual_fulminate"] = status
    row["fulminate_evidence"] = ref
    row["fulminate_relinked"] = int(bool(mapping))
    for mode in ("inline", "modular"):
        key = pair["qcp_variant"], case["id"], mode
        check(key in auto, key)
        result, ref = auto[key]
        job = (
            pair["qcp_function"],
            selected,
            dict(case["binds"], id=case["id"]),
            row["expected_tespec_" + mode],
        )
        check(
            reusable_row(result, (job, None, case.get("expected_crash_fault_code"))),
            ref,
        )
        row["actual_tespec_" + mode] = result["effective_status"]
        row["fault_" + mode] = result.get("fault_code") or ""
        row["tespec_" + mode + "_evidence"] = ref
