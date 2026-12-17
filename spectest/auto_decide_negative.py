"""Refute a pure return VC at its concrete bindings and the QCP empty state."""

import re
import subprocess
import time

from .heap_encoding import Unsupported
from .qcp_import import assertion_parts

from .auto_decide import (
    _TACTICS,
    _audited_program,
    check_original_decision,
    record_inconclusive,
)
from .auto_definitions import (
    ID,
    frozen_bytes,
    list_application_parts,
    require,
    split_operator,
    unparen,
)
from .certificates import strip_comments
from .core import JobError, _consume_balanced


_DISPROVE = r"""
Ltac refute_fact H :=
  first [ exact H | discriminate H
        | let P := type of H in
          let N := fresh in assert (N : ~P) by reflected; exact (N H)
        | lazymatch type of H with
          | ex _ => solve [refute_list_cut H ltac:(fun part => refute_fact part)]
          | _ /\ _ => let L := fresh in let R := fresh in
              destruct H as [L R]; first [refute_fact L | refute_fact R]
          | _ \/ _ => let L := fresh in let R := fresh in
              destruct H as [L|R]; [refute_fact L | refute_fact R]
          | _ => progress hnf in H; refute_fact H
          end ].
"""


def _closed_value(typ, text):
    """Read only literal constructors emitted by the QCP printer."""
    text = unparen(text)
    if typ == "bool":
        return {"true": True, "false": False}.get(text)
    if typ == "Z":
        if re.fullmatch(r"-?\s*[0-9]{1,80}", text):
            return int("".join(text.split()))
        return None
    values = []
    while True:
        parts = list_application_parts(unparen(text))
        if parts == ["@nil", "Z"]:
            return values
        if len(parts) != 3 or parts[0] != "cons" or len(values) >= 128:
            return None
        value = _closed_value("Z", parts[1])
        if value is None:
            return None
        values.append(value)
        text = parts[2]


def _witness_term(typ, value):
    if typ == "Z":
        return f"({value})%Z"
    if typ == "bool":
        return "Coq.Init.Datatypes." + ("true" if value else "false")
    term = "(@Coq.Init.Datatypes.nil Z)"
    for n in reversed(value):
        term = f"(@Coq.Init.Datatypes.cons Z ({n})%Z {term})"
    return term


def _refutation(body, bindings, depth=0, *, spatial=False):
    """Generate a proof eliminator for every alternative of this original root."""
    require(depth <= 6, "too_many_counterexample_arms")
    body = unparen(body)
    disjunction = split_operator(body, r"\/")
    if disjunction:
        left, right = (
            _refutation(arm, bindings, depth + 1, spatial=spatial)
            for arm in disjunction
        )
        return f"destruct claim as [claim|claim]; [{left} | {right}]"

    header = ""
    if body.startswith("forall "):
        header, body = split_operator(body[7:], ",")
    sides = split_operator(body, "|--")
    require(sides, "counterexample_requires_entailment")
    if not spatial:
        require(
            sides and unparen(sides[0]).split() == ["TT", "&&", "emp"],
            "counterexample_requires_empty_heap",
        )
        post = unparen(sides[1])
        facts = 0
        while pair := split_operator(post, "&&"):
            fact, post = pair
            facts += 1
            require(
                facts <= 64 and re.fullmatch("“[^“”]*”", fact),
                "nonpure_counterexample_post",
            )
        require(facts and post == "emp", "counterexample_requires_empty_heap")

    binders, types, witnesses = [], {}, {}
    while header:
        require(len(binders) < 64, "counterexample_binder_budget")
        binder, end = _consume_balanced(header, 0, "(", ")")
        header = header[end:].strip()
        name, annotation = (s.strip() for s in binder.split(":", 1))
        require(
            re.fullmatch(ID, name) and all(n != name for n, _ in binders),
            "ambiguous_counterexample_binder",
        )
        annotation = " ".join(unparen(annotation).split())
        if annotation == "@list Z":
            annotation = "list Z"
        binders.append((name, annotation))
        if annotation in {"Z", "bool", "list Z"}:
            types[name] = annotation
        else:
            require(
                re.fullmatch(r"PreH[0-9]+", name), "unsupported_counterexample_binder"
            )
            equality = split_operator(annotation, " = ")
            if equality:
                for variable, literal in (equality, equality[::-1]):
                    if variable not in types:
                        continue
                    typ = types[variable]
                    value = _closed_value(typ, literal)
                    if value is not None:
                        witness = {"type": typ, "value": value}
                        require(
                            witnesses.get(variable, witness) == witness,
                            "conflicting_witness",
                        )
                        witnesses[variable] = witness
    require(
        witnesses.keys() == types.keys() and (not bindings or bindings[0] == witnesses),
        "unbound_or_different_counterexample_inputs",
    )
    if not bindings:
        bindings.append(witnesses)

    args = [
        _witness_term(typ, witnesses[name]["value"])
        if name in witnesses
        else "ltac:(certify)"
        for name, typ in binders
    ]
    if spatial:
        return (
            "let H := fresh in pose proof (claim "
            + " ".join(args)
            + ") as H; apr_refute H"
        )
    args += [
        "(@SimpleC.SL.ConAssertion.empty_state naive_C_Rules.sts)",
        "(Coq.Init.Logic.conj Coq.Init.Logic.I "
        "(@SimpleC.SL.ConAssertion.empty_state_is_empty naive_C_Rules.sts))",
    ]
    return (
        "let H := fresh in pose proof (claim " + " ".join(args) + ") as H; "
        "cbv beta iota zeta delta [naive_C_Rules.andp naive_C_Rules.coq_prop] in H; "
        "refute_fact H"
    )


def refute_original_decide(case, record, timeout_ms, *, diagnostics=None):
    """A negative result requires a kernel proof of the negation of every root."""
    try:
        deadline = time.monotonic() + timeout_ms / 1000
        vc = record["vc"]
        require(
            vc["kind"] == "return"
            and record["check_mode"] == "exact"
            and case["scope"] == "execution"
            and case["execution_strategy"] == "inline"
            and case["execution_semantics"] == "inline-preserve/v1"
            and case["result_scope"] == "concrete-execution"
            and case["sampling_events"] == []
            and case["execution_completed"] is True
            and case["phases"]["execution"] == "PASS"
            and case["precondition_result"] == "SAT",
            "not_a_completed_concrete_return",
        )
        for text in (vc["path"], vc["goal"]):
            require(
                all(
                    not part["local"].strip() and not part["spatial"].strip()
                    for part in assertion_parts(text)
                ),
                "nonpure_counterexample_query",
            )
        manifest = case["vc"]
        raw = frozen_bytes(
            manifest["files"]["goal"], manifest["immutable_sha256"]["goal"]
        )
        source = strip_comments(raw.decode())
        bindings = []

        def program(roots):
            lemmas = []
            for index, root in enumerate(roots):
                hit = re.search(
                    r"(?ms)^Definition\s+"
                    + re.escape(root)
                    + r"\s*:=\s*(.*?)\.(?=\s|$)",
                    source,
                )
                require(
                    hit and len(hit[1]) <= 65536, "unsupported_original_counterexample"
                )
                steps = _refutation(hit[1], bindings)
                lemmas.append(
                    f"Lemma checked_{index} : Coq.Init.Logic.not {root}.\n"
                    f"Proof. unfold {root}. intro claim. {steps}. Qed.\n"
                )
            return _audited_program(_TACTICS + _DISPROVE, lemmas, len(roots))

        evidence = check_original_decision(case, record, deadline, program)
        return {
            **evidence,
            "status": "INVALID",
            "reason": "original_refutation_kernel_checked",
            "counterexample": {
                "state": "SimpleC.SL.ConAssertion.empty_state",
                "bindings": bindings[0],
            },
        }
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RecursionError,
        Unsupported,
        JobError,
        subprocess.SubprocessError,
    ) as error:
        record_inconclusive(diagnostics, error)
        return None
