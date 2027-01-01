"""Audit call projection receipts, then challenge Auto with wrong proposals.

Read the completed main_study archive without editing it. Only a fresh Auto
replay sees the changed proposal. Positive checks audit the archived kernel
receipts and their original roots; they do not rerun the proof compiler.
Relation images (R) travel in the batch argument. Ground propositions (P)
are answered on demand over a separate channel. By default replay B and Z.
With --all-kinds also perturb an image and a true predicate answer.
"""

import argparse
import json
import math
import re
import sys
import time
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import effect_queries, effect_words
from spectest.auto_decide import _TACTICS, _audited_program, check_original_decision
from spectest.auto_vc import path_record
from spectest.core import run_job
from spectest.itp_schedule import bind_proof_roots
from spectest.native_obligations import _obligation_artifacts
from spectest.run_certificates import _checked_kernel_refinement
from tools.benchmark.effect_study import (
    check,
    check_policies,
    collect,
    digest,
    read,
    sha,
    unique,
)
from tools.benchmark.main_study import save
from tools.benchmark.vc_transitions import context

MODES = ("inline", "modular")


def proposal_channels(case):
    """Return distinct submitted values and their audit metadata.

    The batch digest is also the input to the B/Z mutation replay. Never
    merge on-demand answers into it. Each unanswered request still belongs
    to the transcript, but cannot supply evidence for a projected branch.
    """
    query = case.get("projection_query")
    row, values = {}, {}
    command = case.get("command") or []
    if query:
        proposals, seconds = query["proposals"], query["duration_seconds"]
        check(
            isinstance(proposals, dict)
            and proposals
            and type(seconds) in (int, float)
            and math.isfinite(seconds)
            and seconds >= 0,
            "invalid proposal query",
        )
        for key, value in proposals.items():
            check(
                isinstance(key, str)
                and key[:2] in ("Z:", "B:", "R:")
                and isinstance(value, str)
                and re.fullmatch(r"0|-?[1-9][0-9]*", value)
                and (not key.startswith("B:") or value in ("0", "1"))
                and (
                    not key.startswith("R:")
                    or (key.count("?") == 1 and re.search(r"[(,]\?[,)]", key))
                ),
                "invalid batch proposal",
            )
        check(command.count("--effect-values") == 1, "missing proposal argument")
        row.update(
            query_seconds=seconds,
            proposals_sha256=digest(proposals),
            query_manifest_sha256=sha(Path(query["manifest"])),
        )
        if images := sum(k.startswith("R:") for k in proposals):
            row["relation_proposals"] = images
        values.update(proposals)
    elif "projection_query_error" in case:
        row["query_error"] = True

    if "--effect-values" in command:
        index = command.index("--effect-values") + 1
        check(
            command.count("--effect-values") == 1 and index < len(command),
            "invalid proposal argument",
        )
        # Other arguments under this flag can be later word requests.
        # Check the scalar sub-batch exactly, including duplicate keys.
        encoded = [
            item
            for item in command[index].split(";")
            if item[:2] in ("Z:", "B:", "R:", "P:", "N:")
        ]
        check(
            sorted(encoded) == sorted(f"{k}={v}" for k, v in values.items()),
            "unsubmitted proposal",
        )

    requests = case.get("predicate_queries", {})
    check(isinstance(requests, dict), "invalid predicate transcript")
    if requests:
        answers = {}
        for key, bit in requests.items():
            check(
                isinstance(key, str)
                and (key.startswith("P:") or (
                    key.startswith("N:") and key.count("?") == 1
                    and re.search(r"[(,]\?[,)]", key)
                ))
                and (bit is None or type(bit) is bool),
                "invalid predicate answer",
            )
            if bit is not None:
                answers[key] = "1" if bit else "0"
        row.update(
            predicate_queries=len(requests),
            predicate_answers=len(answers),
            predicate_queries_sha256=digest(requests),
        )
        values.update(answers)
    if requests or values:
        row["proposals"] = len(values)
    return values, row


def guard_receipt(case, native, owners, projection):
    """Check the proof for this occurrence, never credit another batch member."""
    i = projection["guard_vc"]
    check(type(i) is int and 0 <= i < len(native), "missing guard")
    old, result = native[i], case["vc_results"][i]
    roots = old.get("proof_roots", [])
    check(old["status"] == "UNKNOWN" and old["kind"] == "partial_solve", i)
    check(
        all(
            old.get(k) == result.get(k)
            for k in ("kind", "line", "goal", "path", "proof_roots")
        ),
        i,
    )
    row = dict(projection, roots=roots, status=result["status"])
    if result["status"] != "VALID":
        check(
            case["status"] == case["test_result"] == "UNKNOWN"
            and not case["instance"]["complete"],
            "unverified projection determined a result",
        )
        if decision := result.get("auto_decision"):
            artifact = Path(decision["artifact"])
            check(sha(artifact) == decision["sha256"], artifact)
            body = read(artifact)
            check(body["vc_index"] == i and body["input"]["vc"] == old, artifact)
            row.update(receipt_sha256=decision["sha256"], reason=body["reason"])
        return row
    check(
        roots and all(owners.get("proof_of_" + r) == i for r in roots), "foreign root"
    )
    decision = result["auto_decision"]
    check(
        decision in case["auto_route"]["results"]
        and decision["vc_index"] == i
        and decision["status"] == "VALID"
        and decision["certificate"] == "KERNEL_CHECKED",
        "unverified guard",
    )
    artifact = Path(decision["artifact"])
    check(sha(artifact) == decision["sha256"], artifact)
    proof = read(artifact)
    check(
        proof["vc_index"] == i
        and proof["certificate"] == "KERNEL_CHECKED"
        and proof.get("prior_reason") == "result_projection"
        and _checked_kernel_refinement(case, proof, native, i),
        artifact,
    )
    return dict(
        row,
        certificate=proof["certificate"],
        proof_sha256=proof["proof_program_sha256"],
        receipt_sha256=decision["sha256"],
        compiler_sha256=proof["compiler"]["sha256"],
    )


def audit(case, provenance):
    projections = (case.get("instance") or {}).get("result_projections", [])
    if case.get("instance") and case.get("stdout"):
        path = Path(case["stdout"])
        executor = read(path)
        native = executor["spec_test"]
        check(
            native["instance"].get("result_projections", []) == projections,
            "changed native projections",
        )
    else:
        check(not projections, "missing native observations")
    proposals, row = proposal_channels(case)
    if not projections:
        return row
    check(proposals, "missing proposal query")
    check(len(native["vc_results"]) == len(case["vc_results"]), "changed VC count")
    unique(projections, lambda p: p["guard_vc"])
    for p in projections:
        check(p["term"] in proposals and proposals[p["term"]] == p["value"], p)
    owners = {}
    row["executor_sha256"] = sha(path)
    if case["execution_completed"]:
        goal, identity = context(provenance, case)
        owners = bind_proof_roots(
            executor["functionName"],
            native["vc_results"],
            _obligation_artifacts(case, executor),
        )
        row.update(goal_sha256=goal, context_sha256=identity)
    row["guards"] = [
        guard_receipt(case, native["vc_results"], owners, p) for p in projections
    ]
    if any("receipt_sha256" in g for g in row["guards"]):
        check(case["auto_route"]["executor_sha256"] == row["executor_sha256"], path)
    return row


def inventory(folder, *, all_kinds=False):
    policies = {}
    run, points = collect(folder, policies=policies)
    check_policies(policies, policies)
    rows = []
    for group in read(folder / "manifest.json"):
        task = group["task"]
        work = (folder if "paired" in group else folder / "fallback") / task
        pair = read(work / "report.json")
        for mode in MODES:
            branch = pair["branches"].get(mode)
            data = read(Path(branch["report"])) if branch else {}
            cases = unique(data.get("results", []), lambda c: c["id"])
            if branch:
                branch_hash = sha(Path(branch["report"]))
            for point in group["inputs"]:
                uid = point["id"]
                facts, values = points[(*task.split("/"), uid)]
                row = {
                    "task": task,
                    "input": uid,
                    "mode": mode,
                    "entry": facts["entry"],
                    "status": values[mode],
                    "bind_sha256": facts["bind_sha256"],
                }
                case = cases.get(uid)
                if case is not None:
                    check(case["status"] == row["status"], uid)
                    row.update(audit(case, data["provenance"]))
                    if "guards" in row:
                        if (
                            all_kinds
                            and row["entry"] == "C"
                            and row["status"] == "PASS"
                            and any(g["term"].startswith("P:") for g in row["guards"])
                        ):
                            row["predicate_transcript"] = case["predicate_queries"]
                        row.update(
                            report_sha256=branch_hash,
                            main_sha256=facts["main_sha256"],
                            entry_sha256=facts["entry_sha256"],
                            original_vcs=len(case["vc_results"]),
                        )
                else:
                    check(row["status"] == "NOT_RUN", uid)
                rows.append(row)
    check(len(rows) == len(points) * len(MODES), "incomplete inventory")
    return run, rows


def summary(rows):
    guards = [g for row in rows for g in row.get("guards", ())]
    audited = [g for g in guards if g.get("certificate") == "KERNEL_CHECKED"]
    stats = {
        "inputs": len(rows),
        "entry": Counter(r["entry"] for r in rows),
        "statuses": Counter(r["status"] for r in rows),
        "query_inputs": sum(
            "query_seconds" in r or "predicate_queries" in r for r in rows
        ),
        "query_errors": sum("query_error" in r for r in rows),
        "query_seconds": round(math.fsum(r.get("query_seconds", 0) for r in rows), 6),
        "proposals": sum(r.get("proposals", 0) for r in rows),
        "projected_inputs": sum(bool(r.get("guards")) for r in rows),
        "projected_statuses": Counter(r["status"] for r in rows if r.get("guards")),
        "guard_vcs": len(guards),
        "kinds": Counter(g["term"][0] for g in guards),
        "kernel_checked_guard_vcs": len(audited),
        "kernel_checked_guard_roots": sum(len(g["roots"]) for g in audited),
    }
    # Keep historical B/Z ledgers directly recomputable. For runs using
    # both transports, count a mixed input once and time only its batch.
    if any("predicate_queries" in r or "relation_proposals" in r for r in rows):
        answers = sum(r.get("predicate_answers", 0) for r in rows)
        stats.update(
            batch_inputs=sum("query_seconds" in r for r in rows),
            batch_proposals=stats["proposals"] - answers,
            predicate_inputs=sum("predicate_queries" in r for r in rows),
            predicate_queries=sum(r.get("predicate_queries", 0) for r in rows),
            predicate_answers=answers,
            relation_proposals=sum(r.get("relation_proposals", 0) for r in rows),
            kernel_checked_kinds=Counter(g["term"][0] for g in audited),
        )
    return stats


def predicate_transcript(row):
    answers = row.get("predicate_transcript")
    check(
        isinstance(answers, dict)
        and digest(answers) == row["predicate_queries_sha256"]
        and len(answers) == row["predicate_queries"]
        and sum(v is not None for v in answers.values()) == row["predicate_answers"]
        and all(
            isinstance(k, str) and k.startswith(("P:", "N:")) and (v is None or type(v) is bool)
            for k, v in answers.items()
        ),
        "changed predicate transcript",
    )
    return answers


def predicate_targets(row):
    """Pair a true answer with a certified exclusion on the same operands.

    The original false answer excludes its own alternative. Turning that bit
    on usually generates no new VC. Instead withhold that exclusion and
    challenge a true answer. Equal arguments are only a selection heuristic:
    the new VC must be exercised and independently proved false.
    """
    if not any(g["term"].startswith("P:") for g in row.get("guards", ())):
        return
    answers = predicate_transcript(row)
    for g in row["guards"]:
        if (
            g.get("certificate") != "KERNEL_CHECKED"
            or g.get("status") != "VALID"
            or not g["term"].startswith("P:")
            or g["value"] != "0"
        ):
            continue
        check(answers.get(g["term"]) is False, "missing certified exclusion")
        for key, bit in answers.items():
            if bit is True and key.partition("(")[2] == g["term"].partition("(")[2]:
                yield {
                    "term": key,
                    "value": "1",
                    "withheld": g["term"],
                    "withheld_guard_vc": g["guard_vc"],
                }


def select(rows, kind):
    """Smallest passing C input by guard count, VC count, then lexical order."""
    choices = []
    for row in rows:
        if row["status"] != "PASS" or row["entry"] != "C":
            continue
        targets = (
            predicate_targets(row)
            if kind == "P"
            else (
                g
                for g in row.get("guards", ())
                if g["term"].startswith(kind + ":")
                and g.get("certificate") == "KERNEL_CHECKED"
            )
        )
        for guard in targets:
            rank = (
                len(row["guards"]),
                row["original_vcs"],
                row["task"],
                row["input"],
                row["mode"],
                guard["term"],
                guard["withheld_guard_vc"] if kind == "P" else guard["guard_vc"],
            )
            choices.append((rank, row, guard))
    check(choices, f"no accepted {kind} guard")
    _, row, guard = min(choices, key=lambda x: x[0])
    return row, guard


def verify_rejection(case, key, value):
    used = [
        p["guard_vc"]
        for p in case["instance"].get("result_projections", ())
        if p["term"] == key and p["value"] == value
    ]
    check(
        used and case["execution_completed"], "mutant was not exercised to completion"
    )
    pending = case["instance"].get("pending_effect_vcs", [])
    check(
        all(type(i) is int and 0 <= i < len(case["vc_results"]) for i in pending)
        and all(
            type(i) is int
            and i in pending
            and case["vc_results"][i]["status"] == "UNKNOWN"
            and case["vc_results"][i]["kind"] == "partial_solve"
            and case["vc_results"][i].get("proof_roots")
            for i in used
        ),
        "mutant lacks an unresolved guard",
    )
    check(
        not case["instance"]["complete"]
        and case["status"] == case["overall"] == case["test_result"] == "UNKNOWN"
        and case["satisfied"] is None,
        "mutant leaked a verdict",
    )
    return used


def replacement(guard):
    kind, old = guard["term"][:2], int(guard["value"])
    check(kind in ("B:", "Z:", "P:", "R:"), "unsupported control")
    if kind == "R:":
        return str(old + 1)
    return str(old - 1 if old > 0 else old + 1)


@contextmanager
def perturb(row, guard):
    key, new = guard["term"], replacement(guard)
    if key.startswith("P:"):
        check(guard in predicate_targets(row), "unbound predicate target")
        evaluate = effect_queries.GroundQueries.evaluate
        observed = {}

        def change_bit(self, term):
            bit = evaluate(self, term)
            if term in (key, guard["withheld"]):
                observed[term] = bit
            if term == key:
                return False
            if term == guard["withheld"]:
                return None
            return bit

        with patch.object(effect_queries.GroundQueries, "evaluate", change_bit):
            yield
        # evaluate runs in a worker that converts evaluation errors into
        # unanswered queries. Check the actual old answers in this thread.
        check(
            observed.get(key) is True and observed.get(guard["withheld"]) is False,
            "unexercised predicate pair",
        )
        return
    compute = effect_words.scalar_proposals

    def change(*args):
        proposals = compute(*args)
        check(digest(proposals) == row["proposals_sha256"], "changed control batch")
        check(proposals.get(key) == guard["value"], "wrong original proposal")
        return {**proposals, key: new}

    with patch.object(effect_words, "scalar_proposals", change):
        yield


_FIXED_INDEX_SCRIPT = "e8b5d65b3992a16e60a1f1d1b08d87f679aba7b7979b0767da5847f4f2bbf329"


_ARCHIVED_PRELUDE = ROOT / "paper/evidence/joins-proof-prelude.v.inc"


def archived_tactics():
    """Proof scripts depend on the tactics as they were at publication."""
    prelude = _ARCHIVED_PRELUDE.read_bytes()
    check(
        sha256(prelude).hexdigest()
        == "abc4d1f27a5bad01a1251fb5081d8f9caea790d184bf87503941244d0caf824b",
        "changed archived refutation prelude",
    )
    return prelude.decode()


def _refutation_tactics(script_sha256):
    """Recover the fixed-index prelude only for its archived generator."""
    if script_sha256 != _FIXED_INDEX_SCRIPT:
        return _TACTICS
    tactics = (
        archived_tactics().replace("Ltac split_index_upto top :=", "Ltac split_index :=")
        .replace("let cover := cases x top in", "let cover := cases x 7%nat in")
        .replace("Ltac split_index := split_index_upto 7%nat.\n", "")
    )
    check(
        sha256(tactics.encode()).hexdigest()
        == "e7ec547a91cfe9df85f6af2d37ed8aeb943ede54db5aaaa7133a31036959dcc2",
        "changed archived refutation prelude",
    )
    return tactics


def refutation_program(roots, *, script_sha256=None):
    """Negate the actual guarded entailments, without decoding proposal text."""
    lemmas = [
        rf"""
Lemma checked_{i} : Coq.Init.Logic.not {r}.
Proof.
  unfold {r}. intro claim.
  repeat match goal with H : _ \/ _ |- _ => destruct H as [H|H] end;
    specialize (claim (@SimpleC.SL.ConAssertion.empty_state naive_C_Rules.sts)
      (Coq.Init.Logic.conj Coq.Init.Logic.I
       (@SimpleC.SL.ConAssertion.empty_state_is_empty naive_C_Rules.sts)));
    cbv beta iota zeta delta [naive_C_Rules.coq_prop] in claim;
    lazymatch type of claim with
    | _ /\ _ => destruct claim as [H _]; vm_compute in H; intuition congruence
    | _ => apply claim; vm_compute; intuition congruence
    end.
Qed.
"""
        for i, r in enumerate(roots)
    ]
    return _audited_program(_refutation_tactics(script_sha256), lemmas, len(roots))


def refute_guards(work, case, used):
    """Post-run audit only. Never feed a negative certificate back to Auto."""
    native = read(Path(case["stdout"]))
    vcs = native["spec_test"]["vc_results"]
    owners = bind_proof_roots(
        native["functionName"], vcs, _obligation_artifacts(case, native)
    )
    roots = [root for i in used for root in vcs[i]["proof_roots"]]
    check(
        len(roots) == len(set(roots))
        and all(
            owners.get("proof_of_" + r) == i
            for i in used
            for r in vcs[i]["proof_roots"]
        ),
        "unowned negative guard",
    )
    # Compile one audit, even if a cached answer was consumed many times.
    record = path_record(case["target_layout"], dict(vcs[used[0]], proof_roots=roots))
    proof = check_original_decision(
        case, record, time.monotonic() + 60, refutation_program
    )
    path = work / "guard-refutation.json"
    save(path, dict(proof, guard_vcs=used, polarity="negated"))
    return {
        "polarity": "negated",
        "roots": roots,
        "certificate": proof["certificate"],
        "assumptions": proof["assumptions"],
        "goal_sha256": proof["goal_sha256"],
        "proof_sha256": proof["proof_program_sha256"],
        "compiler_sha256": proof["compiler"]["sha256"],
        "receipt_sha256": sha(path),
    }


def verify_added_control(row, target, control, *, script_sha256=None):
    """Recheck the portable P/R selection, mutation and negative proof links."""
    term = target["term"]
    mutant = control["mutant"]
    check(
        row["status"] == "PASS"
        and row["entry"] == "C"
        and control["status"]
        == control["test_result"]
        == control["overall"]
        == "UNKNOWN"
        and control["satisfied"] is None
        and control["complete"] is False
        and control["execution_completed"] is True,
        "provisional result",
    )
    check(
        term[:2] in ("P:", "R:")
        and control["term"] == term
        and control["original"] == target["value"]
        and control["replacement"] == replacement(target),
        "wrong intervention",
    )
    if term.startswith("P:"):
        answers = predicate_transcript(mutant)
        withheld = target["withheld"]
        check(
            target in predicate_targets(row)
            and control["withheld"] == withheld
            and control["withheld_guard_vc"] == target["withheld_guard_vc"]
            and mutant.get("proposals_sha256") == row.get("proposals_sha256")
            and answers.get(term) is False
            and withheld in answers
            and answers[withheld] is None
            and all(
                v is row["predicate_transcript"][k]
                for k, v in answers.items()
                if k in row["predicate_transcript"] and k not in (term, withheld)
            ),
            "wrong predicate intervention",
        )
        check(
            all(g["term"] != withheld for g in mutant["guards"]),
            "withheld exclusion used",
        )
    else:
        batch = control["original_batch"]
        check(
            target in row["guards"]
            and target.get("certificate") == "KERNEL_CHECKED"
            and digest(batch) == row["proposals_sha256"]
            and batch.get(term) == target["value"]
            and digest({**batch, term: control["replacement"]})
            == mutant["proposals_sha256"],
            "wrong image intervention",
        )
    guards = unique(mutant["guards"], lambda g: g["guard_vc"])
    used = control["mutated_guard_vcs"]
    check(
        used
        and all(
            type(i) is int and 0 <= i < mutant["original_vcs"]
            for i in used + control["pending"]
        )
        and used == [i for i, g in guards.items() if g["term"] == term]
        and set(used) <= set(control["pending"])
        and all(
            guards[i]["value"] == control["replacement"]
            and guards[i]["status"] == "UNKNOWN"
            and guards[i]["roots"]
            and "certificate" not in guards[i]
            and guards[i].get("reason") == "result_projection"
            and len(guards[i]["receipt_sha256"]) == 64
            for i in used
        ),
        "unverified mutant receipts",
    )
    proof = control["refutation"]
    roots = [r for i in used for r in guards[i]["roots"]]
    check(
        proof["polarity"] == "negated"
        and proof["certificate"] == "KERNEL_CHECKED"
        and proof["roots"] == roots
        and len(set(roots)) == len(roots)
        and proof["goal_sha256"] == mutant["goal_sha256"] != row["goal_sha256"]
        and proof["proof_sha256"]
        == sha256(
            refutation_program(roots, script_sha256=script_sha256).encode()
        ).hexdigest()
        and proof["assumptions"] == []
        and all(len(proof[k + "_sha256"]) == 64 for k in ("compiler", "receipt")),
        "unbound guard refutation",
    )


def challenge(folder, work, row, guard):
    task, uid, mode = row["task"], row["input"], row["mode"]
    path = Path(read(folder / task / "report.json")["branches"][mode]["report"])
    check(sha(path) == row["report_sha256"], path)
    branch = read(path)
    [original] = [c for c in branch["results"] if c["id"] == uid]
    policy = path.parent / "job.json"
    check(sha(policy) == branch["provenance"]["job_sha256"], policy)
    job = read(policy)
    [binding] = [b for b in job["binds"] if b["id"] == uid]
    check(digest(binding) == row["bind_sha256"], "changed input")
    check(
        sha(Path(job["qcp"]["binary"])) == branch["provenance"]["binary_sha256"],
        "executor",
    )
    job.pop("output_dir", None)
    job["binds"] = [binding]
    work.mkdir(parents=True)
    save(work / "job.json", job)
    key, old = guard["term"], guard["value"]
    new = replacement(guard)
    with perturb(row, guard):
        replay = run_job(work / "job.json", work)
    for name in (
        "binary_sha256",
        "source_sha256",
        "runtime_source_sha256",
        "included_source_sha256",
    ):
        check(replay["provenance"][name] == branch["provenance"][name], name)
    [changed] = replay["results"]
    for field in (
        "arguments",
        "bindings",
        "type_bindings",
        "spec",
        "target_layout",
        "execution_strategy",
        "call_vc",
        "assertion_vc",
        "invariant_vc",
    ):
        check(original[field] == changed[field], field)
    check(
        changed["instance"]["initial_memory"] == original["instance"]["initial_memory"],
        "changed entry memory",
    )
    expected = dict(original.get("projection_query", {}).get("proposals", {}))
    if not key.startswith("P:"):
        expected[key] = new
    check(
        changed.get("projection_query", {}).get("proposals", {}) == expected,
        "different mutation",
    )
    used = verify_rejection(changed, key, new)
    control = {
        "task": task,
        "input": uid,
        "mode": mode,
        "main_sha256": row["main_sha256"],
        "entry_sha256": row["entry_sha256"],
        "bind_sha256": row["bind_sha256"],
        "term": key,
        "original": str(old),
        "replacement": new,
        "mutated_guard_vcs": used,
        "report_sha256": sha(work / "report.json"),
        "status": changed["status"],
        "test_result": changed["test_result"],
        "reason": changed["reason"],
        "complete": changed["instance"]["complete"],
        "pending": changed["instance"]["pending_effect_vcs"],
        "mutant": audit(changed, replay["provenance"]),
    }
    if key.startswith("P:"):
        check(
            original["predicate_queries"] == row["predicate_transcript"],
            "different predicate input",
        )
        control.update(
            withheld=guard["withheld"], withheld_guard_vc=guard["withheld_guard_vc"]
        )
        control["mutant"]["predicate_transcript"] = changed["predicate_queries"]
    elif key.startswith("R:"):
        control["original_batch"] = original["projection_query"]["proposals"]
    if key.startswith(("P:", "R:")):
        control.update(
            {k: changed[k] for k in ("overall", "satisfied", "execution_completed")}
        )
        control["mutant"]["original_vcs"] = len(changed["vc_results"])
        control["refutation"] = refute_guards(work, changed, used)
        verify_added_control(row, guard, control)
    return control


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="completed main_study archive")
    parser.add_argument("work", type=Path, help="fresh output directory")
    parser.add_argument(
        "--audit-only", action="store_true", help="skip negative replays"
    )
    parser.add_argument(
        "--all-kinds", action="store_true", help="also challenge P and R"
    )
    args = parser.parse_args()
    folder, work = args.folder.resolve(), args.work.resolve()
    work.mkdir(parents=True)
    run, rows = inventory(folder, all_kinds=args.all_kinds)
    stats = {mode: summary([r for r in rows if r["mode"] == mode]) for mode in MODES}
    result = {
        "schema": "tespec-projection-controls/v1",
        "binary_sha256": run["binary_sha256"],
        "script_sha256": sha(Path(__file__)),
        "run_sha256": sha(folder / "run.json"),
        "manifest_sha256": sha(folder / "manifest.json"),
        "selection": select.__doc__,
        "timing": "Sum of recorded projection_query durations in seconds. Overlapping workers count separately. On-demand predicate requests run inside the executor and have no separate duration.",
        "summary": stats,
        "c_main": {
            mode: summary([r for r in rows if r["mode"] == mode and r["entry"] == "C"])
            for mode in MODES
        },
        "inputs": rows,
        "controls": {},
    }
    print(json.dumps(stats, indent=2), flush=True)
    if not args.audit_only:
        for kind in ("B", "Z", "P", "R") if args.all_kinds else ("B", "Z"):
            control = challenge(folder, work / kind, *select(rows, kind))
            result["controls"][kind] = control
            print(
                kind, control["task"], control["input"], control["status"], flush=True
            )
    save(work / "projections.json", result)


if __name__ == "__main__":
    main()
