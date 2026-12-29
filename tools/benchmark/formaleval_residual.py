"""Measure declaration coverage before and after ground facts are discharged.

Run immediately after kernel checking. No result file or untrusted witness
is accepted as a proof. The entry is a required call, and each scalar event
asks only for membership of one mathematical integer at the given binding.
"""

import json
from collections import Counter, defaultdict

import z3

from spectest import core
from spectest.contract_ground_facts import residual
from spectest.contract_query import _request
from spectest.heap_encoding import Unsupported
from tools.benchmark.formaleval_qcp import proposed
from tools.qcp_regression import sha


def trial(data, point, config, src, imports, folder, side, claims):
    rec = {
        "execution": "NOT_RUN",
        "stage": "entry",
        "status": "UNKNOWN",
        "entry": "UNKNOWN",
        "relation": "UNKNOWN",
        "expect": "admit",
    }
    outcome = {}
    if side == "require":
        rec.update(law={"entry": True}, expect="reject")
    else:
        outcome = {"return": int(point["expected"])}
    if claims:
        c, y = residual(data["contract"], point, side, claims)
        if y != outcome:
            raise ValueError("changed result")
        data = data | {"contract": c}
    [case] = core._job_bind_cases({"binds": [point["bind"]]})
    folder.mkdir(parents=True)
    try:
        _request(data, src, config, imports, {}, case, outcome, 2000, rec, folder)
    except (Unsupported, z3.Z3Exception, RecursionError) as e:
        rec.update(
            status="UNKNOWN", relation="UNKNOWN", reason=str(e) or type(e).__name__
        )
    return {k: rec[k] for k in ("entry", "status", "relation", "reason")}


def evaluate(root, qcp, out, inventory, checked):
    proofs = defaultdict(list)
    for t in checked:
        proofs[t["task"], t["id"]].append(t)
    records = []
    for row in inventory:
        k = row["task"]
        d = qcp / k
        plan = json.loads((d / "plan.json").read_bytes())
        export = d / "source/contracts/unbound/frontend.json"
        job = json.loads((d / "source/job.json").read_bytes())
        data = json.loads(export.read_bytes())
        src = root / row["qcp"]["path"]
        if (
            data["execution"] != "NOT_RUN"
            or data["contract"]["function"] != row["qcp"]["function"]
            or sha(export) != plan["export"]
            or sha(src) != row["qcp"]["sha256"]
        ):
            raise ValueError(k)
        config = core._parse_qcp_config(job, d, src.parent)
        text = core.source_with_local_includes(
            src, config.include_dirs, primary_source=core._read_source_snapshot(src)[0]
        )
        imports = core._source_coq_imports(text)
        for pt in proposed(root, row, data["contract"]):
            if "bind" not in pt:
                continue
            claims = proofs[k, pt["id"]]
            if claims and k not in imports:
                raise ValueError(f"missing import {k}")
            for side in ("require", "ensure"):
                if side == "ensure" and not any(t["side"] == "ensure" for t in claims):
                    continue
                path = out / "queries" / k / pt["id"] / side

                fixed = data, pt, config, src, imports
                original = trial(*fixed, path / "direct", side, [])
                changed = any(
                    t["status"] != "OPEN"
                    and (t["side"] == "require" or side == "ensure")
                    for t in claims
                )
                after = (
                    trial(*fixed, path / "reduced", side, claims)
                    if changed
                    else original
                )
                if original["status"] != "UNKNOWN" and after["status"] not in (
                    "UNKNOWN",
                    original["status"],
                ):
                    raise ValueError(f"contradiction at {k} {pt['id']}")
                records.append(
                    {
                        "task": k,
                        "id": pt["id"],
                        "side": side,
                        "changed": changed,
                        "direct": original,
                        "reduced": after,
                    }
                )
    (out / "queries.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    print(
        Counter(
            (r["side"], r["direct"]["status"], r["reduced"]["status"]) for r in records
        )
    )
