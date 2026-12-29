"""Prove a necessary return image, then replay any second value on the whole contract."""

import re
import subprocess
import time

from . import core
from .errors import JobError
from .contract_branch import checked_branch
from .contract_ground_facts import literal
from .contract_ground_terms import expression
from .contract_values import environment
from .heap_encoding import Unsupported


def projection(contract, bind, definitions):
    """Weaken each arm separately. Losing an arm would invalidate exclusion."""
    result = contract["result"]
    values = environment(contract, {"bind": bind})
    if len(values) != len(contract["args"]) + len(contract["with"]):
        raise ValueError("incomplete binding")
    if result in values or result in definitions:
        raise ValueError("ambiguous result")
    env = {k: v.rocq() for k, v in values.items()}
    return return_predicate(contract, env, definitions)


def return_predicate(contract, env, definitions):
    """Lift either closed values or fresh parameters through all arms."""
    result = contract["result"]
    env = dict(env)
    var = "tespec_observed_result"
    while var in definitions or var in env or var in env.values():
        var += "_"
    env[result] = var
    clauses = []
    for arm in contract["ensure"]:
        b = checked_branch(arm)
        if set(b.names) & env.keys():
            raise ValueError("shadowed binding")
        part = set()
        for f in b.facts:
            names = set(re.findall(r"\b\w+\b", f))
            if result not in names or names.intersection(b.names) or "forall" in names:
                continue
            try:
                term = expression(f, env, definitions)
            except (ValueError, SyntaxError, Unsupported):
                continue
            part.add(term)
        clauses.append(part)
    if not clauses or not all(clauses):
        raise ValueError("unconstrained projected arm")
    common = set.intersection(*clauses)
    rest = [arm - common for arm in clauses]

    def conj(a):
        return " /\\ ".join(sorted(a))

    pieces = []
    if all(rest):
        pieces.append("(" + " \\/ ".join("(" + conj(a) + ")" for a in rest) + ")")
    if common:
        pieces.append(conj(common))
    return "(fun " + var + " : Z => " + " /\\ ".join(pieces) + ")"


def statement(relation, answer, kind):
    name = "identity_at" if kind == "integer" else "truth_at"
    return f"ReturnImage.{name} {relation} {literal(answer)}"


def anchor_request(raw):
    if raw.get("check") != "unique_return" or "outcome" not in raw:
        return raw
    answer = raw.get("outcome")
    if (
        not isinstance(answer, dict)
        or answer.keys() != {"return"}
        or type(answer["return"]) is not int
        or raw.get("observe", "integer") not in ("integer", "truth")
        or raw.keys() & {"law", "vary", "expect"}
    ):
        raise JobError(
            "unique_return needs an integer outcome.return and integer or truth observation"
        )
    return {k: v for k, v in raw.items() if k not in ("observe", "check")}


def same_entry(left, right):
    """Branch indices and post-state witnesses are local to each derivation."""
    return all(
        left.get(k) == right.get(k) for k in ("args", "values", "globals")
    ) and sorted(left["initial_bytes"]) == sorted(right["initial_bytes"])


def _images(group, contract, source, text, config, imports, output, limit):
    if not imports or not limit:
        return
    from .contract_ground_replay import _check, context, _context

    try:
        visible, sources, defs, _ = context(
            source, text, config, imports, contract, group[0]["spec"]
        )
        items = []
        targets = []
        for r in group:
            w = r["witness"]
            try:
                rel = projection(contract, w, defs)
            except (Unsupported, ValueError, RecursionError) as exc:
                r["image_attempt"] = str(exc)
                continue
            for kind in r["image"]:
                items.append(
                    dict(prop=statement(rel, w["return_value"], kind), image=True)
                )
                targets.append((r, kind))
        if not items or len(items) > 256:
            return
        folder = output / "contracts" / group[0]["id"] / "image"
        found, receipt = _check(
            sources, visible, items, config, folder, time.monotonic() + limit / 1000
        )
        if not found:
            return
        receipt["proof"] = str((folder / "Observe_Ground.v").relative_to(output))
        if sources != _context(
            source, config, visible
        ) or text != core.read_source_text(source):
            raise JobError("definition changed during image check")
        for i in found:
            r, kind = targets[i]
            r["image"][kind] = "UNIQUE"
            evidence = r.setdefault("image_evidence", receipt | {"claims": []})
            evidence["claims"].append(
                dict(observe=kind, theorem=f"observed_{i}", claim=items[i]["prop"])
            )
    except (OSError, ValueError, Unsupported, subprocess.SubprocessError) as exc:
        for r in group:
            r["image_attempt"] = type(exc).__name__
            if isinstance(exc, subprocess.CalledProcessError):
                r["image_detail"] = exc.stderr[-420:]


def _search(group, rerun):
    """Check universal laws on the whole exit relation, including the heap.

    A solver model is only a proposal. Replay also covers candidates from
    incomplete projections, which may not extend to a complete exit.
    """

    def fixed(r):
        return {k: v for k, v in anchor_request(r["bind"]).items() if k != "outcome"}

    probes = []
    queries = []
    for r in group:
        a = r["witness"]["return_value"]
        if r["image"].get("truth") == "UNIQUE" and not a:
            r["image"]["integer"] = "UNIQUE"
        if r["image"]["integer"] == "UNIQUE":
            continue
        for kind, status in r["image"].items():
            if status == "UNIQUE":
                continue
            law = (
                f"result == {a}"
                if kind == "integer"
                else ("result != 0" if a else "result == 0")
            )
            probes.append(
                fixed(r) | {"id": f"bound_{len(probes)}", "law": {"all": law}}
            )
            queries.append((r, kind))
    if not probes:
        return
    models = {}
    for (r, kind), p in zip(queries, rerun(probes, "bounds"), strict=True):
        if p["status"] == "PASS" and p["reason"] == "all_observations_allowed":
            r["image"][kind] = "UNIQUE"
            r.setdefault("exclusions", {})[kind] = p["id"]
        elif p["status"] == "FAIL" and p["reason"] == "forbidden_observation":
            models.setdefault(r["id"], []).append(p["witness"]["return_value"])

    choices = []
    owners = []
    for r in group:
        if r["image"]["integer"] == "UNIQUE":
            continue
        a = r["witness"]["return_value"]
        seeds = models.get(r["id"], [])
        # Search both across and inside the zero/nonzero equivalence classes.
        if r["image"].get("truth") == "UNIQUE" and not a:
            r["image"]["integer"] = "UNIQUE"
            continue
        seeds.extend((a + 1, a - 1, 0, 1, -1))
        for b in dict.fromkeys(seeds):
            if type(b) is not int or b == a or not -(2**63) <= b < 2**63:
                continue
            if r["image"].get("truth") == "UNIQUE" and bool(b) != bool(a):
                continue
            choices.append(
                fixed(r)
                | {"id": "alternative_" + str(len(choices)), "outcome": {"return": b}}
            )
            owners.append(r)
    if not choices:
        return
    for r, p in zip(owners, rerun(choices, "alternatives"), strict=True):
        if p["status"] != "PASS" or p["relation"] != "ADMITTED":
            continue
        w = r["witness"]
        other = p["witness"]
        if not same_entry(w, other) or w["return_value"] == other["return_value"]:
            continue
        diff = bool(w["return_value"]) != bool(other["return_value"])
        if r["image"]["integer"] == "MULTIPLE" and (
            not diff or r["image"].get("truth") != "UNKNOWN"
        ):
            continue
        r["image"]["integer"] = "MULTIPLE"
        if diff and "truth" in r["image"]:
            r["image"]["truth"] = "MULTIPLE"
        r["alternative"] = other
        r["alternative_id"] = p["id"]
        if "ground_evidence" in p:
            evidence = p["ground_evidence"]
            r["alternative_evidence"] = evidence | {
                "proof": "alternatives/" + evidence["proof"]
            }


def decide_images(
    job, base, output, source, text, config, imports, cache, results, budget, limit
):
    from .contract_query import _snapshot, run
    from .contract_footprint import UNINITIALIZED

    groups = {}
    for raw, r in zip(job["binds"], results, strict=True):
        if raw.get("check") != "unique_return" or "outcome" not in raw:
            continue
        kind = raw.get("observe", "integer")
        anchor = r["status"]
        r.update(
            bind=raw,
            check="unique_return",
            observe=kind,
            anchor_status=anchor,
            anchor_reason=r["reason"],
            status="UNKNOWN",
            reason="anchor_not_established",
            image={"integer": "UNKNOWN", kind: "UNKNOWN"},
        )
        if anchor != "PASS":
            if anchor in ("INVALID_INPUT", "FAIL"):
                r["status"] = "INVALID_INPUT"
            continue
        w = r["witness"]
        contract = cache[r["spec"]]["contract"]
        if (
            not re.fullmatch(r"int(?:8|16|32|64)", contract["return_type"])
            or type(w.get("return_value")) is not int
        ):
            r["reason"] = "unsupported_return_observation"
            continue
        if (
            w["return_value"] != raw["outcome"]["return"]
            or w["args"] != raw.get("args", {})
            or w["values"] != raw.get("values", {})
            or raw.get("memory") is None
            or contract.get("globals")
        ):
            r["reason"] = "unique_return_requires_fixed_entry"
            continue

        try:
            cells = _snapshot(raw["memory"], cache[r["spec"]]["target_layout"])
        except (JobError, Unsupported):
            r["reason"] = "unsupported_entry_snapshot"
            continue
        if len(w["initial_bytes"]) != len(cells) or dict(w["initial_bytes"]) != {
            k: None if v == UNINITIALIZED else v for k, v in cells.items()
        }:
            r["reason"] = "entry_snapshot_mismatch"
            continue
        groups.setdefault(r["spec"], []).append(r)
    for spec, group in groups.items():
        contract = cache[spec]["contract"]
        _images(group, contract, source, text, config, imports, output, limit)

    def rerun(binds, label):
        return run(job | {"binds": binds}, base, output / label, budget, limit)[
            "results"
        ]

    pending = [r for group in groups.values() for r in group]
    _search(pending, rerun)
    for r in pending:
        if r["image"]["integer"] == "UNIQUE" and "truth" in r["image"]:
            r["image"]["truth"] = "UNIQUE"
        r["status"], r["reason"] = {
            "UNIQUE": ("PASS", "unique_return"),
            "MULTIPLE": ("FAIL", "alternative_return"),
            "UNKNOWN": ("UNKNOWN", "return_image_unresolved"),
        }[r["image"][r["observe"]]]
        evidence = [
            r[k]["modules"]
            for k in ("ground_evidence", "image_evidence", "alternative_evidence")
            if k in r
        ]
        if evidence and any(modules != evidence[0] for modules in evidence):
            raise JobError("different import closures in return proofs")
