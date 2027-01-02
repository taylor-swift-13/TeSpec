"""Join every pending VC in an archived joint-UNKNOWN panel to a second run.

No case or arm is selected by its later outcome. Missing calls, changed
contexts and unsubmitted obligations stay in the denominator. The default
is a read-only receipt audit. --recheck regenerates proofs from trusted
local sources in temporary directories, never executing archived scripts.
"""

import argparse
import csv
import json
import re
import sys
import time
from collections import Counter
from hashlib import sha256
from operator import itemgetter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from spectest import auto_decide as ad
from spectest import auto_original_arm as compiler
from spectest import coq_objects, goal_module
from spectest.auto_vc import path_record
from spectest.certificates import goal_interface
from spectest.itp_schedule import bind_proof_roots
from spectest.native_obligations import _obligation_artifacts
from tools.benchmark import open_frontier as frontier
from tools.benchmark import statement_preflight as pre
from tools.benchmark import vc_transitions as vc
from tools.benchmark.effect_study import captured_callbacks, check, digest, measurements, read, sha, unique

ARMS = frontier.pair.ARMS
KEY = frontier.pair.key
HASHES = frontier.pair.panel.HASHES
ID = itemgetter("id")
FIELDS = ("kind", "name", "line", "path", "goal", "proof_roots")
HEX = re.compile("[0-9a-f]{64}")


def csv_rows(path):
    with path.open() as f:
        return unique(csv.DictReader(f), KEY)


def checked_panel(source, panel, retries, expected=None):
    """Use the publication's own retry accounting and native query inventory."""
    rows = csv_rows(panel)
    actual = unique(frontier.extract(source, panel, retries), KEY)
    check(
        actual.keys() == {k for k, r in rows.items() if r["joint_paired"] == "UNKNOWN"},
        "joint UNKNOWN inventory",
    )
    if expected:
        saved = csv_rows(expected)
        check(saved.keys() == actual.keys(), "different frontier inputs")
        for k, r in actual.items():
            fields = set(r)
            optional = {arm + "_vc_attempts" for arm in ARMS}
            check(
                saved[k].keys() in (fields, fields - optional)
                and all(saved[k][n] == str(r[n]) for n in saved[k]),
                (k, "different frontier"),
            )
    return rows, actual


class Run:
    """Resolve first runs and optional adaptive retries by (suite, task, input)."""

    def __init__(self, path, retries=None, panel=None):
        self.path, self.retries, self.panel = path, retries, panel
        meta = read(path / "run.json")
        captured_callbacks(meta)
        self.binary = meta["binary_sha256"]
        self.points = {}
        for group in read(path / "manifest.json"):
            name = group["task"]
            suite, task = name.split("/")
            driver = frontier.pair.driver(group)
            base = (path if driver == "main" else frontier.pair.callback_folder(path)) / name
            for point in group["inputs"]:
                k = (suite, task, point["id"])
                check(
                    k not in self.points
                    and base.resolve().is_relative_to(path.parent.resolve()),
                    (k, "duplicate or misplaced input"),
                )
                self.points[k] = base, point, driver
        if panel is not None:
            check(self.points.keys() == panel.keys(), "different panel")

    def load(self, k):
        base, point, driver = self.points[k]
        subject = frontier.reports(base, self.binary)[k[2]]
        first = subject[2]
        selected = False
        if self.retries:
            root = self.retries / k[0] / k[1]
            retries = unique(
                (
                    r
                    for f in [root, *root.glob("retry-*")]
                    if (f / "report.json").is_file()
                    for r in frontier.reports(f, self.binary).values()
                ),
                lambda r: r[2]["id"],
            )
            if k[2] in retries:
                subject, selected = retries[k[2]], True
        folder, parent, call = subject
        job = read(folder / "job.json")
        main = base / "inputs" / k[2] / "main.c"
        entry = main.with_name("entry.json")
        check(
            main.resolve().is_relative_to(base.resolve())
            and entry.resolve().is_relative_to(base.resolve()),
            "foreign invocation",
        )
        hashes = {
            "source_sha256": sha(Path(job["source"])),
            "main_sha256": sha(main),
            "entry_sha256": sha(entry),
        }
        if driver == "main" or point.get("callback_main"):
            check(
                point["capture"] == "ok" and all(point[f] == hashes[f] for f in HASHES),
                (k, "changed invocation metadata"),
            )
        binding = unique(job["binds"], ID)[k[2]]
        initial = unique(read(base / "job.json")["binds"], ID)[k[2]]
        wanted = (
            dict(
                initial,
                values=first["bindings"],
                types=first["type_bindings"],
                spec=first["spec"],
            )
            if selected
            else initial
        )
        check(
            read(entry) == {f: binding[f] for f in ("args", "memory")}
            and set(initial) <= {"id", "args", "memory", "externals"}
            and binding == wanted,
            (k, "changed captured binding or injected hint"),
        )
        arms = {}
        for arm in ARMS:
            ref = parent["branches"][arm]
            report = Path(ref["report"])
            branch = read(report)
            prov = branch["provenance"]
            arm_job = Path(branch["job"])
            case = unique(branch["results"], ID)[k[2]]
            check(
                report.resolve().is_relative_to(folder.resolve())
                and arm_job.resolve().is_relative_to(folder.resolve())
                and not ref["itp"].get("model_calls")
                and prov["binary_sha256"] == self.binary
                and prov["job_sha256"] == sha(arm_job)
                and read(arm_job)["binds"] == job["binds"]
                and prov["source_sha256"] == sha(Path(branch["source"]))
                and ref["vc_policy"] == branch["vc_policy"]
                and branch["vc_policy"]["backend"] == "auto"
                and case["execution_strategy"] == arm
                and case["reason"] == call[arm]["reason"]
                and case["status"] == call[arm]["status"],
                (k, arm, "incompatible arm"),
            )
            arms[arm] = (branch, case)
        stats = measurements(call, *(arms[a][1] for a in ARMS))
        check(
            call["status"] == stats["paired"] and call["reason"] == stats["reason"],
            (k, "joint outcome"),
        )
        if self.panel is not None:
            row = self.panel[k]
            check(
                all(row[f] == hashes[f] for f in HASHES)
                and row["driver"] == driver
                and row["selected"] == str(selected)
                and all(
                    str(stats[f]) == row["joint_" + f]
                    for f in frontier.pair.panel.OUTCOMES
                ),
                (k, "panel or retry mismatch"),
            )
        return dict(
            **hashes,
            driver=driver,
            selected=selected,
            external_sha256=digest(binding.get("externals", {})),
            same_entry=stats["same_entry"],
            paired=stats["paired"],
            complete=stats["complete"],
            reason=stats["reason"],
            **{a: stats[a] for a in ARMS},
        ), arms


def original(case, branch):
    """Re-bind printer identities to raw native VCs and original Rocq declarations."""
    raw = Path(case["stdout"])
    native = read(raw)
    spec = native["spec_test"]
    route = case.get("auto_route", {})
    binding = _obligation_artifacts(case, native)
    source = spec["vc_results"]
    owners = bind_proof_roots(native["functionName"], source, binding)
    goal, context = vc.context(branch["provenance"], case)
    data = Path(case["vc"]["files"]["goal"]).read_bytes()
    check(
        goal == sha256(data).hexdigest() == binding["sha256"]["goal"]
        and native["functionName"] == branch["function"]
        and spec["execution_strategy"] == case["execution_strategy"]
        and len(source) == len(case["vc_results"]),
        "original goal identity",
    )
    if route.get("results"):
        check(
            route["executor_sha256"] == sha(raw)
            and route["original_goal_sha256"] == goal
            and route["proof_root_vc_indices"] == owners,
            "changed native ownership",
        )
    items = unique(route.get("results", []), itemgetter("vc_index"))
    check(
        items.keys()
        == {i for i, v in enumerate(case["vc_results"]) if "auto_decision" in v},
        "incomplete decision inventory",
    )
    return {
        "case": case,
        "data": data,
        "goal": goal,
        "context": context,
        "native": source,
        "owners": owners,
        "route": route,
        "items": items,
        "manifest": sha(Path(case["vc"]["manifest"])),
        "interface": dict(goal_interface(data.decode())),
    }


def identity(arm, i):
    """Keep local judgments, the VC occurrence, and its whole proof interface separate."""
    case = arm["case"]
    current = case["vc_results"][i]
    src = arm["native"][i]
    roots = src.get("proof_roots", [])
    check(
        all(src.get(f) == current.get(f) for f in FIELDS)
        and src["status"] == current.get("original_status", current["status"]),
        "different native obligation",
    )
    decls = goal_module.root_bodies(arm["data"], roots)
    check(
        (not roots or ad._valid_roots(roots))
        and all(
            arm["interface"].get("proof_of_" + r) == r and r in decls for r in roots
        ),
        "different original proposition",
    )
    obj = pre.query(case, arm["items"][i]) if i in arm["items"] else None
    query = path_record(case["target_layout"], src)
    check(obj is None or obj["input"] == query, "different native proposal")
    statements = [
        {"name": r, "proposition_sha256": sha256(decls[r].encode()).hexdigest()}
        for r in roots
    ]
    # The module digest protects imports, notation and declarations outside
    # the body. The VC context additionally binds the arguments and layout.
    instance = case.get("instance") or {}
    state = digest([instance.get(f) for f in ("entry_branch", "initial_memory")])
    fields = {
        "roots": statements,
        "entry_state_sha256": state,
        "goal_sha256": arm["goal"],
        "context_sha256": arm["context"],
        "query_sha256": digest(query),
    }
    return dict(
        index=i,
        identity=digest(fields),
        **fields,
        submitted=obj is not None,
        status=current["status"],
        decision_sha256=arm["items"][i]["sha256"] if obj else None,
        manifest_sha256=arm["manifest"],
    ), obj


def slots(program, roots, batch, module):
    """A batch declaration can elaborate to tt. Its type check is mandatory."""
    names = [f"{module}.{n}" if module else n for n in roots]
    declarations = re.findall(
        r"(?m)^(?:Definition|Lemma) checked_([0-9]+) [^\n]+$", program
    )
    check(declarations == list(map(str, range(len(roots)))), "proof slot inventory")
    for i, name in enumerate(names):
        if batch:
            signature = (
                f"Goal True. let t := type of checked_{i} in tryif constr_eq t {name} "
                f'then idtac "TESPEC_BATCH {i} CHECKED" else idtac "TESPEC_BATCH {i} OPEN". '
                "exact I. Qed."
            )
            pattern = (
                rf"(?m)^Definition checked_{i} := ltac:\(first \[let t := constr:\(ltac:\([^\n]+"
                rf"\) : {re.escape(name)}\) in exact t \| exact Coq.Init.Datatypes.tt\]\)\.\n"
                + re.escape(signature)
                + "$"
            )
        else:
            pattern = rf"(?m)^Lemma checked_{i} : {re.escape(name)}\.$"
        check(re.search(pattern, program) is not None, "different actual proof target")
        audit = f'Goal True. idtac "TESPEC_DECIDE_ROOT {i}". exact I. Qed.\nPrint Assumptions checked_{i}.'
        check(program.count(audit) == 1, "missing per-root assumption audit")
    return dict(zip(roots, range(len(roots)), strict=True))


def kernel(arm, i, obj):
    """Bind one accepted parent decision, never a projected or local answer."""
    case = arm["case"]
    current = case["vc_results"][i]
    roots = current["proof_roots"]
    names = obj.get("batch_roots", roots)
    check(
        current["status"] == obj["status"] == "VALID"
        and obj["certificate"] == "KERNEL_CHECKED"
        and obj["decision_backend"] == "auto-decide"
        and obj["reason"] == "original_decide_kernel_checked"
        and obj["supported"] is True
        and obj["goal_sha256"] == arm["goal"]
        and obj["manifest_sha256"] == arm["manifest"]
        and obj["proof_roots"] == roots
        and ad._valid_roots(roots)
        and ad._valid_roots(names)
        and set(roots) <= set(names)
        and all("proof_of_" + n in arm["owners"] for n in names)
        and all(
            arm["owners"]["proof_of_" + r] == i
            and "proof_of_" + r not in arm["route"].get("decision_goals", [])
            for r in roots
        ),
        "unbound original parent proof",
    )
    program = obj["proof_program"]
    c = obj["compiler"]
    check(
        sha256(program.encode()).hexdigest() == obj["proof_program_sha256"]
        and isinstance(obj["assumptions"], list)
        and HEX.fullmatch(c["sha256"])
        and HEX.fullmatch(c["qcp_prelude_object_sha256"]),
        "invalid proof program or compiler",
    )
    declaration = c.get("declarations")
    module = None
    if declaration:
        module = Path(case["vc"]["files"]["goal"]).stem
        shared = goal_module.eligible(arm["data"], module, names)
        wrapped = program + f"\nRequire {compiler._RUNTIME_PRELUDE}.\n"
        check(
            module == declaration["module"]
            and shared is not None
            and sha256(shared.wrapper(wrapped)).hexdigest()
            == declaration["wrapper_sha256"],
            "wrong compiled goal module",
        )
    positions = slots(program, names, "batch_roots" in obj, module)
    return {
        "program_sha256": obj["proof_program_sha256"],
        "compiler_sha256": c["sha256"],
        "prelude_sha256": c["qcp_prelude_object_sha256"],
        "assumptions": obj["assumptions"],
        "module": module,
        "proof_roots": roots,
        "slots": [positions[r] for r in roots],
        "batch_size": len(names),
    }


def regenerate(arm, obj, seconds):
    """Rebuild the original proof group with the installed tactics and a fresh budget.

    The group may include siblings outside the historical frontier. They never
    count towards progress. Do not compile tactics or flags taken from reports.
    """
    target = obj.get("batch_roots", obj["proof_roots"])
    indices = list(dict.fromkeys(arm["owners"]["proof_of_" + r] for r in target))
    rows = [identity(arm, i)[1]["input"] for i in indices]
    check(
        len({ad.proof_group(row) for row in rows}) == 1
        and list(dict.fromkeys(n for r in rows for n in r["vc"]["proof_roots"]))
        == target,
        "incomplete proof group",
    )
    source = dict(rows[0]["vc"], proof_roots=target)
    for field in ("path", "goal"):
        source[field] = "\n".join(x["vc"].get(field, "") for x in rows)
    rec = dict(rows[0], vc=source)
    budget = None
    if obj["compiler"].get("declarations"):
        # Retain the compiler namespace. The dedicated recheck has a fixed
        # deadline with no amortized declaration allowance.
        consumers = 2 + 262144 // max(1, len(arm["data"]))
        budget = goal_module.GroupBudget(consumers, index=1, roots=tuple(target))
    start = time.monotonic()
    proof = ad.check_original_decision(
        arm["case"], rec, start + seconds, batch="batch_roots" in obj, budget=budget
    )
    check(
        proof["certificate"] == "KERNEL_CHECKED"
        and proof["goal_sha256"] == arm["goal"]
        and proof["manifest_sha256"] == arm["manifest"]
        and proof["compiler"]["sha256"] == obj["compiler"]["sha256"]
        and proof["compiler"]["qcp_prelude_object_sha256"]
        == obj["compiler"]["qcp_prelude_object_sha256"]
        and proof["assumptions"] == obj["assumptions"]
        and proof.get("batch_roots", proof["proof_roots"]) == target
        and set(proof["proof_roots"]) <= set(target),
        "different proof environment",
    )
    return {
        "roots": target,
        "checked": proof["proof_roots"],
        "compiler_sha256": proof["compiler"]["sha256"],
        "proof_program_sha256": proof["proof_program_sha256"],
        "same_program": proof["proof_program_sha256"] == obj["proof_program_sha256"],
        "assumptions": proof["assumptions"],
        "seconds": time.monotonic() - start,
    }


def agree(a, b):
    """Match a whole original VC, leaving absence or a changed goal visible."""
    if b is None:
        return "ABSENT_CALL"
    if any(a[f] != b[f] for f in (*HASHES, "driver", "external_sha256")):
        return "CHANGED_INPUT"
    if not a["same_entry"] or not b["same_entry"]:
        return "UNCONFIRMED_ENTRY"
    return "MATCHED"


def compare(old, new):
    if new is None:
        return "ABSENT_VC"
    if old["entry_state_sha256"] != new["entry_state_sha256"]:
        return "CHANGED_ENTRY"
    if old["identity"] != new["identity"]:
        return "CHANGED_VC"
    if not new["submitted"]:
        return "NOT_SUBMITTED"
    return new["status"]


def proof_phase(obj):
    """Distinguish a local retry from one paid for by another batch."""
    recovered = [(name, obj[key]) for name, key in (
        ("slack", "recovered_with_slack_ms"), ("credit", "recovered_with_credit_ms")
    ) if key in obj]
    if not recovered:
        return "initial"
    check(len(recovered) == 1 and type(recovered[0][1]) is int
          and recovered[0][1] >= 1000, "inconsistent recovery receipt")
    return recovered[0][0]


def arm_links(subject, old_arm, new_arm, row, reason, rechecked, seconds):
    arm = subject["arm"]
    pending = json.loads(row[arm + "_vc_roots"] or "{}")
    if not pending:
        return []
    prev = original(old_arm[1], old_arm[0])
    expected = {
        str(i): v["proof_roots"]
        for i, v in enumerate(old_arm[1]["vc_results"])
        if v["status"] == "UNKNOWN"
    }
    check(pending == expected, "stale pending index")
    current = None
    if reason == "MATCHED" and new_arm is not None:
        branch, case = new_arm
        if case.get("vc_results") and case.get("vc", {}).get("status") == "residual":
            current = original(case, branch)
    result = []
    for i, names in sorted(((int(k), v) for k, v in pending.items())):
        old, prior = identity(prev, i)
        check(
            old["status"] == "UNKNOWN" and names == [r["name"] for r in old["roots"]],
            "changed frontier roots",
        )
        item = dict(
            **subject,
            before=old,
            prior_proof_reason=(
                ((prior or {}).get("original_decision") or {}).get("proof") or {}
            ).get("reason"),
            after=None,
            result=reason if reason != "MATCHED" else "ABSENT_VC",
        )
        result.append(item)
        if not names:
            item["result"] = "NO_ROOT"
            continue
        if not all(prev["owners"].get("proof_of_" + r) == i for r in names):
            item["result"] = "UNBOUND_PARENT"
            continue
        if current is None:
            continue
        # Root ownership is reconstructed from the native printer and manual
        # interface, not from ordinal positions or a fuzzy text comparison.
        ids = {current["owners"].get("proof_of_" + r) for r in names}
        if len(ids) != 1 or None in ids:
            item["result"] = "ABSENT_VC" if ids == {None} else "CHANGED_GROUP"
            continue
        (j,) = ids
        now, obj = identity(current, j)
        item["after"] = now
        item["result"] = compare(old, now)
        if item["result"] != "VALID":
            continue
        if obj["certificate"] != "KERNEL_CHECKED":
            item["result"] = "OTHER_VALID"
            continue
        receipt = kernel(current, j, obj)
        item.update(result="KERNEL_CHECKED", evidence=receipt, proof_phase=proof_phase(obj))
        if seconds:
            key = digest([now["manifest_sha256"], receipt["program_sha256"]])
            if key not in rechecked:
                rechecked[key] = regenerate(current, obj, seconds)
            replay = rechecked[key]
            check(
                proof_covered(replay, receipt),
                "recheck did not prove these original parents",
            )
            item["recheck"] = key
    return result


def summarize(calls, links, front):
    check(len(calls) == len(front), "incomplete old call cohort")
    totals = Counter()
    for row in front.values():
        for arm in ARMS:
            for field in ("pending_vcs", "pending_roots", "queries", "query_roots"):
                totals[field] += int(row[arm + "_" + field])
    check(
        len(links) == totals["pending_vcs"]
        and sum(len(r["before"]["roots"]) for r in links) == totals["pending_roots"]
        and sum(r["before"]["submitted"] for r in links) == totals["queries"]
        and sum(len(r["before"]["roots"]) for r in links if r["before"]["submitted"])
        == totals["query_roots"],
        "different open_frontier totals",
    )
    linked = [l for l in links if l["result"] == "KERNEL_CHECKED"]
    return dict(
        frontier_calls=len(calls),
        **totals,
        call_pairing=Counter(c["match"] for c in calls),
        new_joint=Counter(
            (c["after"] or {}).get("paired", "ABSENT_CALL") for c in calls
        ),
        per_call=Counter(
            c["match"] if c["match"] != "MATCHED" else c["after"]["paired"]
            for c in calls
        ),
        per_vc=Counter(l["result"] for l in links),
        linked_vcs=len(linked),
        linked_root_occurrences=sum(len(l["before"]["roots"]) for l in linked),
        rechecked_vcs=sum("recheck" in l for l in linked),
        by_arm=Counter(l["arm"] for l in linked),
    )


def study(
    previous,
    current,
    panel,
    table,
    *,
    previous_retries=None,
    current_panel=None,
    current_retries=None,
    seconds=None,
):
    previous, current = previous.resolve(), current.resolve()
    old_retries = previous_retries or previous.parent / "retries"
    old, front = checked_panel(previous, panel, old_retries, table)
    today = None
    if current_panel:
        current_retries = current_retries or current.parent / "retries"
        today, _ = checked_panel(current, current_panel, current_retries)
    prev = Run(previous, old_retries, old)
    nxt = Run(current, current_retries, today)
    check(
        nxt.points.keys() <= prev.points.keys()
        and (not current_panel or nxt.points.keys() == prev.points.keys()),
        "incompatible cohort",
    )
    calls, links, rechecked, pairs = [], [], {}, []
    for key in sorted(prev.points):
        before, left = prev.load(key)
        after, right = nxt.load(key) if key in nxt.points else (None, {})
        label = dict(zip(frontier.pair.panel.KEY, key, strict=True))
        matched = agree(before, after)
        flat = dict(**label, match=matched, was_frontier=key in front)
        for prefix, source in [("old_", before), ("new_", after or {})]:
            flat.update(
                {
                    prefix + k: source.get(k)
                    for k in (
                        *HASHES,
                        "external_sha256",
                        "driver",
                        "selected",
                        "same_entry",
                        *ARMS,
                        "paired",
                        "complete",
                    )
                }
            )
        pairs.append(flat)
        if key not in front:
            continue
        row = front[key]
        calls.append(dict(**label, before=before, after=after, match=matched))
        for arm in ARMS:
            links.extend(
                arm_links(
                    dict(**label, arm=arm),
                    left[arm],
                    right.get(arm),
                    row,
                    matched,
                    rechecked,
                    seconds,
                )
            )
    metadata = {
        "old_inputs": len(prev.points),
        "new_inputs": len(nxt.points),
        "old_manifest_sha256": sha(previous / "manifest.json"),
        "new_manifest_sha256": sha(current / "manifest.json"),
        "old_binary_sha256": prev.binary,
        "new_binary_sha256": nxt.binary,
        "old_panel_sha256": sha(panel),
        "old_frontier_sha256": sha(table),
        "new_panel_sha256": sha(current_panel) if current_panel else None,
        "recheck_seconds_per_group": seconds,
    }
    metadata.update(
        pairing=Counter(p["match"] for p in pairs),
        invocations_sha256=digest(pairs),
        same_captures=sum(
            p["match"] in ("MATCHED", "UNCONFIRMED_ENTRY") for p in pairs
        ),
    )
    return {
        "schema": "tespec-frontier-links/v1",
        "archive": metadata,
        "summary": summarize(calls, links, front),
        "pairs": pairs,
        "calls": calls,
        "links": links,
        "rechecks": rechecked,
    }


def evidence_rows(study):
    """One row per old occurrence. Multi-root groups keep their native order."""
    calls = unique(study["calls"], KEY)
    phases = any("proof_phase" in item for item in study["links"])
    for link in study["links"]:
        old, new = link["before"], link["after"] or {}
        c = calls[KEY(link)]
        cert = link.get("evidence") or {}
        replay = study["rechecks"].get(link.get("recheck"), {})
        names = cert.get("proof_roots", [])
        yield dict(
            **{key: link[key] for key in (*frontier.pair.panel.KEY, "arm")},
            **{key: c["before"][key] for key in HASHES},
            old_index=old["index"],
            new_index=new.get("index"),
            old_submitted=old["submitted"],
            new_submitted=new.get("submitted"),
            old_proof_reason=link["prior_proof_reason"],
            old_roots=" ".join(r["name"] for r in old["roots"]),
            old_bodies=" ".join(r["proposition_sha256"] for r in old["roots"]),
            original_goal_sha256=old["goal_sha256"],
            old_identity=old["identity"],
            new_identity=new.get("identity"),
            result=link["result"],
            joint_after=(c["after"] or {}).get("paired"),
            proved_roots=" ".join(names),
            checked_slots=" ".join("checked_" + str(i) for i in cert.get("slots", [])),
            decision_sha256=new.get("decision_sha256"),
            proof_program_sha256=cert.get("program_sha256"),
            compiler_sha256=cert.get("compiler_sha256"),
            assumptions=" ".join(cert.get("assumptions", [])),
            replay_proof_sha256=replay.get("proof_program_sha256"),
            **({"proof_phase": link.get("proof_phase")} if phases else {}),
        )


def proof_covered(replay, receipt):
    """Only roots positively returned by the type audit can close a VC."""
    return all(n in replay["checked"] for n in receipt["proof_roots"]) and (
        [replay["roots"][p] for p in receipt["slots"]] == receipt["proof_roots"]
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "current", "panel", "table"):
        parser.add_argument(name, type=Path)
    for name in ("previous-retries", "current-panel", "current-retries"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument(
        "--recheck",
        type=int,
        metavar="SECONDS",
        help="Regenerate and recheck each proof batch, with this fresh time bound.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--calls",
        action="store_true",
        help="Export one joint comparison row per historical input.",
    )
    mode.add_argument(
        "--csv",
        action="store_true",
        help="Export one row per earlier pending VC instead of JSON.",
    )
    args = parser.parse_args()
    if args.recheck is not None and args.recheck <= 0:
        parser.error("positive recheck bound required")
    token = coq_objects.enabled.set(True)
    try:
        result = study(
            args.previous,
            args.current,
            args.panel,
            args.table,
            previous_retries=args.previous_retries,
            current_panel=args.current_panel,
            current_retries=args.current_retries,
            seconds=args.recheck,
        )
    finally:
        coq_objects.enabled.reset(token)
    if args.csv or args.calls:
        rows = result["pairs"] if args.calls else list(evidence_rows(result))
        if rows:
            writer = csv.DictWriter(sys.stdout, rows[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    else:
        print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
