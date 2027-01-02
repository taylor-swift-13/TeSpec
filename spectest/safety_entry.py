"""Refute a first typed access from a checked Require on the same heap.

The QCP body run stopped before producing a parent. A separate Require-only
run obtains the original entry assertion. The claim is the local access rule
used by QCP, never an invented parent name or a conclusion about Ensure.
"""

import json
import re
import subprocess
import time
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import auto_safety as safety, core, safety_access as access
from .auto_definitions import frozen_bytes, require

SCHEMA = "tespec-access-refutation/v1"
_ID = r"[A-Za-z_][A-Za-z_0-9]*"
_REJECT = safety._RECOVERABLE + (IndexError,)


def _digest(data):
    return safety.digest(json.dumps(data, sort_keys=True, separators=(",", ":")))


def _context(report):
    """Only for a live, locally generated report. Ignore commands in artifacts."""
    p = report["provenance"]
    job, source = Path(report["job"]), Path(report["source"])
    data = json.loads(frozen_bytes(job, p["job_sha256"]))
    cfg = core._parse_qcp_config(data, job.parent, source.parent)
    unit = frozen_bytes(source, p["source_sha256"]).decode()
    signatures = core.source_with_local_includes(
        source, cfg.include_dirs, primary_source=unit
    )
    require(
        report["spec_file"] is None
        and data["function"] == report["function"]
        and re.fullmatch(_ID, data["function"])
        and core._resolve(job.parent, data["source"], "source") == source
        and safety.digest(signatures) == p["included_source_sha256"]
        and cfg.architecture_bits == 32
        and str(cfg.binary) == report["qcp_binary"]
        and core._sha256(cfg.binary) == p["binary_sha256"],
        "changed local probe context",
    )
    return cfg, unit


def _candidate(report, cfg, unit, case):
    """Recover the selected spec and access independently of the diagnostics."""
    fn = report["function"]
    selected, spec = core.specialize_entry_source(
        unit, fn, case["bindings"], case["spec"], argument_bindings=case["arguments"]
    )
    prior, diag = case["safety_realization"], case["safety_evidence"]
    (pre,) = case["preconditions"]
    require(
        case["vc"]["status"] == "not_generated"
        and case["vc"]["files"]["goal"] is None
        and Path(case["vc"]["qcip_root"]) == cfg.qcip_root
        and pre["status"] == "SAT"
        and pre["goal"] == fn + "_precondition_wit_1"
        and case["instance"]["entry_branch"] == 1
        and not case.get("externals")
        and not case["type_bindings"]
        and case["reason"]
        in ("uninitialized_read", "missing_read_permission", "missing_write_permission")
        and diag["kind"] == "denied_access"
        and prior["diagnostic_sha256"] == diag["program_sha256"]
        and prior["assumptions"] == diag["assumptions"] == []
        and prior["source_sha256"] == diag["source_sha256"] == safety.digest(selected)
        and re.fullmatch(_ID, spec)
        and case["command"] == _expected_command(cfg, case, fn, spec),
        "inconsistent access stop",
    )
    replay = safety._recover(case, fn, report["source"])
    require(_digest(replay) == _digest(prior["replay"]), "changed replay")
    return (selected, spec), _item(case)


def _expected_command(cfg, case, fn, spec):
    path = Path(case["generated_source"])
    args = core._qcp_command(cfg, path, fn, spec, path.parent / "vc")
    args.append(
        "--concrete-entry"
        if cfg.execution_strategy == "modular"
        else "--concrete-instance"
    )
    from .concrete_memory import Memory

    cells = Memory.from_binding(
        32, case["memory_search"]["plan"]["cells"]
    ).entry_cells()
    if cells:
        args.extend(["--entry-cells", cells])
    return args


def _item(case):
    prior = case["safety_realization"]
    return dict(
        id=case["id"],
        arguments=case["arguments"],
        bindings=case["bindings"],
        replay=prior["replay"],
        source_sha256=prior["source_sha256"],
        realization_sha256=_digest(prior),
    )


def _probe(cfg, fn, unit, spec, deadline):
    """One probe per unique C unit, including the driver-specific binding."""
    with TemporaryDirectory(prefix="tespec-checked-access-") as tmp:
        folder = Path(tmp)
        src = folder / "input.c"
        src.write_text(unit)
        command = [
            str(cfg.binary),
            "--arch=32",
            "--endian=big",
            "--input-file=" + str(src),
            "--check-preconditions",
            "--no-strategy-gen",
            "--coq-output-dir",
            tmp,
            "--no-logic-path",
            "--disable-solver-info",
            "--no-exec-info",
            "--function",
            fn,
            "--spec",
            spec,
            *("-I" + str(d) for d in cfg.include_dirs),
        ]
        cap = min(cfg.timeout_seconds, deadline - time.monotonic())
        require(cap > 0, "probe timeout")
        out = subprocess.run(
            command, cwd=tmp, capture_output=True, check=True, timeout=cap
        )
        require(
            out.stderr.decode().strip()
            == f"[precondition] {fn}_precondition_wit_1: SAT (auto)"
            and src.read_text() == unit,
            "unexpected precondition probe",
        )
        return (folder / "input_goal.v").read_text()


def _declaration(fn, raw):
    """Reject extra declarations, tactics, imports and commands during replay."""
    require(re.fullmatch(_ID, fn) and len(raw) <= 65536, "invalid probe")
    root = fn + "_precondition_wit_1"
    head = safety.HEADER + f"\nDefinition {root} :=\n"
    tail = (
        ".\n\nModule Type VC_Correct.\n\n"
        f"Axiom proof_of_{root} : {root}.\n\nEnd VC_Correct.\n"
    )
    require(raw.startswith(head) and raw.endswith(tail), "not a single original entry")
    body = raw[len(head) : -len(tail)]
    require(
        re.fullmatch(r"[a-zA-Z0-9_\s()#:=,~“”&|<>*+\-]+", body)
        and "(*" not in body
        and "*)" not in body,
        "unsupported entry vocabulary",
    )
    names = re.findall(rf"(?m)^exists\s+\(({_ID})\s*:\s*Z\)\s*,", body)
    require(
        0 < len(names) <= 16 and len(names) == len(set(names)),
        "ambiguous entry binders",
    )
    prefix = re.compile(rf"(?m)^exists\s+\(({_ID})\s*:\s*Z\)\s*,")
    # Only binder declarations can contain a colon. In particular a
    # serialized term cannot enter an Ltac quotation during rechecking.
    rest = prefix.sub("", body)
    require(":" not in rest and "ltac" not in names, "unexpected quoted term")
    return root, names


LIFT = r"""
(* This rule is about the callee-owned region and its local stack. F is not available to the callee. *)
Definition local_access load t p (P S : model -> Prop) :=
  ((P ** S) |-- (request load t p ** TT)).
Lemma recovered load t p (P R S F : model -> Prop) :
    (forall h, P h -> R h) ->
    interrupted load t p P S F ->
    interrupted load t p (fun h => P h /\ R h) S F /\
    ~ local_access load t p R S.
Proof.
  intros PR (own & slots & active & caller & whole & HP & LS & HF & J & K & B & D).
  pose proof (PR own HP) as Rown. split.
  - exists own, slots, active, caller, whole.
    exact (conj (conj HP Rown) (conj LS (conj HF (conj J (conj K (conj B D)))))).
  - intro L. apply D, L. exists own, slots. exact (conj J (conj Rown LS)).
Qed.

Lemma lookup_head A (B : model -> Prop) :
    (A ** B) |-- (A ** TT).
Proof. intros h (a & b & J & H & _). exists a,b. exact (conj J (conj H I)). Qed.
Lemma lookup_only (A : model -> Prop) :
    A |-- (A ** TT).
Proof.
  intros h H. destruct (unit_join h) as [e [_ J]].
  exists h,e. exact (conj J (conj H I)).
Qed.

Ltac actual_require P args :=
  lazymatch args with
  | @nil Z =>
    lazymatch P with ~ (?A |-- “ False ”) => exact A end
  | cons ?x ?xs =>
    lazymatch P with @ex Z ?F =>
      let Q := eval cbv beta in (F x) in actual_require Q xs
    end
  end.
"""


def _lemma(index, root, names, item):
    replay, args, logical = item["replay"], item["arguments"], item["bindings"]
    values = args | logical
    require(
        not args.keys() & logical.keys()
        and set(names) == values.keys()
        and all(type(v) is int and v.bit_length() <= 64 for v in values.values())
        and not replay["steps"],
        "open binder or changed prefix",
    )
    nums = [f"({values[n]})" for n in names]
    actuals = "nil"
    for v in reversed(nums):
        actuals = f"(cons {v} {actuals})"
    op = replay["operation"]
    ty, p = access._word(op)
    # The prefix interpreter admits only direct dereferences of pointer
    # variables. The concrete argument and its live slot must agree.
    ((name, cell),) = [
        (n, c)
        for n, c in replay["slots"].items()
        if c["type"] == "ptr" and c["value"] == p
    ]
    require(name in args and args[name] == p, "not an argument pointer")
    other = sorted(
        [s for n, s in replay["slots"].items() if n != name], key=lambda s: s["address"]
    )
    why, _ = access.realization_claim(
        replay["private"], [cell, *other], replay["frame"], op
    )
    occupied = {}
    own = access._footprint(replay["private"], occupied)
    ptr = access._footprint([cell], occupied)
    stack = ptr if not other else f"({ptr} ** {access._footprint(other, occupied)})"
    caller = access._footprint(replay["frame"], occupied)
    sig = f"{str(op['op'] == 'read').lower()} FET_{ty} {p}"
    address = cell["address"]
    return rf"""
Definition observed_{index} : model -> Prop.
Proof.
  let P := eval unfold {root} in {root} in actual_require P {actuals}.
Defined.

Lemma fixed_entry_{index} : forall h, {own} h -> observed_{index} h.
Proof.
  intros h H. unfold observed_{index}.
  cbv beta iota zeta delta [naive_C_Rules.andp naive_C_Rules.coq_prop].
  repeat lazymatch goal with |- _ /\ _ => split end;
    first [exact H | vm_compute; congruence].
Qed.

Lemma checked_{index} :
   {root} /\
   ({stack} |-- ((store_ptr {address} {p}) ** TT)) /\
   interrupted {sig} (fun h => {own} h /\ observed_{index} h) {stack} {caller} /\
   ~ local_access {sig} observed_{index} {stack}.
Proof.
  assert (original : interrupted {sig} {own} {stack} {caller}).
  {{ build_counterexample {why}. Unshelve. all: apart. }}
  pose proof (recovered _ _ _ _ _ _ _ fixed_entry_{index} original) as C.
  split; [|split; [first [apply lookup_head | apply lookup_only]|exact C]].
  destruct C as [(own & slots & active & caller & whole & [_ H] & _) _].
  unfold {root}. exists {", ".join(nums)}. intro D. exact (D own H).
Qed.
"""


def program(fn, raw, items):
    """Reconstruct each statement in order from the bounded proof vocabulary."""
    root, names = _declaration(fn, raw)
    require(
        0 < len(items) <= 16
        and len({x["id"] for x in items}) == len(items)
        and len({x["source_sha256"] for x in items}) == 1,
        "mixed entry batch",
    )
    lemmas = [_lemma(i, root, names, item) for i, item in enumerate(items)]
    theory = access.THEORY.read_text() + "\n" + access._SPLIT.read_text() + "\n"
    tactics = safety.RULES + access.EXTRA + access._TACTICS + LIFT
    return theory + safety._audited_program(tactics, lemmas, len(items))


def _check(runtime, raw, suffix, size, deadline, *, layout=None):
    vc = dict(
        files={"goal": "input_goal.v"},
        qcip_root=str(runtime),
        target_layout=layout,
        coq_dependencies=[],
        generated_coq_dependencies=[],
        runtime_dependencies=[],
    )
    return safety._verify(vc, raw.encode(), suffix, size, [], deadline)


def _receipts(fn, raw, items, binary, result):
    root, _ = _declaration(fn, raw)
    ids = [it["id"] for it in items]
    return [
        dict(
            schema=SCHEMA,
            claim="denied_local_access",
            root=root,
            goal=raw,
            binary_sha256=binary,
            source_sha256=it["source_sha256"],
            batch=ids,
            position=i,
            input_sha256=_digest(it),
            **result,
        )
        for i, it in enumerate(items)
    ]


def _batch(group, raw, cfg, fn, binary, deadline):
    if not group or time.monotonic() >= deadline:
        return
    try:
        items = [item for _, item in group]
        suffix = program(fn, raw, items)
        layout = group[0][0]["target_layout"]
        require(all(c["target_layout"] == layout for c, _ in group), "mixed access layouts")
        result = _check(cfg.qcip_root, raw, suffix, len(items), deadline, layout=layout)
        receipts = _receipts(fn, raw, items, binary, result)
        require(
            time.monotonic() <= deadline
            and all(
                all(
                    result[k] == c["safety_realization"][k]
                    for k in ("compiler_sha256", "prelude_sha256", "assumptions")
                )
                for c, _ in group
            ),
            "changed access proof environment",
        )
        for (case, _), receipt in zip(group, receipts, strict=True):
            case["safety_refutation"] = receipt
    except _REJECT:
        if len(group) > 1:
            mid = len(group) // 2
            _batch(group[:mid], raw, cfg, fn, binary, deadline)
            _batch(group[mid:], raw, cfg, fn, binary, deadline)


def audit_access(report, deadline):
    """Called only for the live Auto job. Refusal leaves CRASH untouched."""
    groups = defaultdict(list)
    for c in report["results"]:
        if (
            isinstance(c.get("safety_refutation"), dict)
            and c["safety_refutation"].get("schema") == SCHEMA
        ):
            c.pop("safety_refutation")
    candidates = [
        c
        for c in report["results"]
        if c.get("status") == "CRASH"
        and "safety_realization" in c
        and isinstance(c.get("safety_evidence"), dict)
        and c["safety_evidence"].get("kind") == "denied_access"
    ]
    if not candidates or time.monotonic() >= deadline:
        return
    try:
        cfg, unit = _context(report)
        fn, binary = report["function"], report["provenance"]["binary_sha256"]
    except _REJECT:
        return
    for case in candidates:
        if time.monotonic() >= deadline:
            return
        try:
            key, item = _candidate(report, cfg, unit, case)
            groups[key].append((case, item))
        except _REJECT:
            continue
    for (src, spec), group in groups.items():
        try:
            raw = _probe(cfg, fn, src, spec, deadline)
            _declaration(fn, raw)
            require(_context(report) == (cfg, unit), "changed probe environment")
        except _REJECT:
            continue
        for i in range(0, len(group), 16):
            _batch(group[i : i + 16], raw, cfg, fn, binary, deadline)


def verify_batch(
    fn, items, receipts, binary, compiler, prelude, *, runtime=None, deadline=None
):
    """Verify linked receipts. Pass independent, rechecked inputs in batch order.

    No native command, compiler option or proof script is read from the receipts.
    With runtime=None, verify portable integrity only. To recheck the proofs,
    supply the caller's trusted runtime and monotonic deadline.
    """
    require(receipts and len(receipts) == len(items), "incomplete access batch")
    raw = receipts[0]["goal"]
    suffix = program(fn, raw, items)
    result = dict(
        compiler_sha256=compiler,
        prelude_sha256=prelude,
        assumptions=[],
        goal_sha256=safety.digest(raw),
        program_sha256=safety.digest(suffix),
    )
    require(
        _digest(receipts) == _digest(_receipts(fn, raw, items, binary, result)),
        "invalid access refutation",
    )
    if runtime is not None:
        require(
            deadline is not None
            and _check(runtime, raw, suffix, len(items), deadline) == result,
            "different access proof result",
        )
