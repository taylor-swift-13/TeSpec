"""Proofs of denied operations, independent of the functional verdict.

A denied access is interpreted at the normalized active footprint. A
false native safety VC is checked under explicit stack layout hypotheses.
Neither route infers reachability by refuting a candidate postcondition.
"""

import json
import re
import subprocess
import time
from hashlib import sha256
from itertools import combinations
from pathlib import Path

import z3

from . import paired_entry, qcp_import as qcp
from .auto_decide import _audited_program, _verified_assumptions
from .auto_original_arm import _compile_original
from .auto_projection import frozen_goal
from .auto_route import _solver_lock
from .errors import JobError
from .itp_schedule import bind_proof_roots, native_negative_for_test
from .native_obligations import _checked_events, _obligation_artifacts


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


STORES = {"ptr": "store_ptr", "u32": "store_uint", "i32": "store_int"}
FAULT = "invalid_safety_vc"
PARAMETER = "SimpleC.SL.CNotation.eval_addr_expr"
HEADER = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""

# The witnesses use QCP's big-endian four-byte stores and its own join.
# A failed split, alignment test, range check or parent conversion fails coqc.
RULES = r"""
Module TeSpecAutoDecide.
Definition wrap (m:Mem.mem) : model :=
  @ConAssertion.mk_Lstate naive_C_Rules.sts m (fun _ => True) (fun _ => False).

Lemma combine p q m n :
  Mem.disjoint m n -> p (wrap m) -> q (wrap n) ->
  (p ** q) (wrap (Mem.merge m n)).
Proof.
  intros D X Y. exists (wrap m), (wrap n).
  split; [|now split].
  split; [apply Mem.disjoint_merge_mem_join; exact D|].
  split; [split|]; cbv; tauto.
Qed.

Lemma octet p v : store_byte p v (wrap (Mem.single_byte_mem p v)).
Proof.
  exists v. split; [apply Byte.eqm_refl |].
  split; [reflexivity|]. split; reflexivity.
Qed.

Ltac separate :=
 unfold Mem.disjoint, Mem.merge, Mem.single_byte_mem;
 let i := fresh "i" in intro i;
 repeat lazymatch goal with
 | |- context [Mem.addr_eqb i ?p] =>
   let H := fresh in destruct (Mem.addr_eqb i p) eqn:H;
    [apply Mem.addr_eqb_eq in H; try solve [lia] |]
 | _ => exact I
 end.

Ltac make_heap :=
 lazymatch goal with
 | |- (naive_C_Rules.sepcon ?l ?r) _ =>
   eapply combine; [shelve | make_heap | make_heap]
 | |- naive_C_Rules.store_byte ?p ?v _ => apply octet
 | |- _ =>
   cbv beta zeta delta [naive_C_Rules.store_int naive_C_Rules.store_ptr
      naive_C_Rules.store_uint naive_C_Rules.andp naive_C_Rules.coq_prop];
   split; [split; [first [assumption | vm_compute; repeat split; congruence] |
      vm_compute; repeat split; congruence] |];
   lazymatch goal with |- naive_C_Rules.store_4byte ?p ?v _ =>
     let a := eval vm_compute in (v / 16777216 mod 256) in
     let b := eval vm_compute in (v / 65536 mod 256) in
     let c := eval vm_compute in (v / 256 mod 256) in
     let d := eval vm_compute in (v mod 256) in
     exists a,b,c,d; split; [reflexivity|make_heap]
   end
 end.
"""


def digest(text):
    return sha256(text.encode()).hexdigest()


def first_failure(records):
    """Only a clean prefix can support a safety counterexample."""
    for index, record in enumerate(records):
        if record["status"] == "VALID":
            continue
        check(record["status"] == "INVALID" and record["kind"] == "safety", "open prefix")
        (root,) = record["proof_roots"]
        check(re.fullmatch(r"[A-Za-z_]\w*_safety_wit_\d+", root), "original safety root")
        return index, root
    raise ValueError("no failing safety obligation")


def footprint(path, args, initial):
    """Ground the whole native spatial antecedent against the fixed entry."""
    (part,) = qcp.assertion_parts(path)
    check(not part["ex"].strip() and not part["pure"].strip(), "non-ground path")
    locals_ = qcp.local_bindings(part)
    check(locals_.keys() == args.keys(), "changed local scope")
    by_address = {}
    for name, (address, _) in locals_.items():
        match = re.fullmatch(re.escape(name) + r"_(\d+)_addr", address)
        check(match and address not in by_address, "local address")
        by_address[address] = (name + "_spec_" + match[1], args[name])
    fixed = {str(c["address"]): c for c in initial}
    check(len(fixed) == len(initial), "duplicate initial cell")
    cells = []
    for item in qcp.split_top(part["spatial"], ";"):
        cell = qcp.spatial(item)
        check(cell["kind"] == "cell" and cell["type"] in STORES, "unsupported storage")
        address = cell["address"]
        if address in by_address:
            place, value = by_address.pop(address)
        else:
            check(address in fixed, "unobserved address")
            entry = fixed.pop(address)
            check(qcp.scalar_type(entry["type"]) == cell["type"], "changed cell type")
            place, value = entry["address"], entry["value"]
        check(type(value) is int and str(value) == cell["value"], "changed cell value")
        cells.append([place, cell["type"], value])
    check(cells and not by_address and not fixed, "incomplete entry footprint")
    return cells


def stack_layout(names, fixed=()):
    """Fresh four-byte stack words and the hypotheses for arbitrary placements."""
    syms = [f"a{i}" for i in range(len(names))]
    labels = " ".join(f'(&("{n}"))' for n in names)
    slots = (p for p in range(4, 2**32, 4) if p not in fixed)
    witness = {name: next(slots) for name in names}
    concrete = " ".join(map(str, witness.values()))
    parameters = " ".join(syms)
    conditions = [rf"CommonAssertion.isvalidptr_int {x} /\ 0 < {x}" for x in syms]
    conditions.extend(
        rf"({x}+4 <= {y} \/ {y}+4 <= {x})"
        for x, y in combinations(syms + [str(n) for n in fixed], 2)
        if x in syms
    )
    bounds = r" /\ ".join(conditions)
    return parameters, labels, witness, concrete, bounds


def proof(root, cells, *, operation=None, precondition=None, bindings=None):
    """Represent the path once. Conversion checks *every* disjunct of the parent."""
    check(re.fullmatch(r"[A-Za-z_]\w*_safety_wit_\d+", root), "invalid safety root")
    names, fixed, stores = [], [], []
    for place, tag, value in cells:
        if type(place) is int:
            check(0 < place < 2**32 and place % 4 == 0, "unaligned or null storage")
            fixed.append(place)
            address = str(place)
        else:
            check(re.fullmatch(r"[a-zA-Z_]\w*_spec_\d+", place), "invalid address label")
            address = f"a{len(names)}"
            names.append(place)
        check(type(value) is int and tag in STORES, "unsupported word")
        lower = -(2**31) if tag == "i32" else 0
        check(lower <= value < lower + 2**32, "word out of range")
        stores.append(f"naive_C_Rules.{STORES[tag]} {address} ({value})")
    check(
        len(names) == len(set(names)) and len(fixed) == len(set(fixed)),
        "aliased storage",
    )
    check(names and len(cells) <= 16, "layout budget")
    parameters, labels, witness, concrete, bounds = stack_layout(names, fixed)
    program = rf"""
Definition layout ({parameters} : Z) := {bounds}.
Definition footprint ({parameters} : Z) := {" ** ".join(stores)}.

"""
    if operation is not None:
        from .safety_obstruction import obstruction

        program += obstruction(root, cells, witness, stores, operation, precondition, bindings)
        return _audited_program(RULES, [program], 3), witness
    check(precondition is None and bindings is None, "incomplete arithmetic claim")
    program += rf"""Lemma checked_0 : forall {parameters}, layout {parameters} ->
  ~ (footprint {parameters} |-- “ False ”).
Proof.
  intros {parameters} HL H. unfold layout in HL.
  repeat match goal with E : _ /\ _ |- _ => destruct E end.
  unfold footprint in H.
  unshelve (eapply H; make_heap); separate.
Qed.

Lemma checked_1 : layout {concrete} /\ ~ (footprint {concrete} |-- “ False ”).
Proof.
  assert (L:layout {concrete}) by
    (vm_compute; repeat split; first [congruence | left; congruence | right; congruence]).
  split; [exact L | apply checked_0; exact L].
Qed.

Lemma checked_2 : layout {labels} -> ~ {root}.
Proof.
  intros L H. apply (checked_0 {labels} L).
  unfold {root} in H. repeat destruct H as [H|H]; exact H.
Qed.
"""
    return _audited_program(RULES, [program], 3), witness


# State the permission obligation directly on QCP byte heaps. Reads require
# a value, writes and ownership transfers require at least a permission.
# A private extension can supply a missing permission but cannot initialize a
# byte that is already owned. No assertion about C reachability is encoded.
ACCESS = r"""
Module TeSpecAutoDecide.
Definition allows (read : bool) (b : mem_var) : Prop :=
  if read then exists v, b = value v else b <> Noperm.

Definition needs (read : bool) (lo hi : Z) (h : Mem.mem) : Prop :=
  forall p, lo <= p < hi -> allows read (h p).

Lemma transfer read lo hi h f whole :
  Mem.mem_join h f whole ->
  (needs read lo hi whole <->
   (forall p, lo <= p < hi -> h p <> Noperm -> allows read (h p)) /\
   (forall p, lo <= p < hi -> h p = Noperm -> allows read (f p))).
Proof.
  intro J. split.
  - intro N. split; intros p R E.
    + rewrite <- (@Mem.mem_join_incl_l h f whole J p E). exact (N p R).
    + rewrite <- (@Mem.mem_join_None1 h f whole p J E). exact (N p R).
  - intros [L R] p B. destruct (h p) eqn:E.
    + rewrite (@Mem.mem_join_None1 h f whole p J E). auto.
    + assert (X : h p <> Noperm) by congruence.
      rewrite (@Mem.mem_join_incl_l h f whole J p X). auto.
    + assert (X : h p <> Noperm) by congruence.
      rewrite (@Mem.mem_join_incl_l h f whole J p X). auto.
Qed.

Definition region := (Z * Z * bool)%type.
Definition present (p : Z) (s : region) :=
  let '(lo, hi, _) := s in andb (Z.leb lo p) (Z.ltb p hi).
Definition bounds (xs : list region) (h : Mem.mem) :=
  forall p, existsb (present p) xs = false -> h p = Noperm.
Definition barred (raw read : bool) (xs : list region) (lo hi p : Z) :=
  lo <= p < hi /\
  (if raw then read = true /\
      existsb (fun s => andb (present p s) (negb (snd s))) xs = true
   else existsb (present p) xs = false) /\
  forall h private whole, bounds xs h -> Mem.mem_join h private whole ->
    (if raw then h p = Noninit else private p = Noperm) ->
    ~ needs read lo hi whole.

Lemma reject (raw read : bool) xs lo hi p :
  lo <= p < hi ->
  (if raw then read = true /\
      existsb (fun s => andb (present p s) (negb (snd s))) xs = true
   else existsb (present p) xs = false) ->
  barred raw read xs lo hi p.
Proof.
  intros P E. split; [exact P|]. split; [exact E|].
  intros h f whole C J B A. apply (transfer _ _ _ _ _ _ J) in A.
  destruct raw.
  - destruct E as [-> _]. destruct A as [L _].
    destruct (L p P ltac:(congruence)) as [v H]. congruence.
  - destruct A as [_ R]. specialize (R p P (C p E)).
    destruct read; simpl in R; [destruct R as [v H]|]; congruence.
Qed.
"""


def _span(obj, bits, *, target=False):
    start, width = obj["address"], obj["width"]
    check(isinstance(start, str) and re.fullmatch(r"0|[1-9][0-9]{0,19}", start),
          "noncanonical address")
    lo = int(start)
    check(type(width) is int and 0 < width <= 2**bits - lo and (lo or target),
          "invalid byte interval")
    return lo, lo + width


def denied(request, reason, bits):
    """Find one byte of deficit, keeping reads distinct from transfers."""
    check(reason == request["fault"] and bits in (32, 64), "fault identity")
    raw = reason == "uninitialized_read"
    read = raw or reason == "missing_read_permission"
    check(read or reason in ("missing_write_permission", "missing_call_permission"), "operation")
    lo, hi = _span(request, bits, target=True)
    private, cells = request["private_slots"], request["owned"]
    check(type(private) is int and private >= 0 and isinstance(cells, list) and len(cells) <= 256,
          "access footprint")
    spans = []
    for c in cells:
        check(type(c["initialized"]) is bool, "invalid access permission")
        spans.append((*_span(c, bits), c["initialized"]))
    spans.sort()
    check(all(x[1] <= y[0] for x, y in zip(spans, spans[1:])), "overlapping cells")
    if raw:
        check((lo, hi, False) in spans, "missing uninitialized cell")
        p = lo
    else:
        p = lo
        for a, b, _ in spans:
            if a <= p < b:
                p = b
        check(p < hi, "owned request")
    return dict(read=read, raw=raw, spans=[list(s) for s in spans], start=lo, end=hi,
                byte=p, private_slots=private)


def access_program(w):
    xs = "nil"
    for lo, hi, init in reversed(w["spans"]):
        xs = f"(cons ({lo},{hi},{str(init).lower()}) {xs})"
    claim = (f"barred {str(w['raw']).lower()} {str(w['read']).lower()} {xs} "
             f"{w['start']} {w['end']} {w['byte']}")
    return _audited_program(ACCESS, [
        f"Lemma checked_0 : {claim}.\n"
        "Proof. apply reject; vm_compute; repeat split; congruence. Qed.\n"
    ], 1)


def _context(case, function):
    raw = json.loads(Path(case["stdout"]).read_bytes())
    native, target = raw["spec_test"], case["target_layout"]
    records, vc = case["vc_results"], case["vc"]
    source = Path(case["generated_source"])
    check(
        case["status"] == "CRASH"
        and raw["functionName"] == vc["function"] == function
        and Path(raw["fileName"]).resolve() == source.resolve()
        and sha256(source.read_bytes()).hexdigest() == case["generated_source_sha256"]
        and native["schema"] == "sac-spec-test/v1"
        and native["vc_semantics"] == "path-vc/v1"
        and native["result_semantics"] == "three-valued-conjunction/v1"
        and native["execution_strategy"] == case["execution_strategy"]
        and native["precondition_result"] == case["precondition_result"] == "SAT"
        and native["scope"] == case["scope"] == "execution"
        and native["instance"]["entry_branch"] == case["instance"]["entry_branch"] > 0
        and not native["limit_reason"]
        and native["vc_results"] == records
        and not native["instance"].get("external_calls")
        and not case["instance"].get("pending_effect_vcs")
        and native["resource_transfers"] == native["abstraction_events"] == []
        and native["sampling_events"] == []
        and native["target_layout"] == target == vc["target_layout"]
        and target["memory_rules"] == "naive_C_Rules"
        and target["architecture_bits"] == native["architecture_bits"] == 32
        and target["byte_order"] == "big"
        and target["pointer_size"] == 4,
        "unsupported safety context",
    )
    return raw


def safety_vc(case, raw, function):
    native, records = raw["spec_test"], case["vc_results"]
    check(
        case["reason"] == FAULT
        and native["overall"] == case["executor_reported_status"] == "FAIL"
        and native["test_result"] == case["test_result"] == "FAIL"
        and native["completed"] is True
        and _checked_events(case, native, function),
        "unexpected native execution",
    )
    initial = [
        {"address": int(c["address"]), "value": int(c["value"]), "type": c["type"]}
        for c in native["instance"]["initial_memory"]
    ]
    check(initial == case["instance"]["initial_memory"], "changed entry")
    index, root = first_failure(records)
    owners = bind_proof_roots(function, records, _obligation_artifacts(case, raw))
    check(
        owners.get("proof_of_" + root) == index and native_negative_for_test(case, records, owners),
        "unverified native owner",
    )
    cells = footprint(records[index]["path"], case["arguments"], initial)
    program, layout = proof(root, cells)
    return dict(index=index, root=root, cells=cells, layout=layout), program


def checked_diagnostic(case, function, deadline):
    """Produce a conditional diagnostic. Its proof never authorizes a return."""
    raw = _context(case, function)
    native, vc = raw["spec_test"], case["vc"]
    reason = case["reason"]
    if reason == FAULT:
        kind, count, expected = "safety_vc", 3, [PARAMETER]
        # The spatial importer normalizes numeric expressions in the shared Z3 context.
        with _solver_lock:
            witness, program = safety_vc(case, raw, function)
        goal = frozen_goal(case, case["target_layout"])
    else:
        kind, count, expected = "denied_access", 1, []
        request = native["instance"]["denied_access"]
        check(
            native["overall"] == case["executor_reported_status"] == "CRASH"
            and native["test_result"] == case["test_result"] == "UNKNOWN"
            and native["completed"] is False
            and reason == raw["errormessage"]["fault_code"]
            and case["instance"]["denied_access"] == request
            and all(r["status"] == "VALID" for r in native["vc_results"]),
            "unexpected access stop",
        )
        witness = denied(request, reason, native["architecture_bits"])
        # A denied operation has no generated parent VC. Its obligation
        # depends only on QCP's memory model and the active byte intervals.
        goal, program = HEADER.encode(), access_program(witness)
        vc = dict(files={"goal": "Denial.v"}, qcip_root=vc["qcip_root"], target_layout=case["target_layout"],
                  coq_dependencies=[], generated_coq_dependencies=[], runtime_dependencies=[])
    check_info = _verify(vc, goal, program, count, expected, deadline)
    return dict(schema="tespec-safety-evidence/v1", kind=kind, reason=reason, witness=witness,
                source_sha256=case["generated_source_sha256"], **check_info)


def _verify(vc, goal, program, count, expected, deadline):
    compiler = {}
    roots = tuple(f"checked_{i}" for i in range(count))
    output = _compile_original(
        vc, None, goal, program, deadline, compiler_evidence=compiler,
        request=paired_entry.Original(roots, ()) if paired_entry.active_pair() else None,
    )
    check(
        _verified_assumptions(output, count) == expected
        and all(f"TESPEC_DECIDE_ROOT {i}\nClosed under the global context\n" in output
                for i in range(count - 1)),
        "unexpected safety proof assumptions",
    )
    return dict(
        assumptions=expected,
        goal_sha256=sha256(goal).hexdigest(), program_sha256=digest(program),
        prelude_sha256=compiler["qcp_prelude_object_sha256"], compiler_sha256=compiler["sha256"],
    )


def _recover(case, function, source):
    """Validate an independently replayed stop against the original diagnostic."""
    from .core import specialize_entry_source
    from .safety_prefix import recover

    receipt = case["safety_evidence"]
    raw = _context(case, function)
    unit, _ = specialize_entry_source(Path(source).read_text(), function, case["bindings"],
                                      case["spec"], argument_bindings=case["arguments"])
    check(not case["type_bindings"] and
          digest(unit) == receipt["source_sha256"] == case["generated_source_sha256"],
          "different specialization")
    return recover(case, function, raw["spec_test"])


def _record(case, replay, result, context, batch):
    receipt = case["safety_evidence"]
    check(all(result[k] == receipt[k] for k in ("goal_sha256", "compiler_sha256", "prelude_sha256")),
          "changed proof context")
    case["safety_realization"] = dict(
        schema="tespec-safety-realization/v1", replay=replay, entry=context, batch=batch,
        source_sha256=receipt["source_sha256"], diagnostic_sha256=receipt["program_sha256"],
        **result,
    )


def _arithmetic(case, replay, deadline):
    from .safety_obstruction import entry_context
    from .safety_prefix import align_layout

    goal = frozen_goal(case, case["target_layout"])
    witness = case["safety_evidence"]["witness"]
    align_layout(replay, witness)
    context = entry_context(case, goal, witness["root"])
    program, layout = proof(witness["root"], witness["cells"],
                            operation=replay["operation"], **context)
    check(layout == witness["layout"], "inconsistent stack")
    result = _verify(case["vc"], goal, program, 3, [PARAMETER], deadline)
    _record(case, replay, result, context, [case["id"]])


_RECOVERABLE = (ValueError, KeyError, TypeError, OSError, JobError, subprocess.SubprocessError,
                AttributeError, RecursionError, z3.Z3Exception)


def _access_batch(group, deadline):
    """Share one fixed library import. Audit a separate closed lemma per access."""
    from .safety_access import realization_program

    if not group or time.monotonic() >= deadline:
        return
    try:
        first = group[0][0]
        vc = dict(files={"goal": "Realization.v"}, qcip_root=first["vc"]["qcip_root"],
                  target_layout=first["target_layout"], coq_dependencies=[],
                  generated_coq_dependencies=[], runtime_dependencies=[])
        check(all(c["vc"]["qcip_root"] == vc["qcip_root"] and c["target_layout"] == vc["target_layout"]
                  for c, _ in group), "mixed access environment")
        program = realization_program([r for _, r in group])
        result = _verify(vc, HEADER.encode(), program, len(group), [], deadline)
        batch = [c["id"] for c, _ in group]
        for case, replay in group:
            _record(case, replay, result, {}, batch)
    except _RECOVERABLE:
        if len(group) > 1:
            mid = len(group) // 2
            _access_batch(group[:mid], deadline)
            _access_batch(group[mid:], deadline)


def audit_stops(report, timeout_ms):
    """Spend at most one additional proof budget across all diagnostics in this job."""
    deadline = time.monotonic() + timeout_ms / 1000
    accesses, arithmetic = [], []
    for case in report["results"]:
        for field in ("safety_check", "safety_evidence", "safety_realization", "safety_refutation"):
            case.pop(field, None)
        if case["status"] != "CRASH" or time.monotonic() >= deadline:
            continue
        try:
            receipt = checked_diagnostic(case, report["function"], deadline)
            case["safety_evidence"] = receipt
            replay = _recover(case, report["function"], report["source"])
            queue = arithmetic if receipt["kind"] == "safety_vc" else accesses
            queue.append((case, replay))
        except _RECOVERABLE:
            # Absence of a receipt leaves the original diagnostic intact.
            continue
    for start in range(0, len(accesses), 16):
        _access_batch(accesses[start:start + 16], deadline)
    for case, replay in arithmetic:
        if time.monotonic() >= deadline:
            break
        try:
            _arithmetic(case, replay, deadline)
        except _RECOVERABLE:
            continue
    if accesses:
        from .safety_entry import audit_access

        audit_access(report, deadline)
    if accesses or arithmetic:
        from .auto_first_event import audit

        audit(report, deadline)
