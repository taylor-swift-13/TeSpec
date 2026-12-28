"""Infer necessary functional dependencies from a transparent predicate.

A dependency K -> i means *any* two tuples in the relation agreeing on
positions K agree at i. No rule here implies that a tuple exists. A
congruence key made from the determinant therefore belongs in the upper
bound only. An unrecognised conjunct contributes no dependencies.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256

from . import auto_definitions as defs
from . import core, qcp_import
from .contract_library import check_prelude_scope
from .heap_encoding import Unsupported
from .predicate_imports import _commands, _provider
from .rocq_predicates import _application_parts

_ID = defs.ID + "'*"
_ORDER = {"<=": ">=", "<": ">", ">=": "<=", ">": "<"}
_STANDARD = defs.PRELUDE | {
    "Coq.Init.Datatypes",
    "Coq.micromega.Lia",
    "Coq.Wellfounded.Wellfounded",
    "compcert.lib.Integers",
    "Permutation",
    "String",
    "AUXLib.MonotonicList",
    "ListLib.Base.Positional",
    "MaxMinLib.MaxMin",
    "MaxMinLib.Interface",
}
# Source identities of the semantic primitives used here. Other names in
# a definition are rigid but otherwise uninterpreted.
_PRIMITIVES = {
    "MaxMinLib.MaxMin": "507677454232f9d9762c8c439d2b3543b1646405a62353b3eab41c63d4909d3e",
    "ListLib.Base.Positional": "e684cde823bad5406627506b51e441345ca5c296e89f5362406c9962cef80bf2",
    "AUXLib.ListLib": "964f34652a167d1a39665fc52b0c9501949b0daab8ca2c916e835b670e4b872f",
}
_EXTREMA = {"max_value_of_subset", "min_value_of_subset"}
_RESERVED = {
    "Permutation",
    "Z",
    "Znth",
    "replace_Znth",
    "Forall",
    "sublist",
    "Zlength",
    "nil",
    "list",
    "True",
    "False",
} | _EXTREMA


@dataclass(frozen=True)
class Relation:
    name: str
    args: tuple
    types: tuple
    body: str
    recursive: bool

    def output(self, i):
        return tuple(j for j in range(len(self.args)) if i != j), i


def _relation(command):
    """Accept only a first-order telescope and a proposition-valued body."""
    m = re.fullmatch(
        rf"(Fixpoint|Definition) ({defs.ID})((?:\s*\([^()]*\))+)\s*:\s*Prop\s*:=\s*(.+)",
        command,
    )
    if not m:
        return
    # A notation that introduces a hidden scope or occurrence could invalidate
    # the syntactic support calculation. Keep a closed lexical fragment.
    if not re.fullmatch(r"[a-zA-Z_0-9.,*+:=<>/\\()| \[\]'\-]+", m[4]) or re.search(
        r"\b_\b", m[4]
    ):
        return
    args, types = [], []
    for group in re.findall(r"\(([^()]*)\)", m[3]):
        names, _, typ = group.partition(":")
        if typ.strip() not in ("list Z", "Z") or not names.strip():
            return
        for name in names.split():
            if (
                not re.fullmatch(defs.ID, name)
                or name in args
                or name in _RESERVED
                or name == "_"
            ):
                return
            args.append(name)
            types.append(typ.strip())
    return Relation(m[2], tuple(args), tuple(types), m[4], m[1] == "Fixpoint")


@lru_cache(maxsize=32)
def _declarations(raw):
    """Read a closed declaration stream, retaining names of opaque theorems.

    Proof tactics have no role in an inference. Numeric goal selectors are
    accepted inside Qed blocks; changes to notation, definitions, imports
    or scopes are rejected throughout a proof.
    """
    units = []
    proof = False
    opening = False
    for text in _commands(raw):
        command = " ".join(text.split())
        if opening:
            defs.require(command == "Proof", "unsupported_inline_proof")
            opening = False
            continue
        if proof:
            step = re.sub(r"^(?:[{}+*-]|\d+:|\s)+", "", command)
            if step == "Qed":
                proof = False
                continue
            defs.require(
                re.match(
                    r"^(?:[a-z]|(?:Intros|Intros_p|Exists|Left|Right|Split)\b)", step
                )
                and not re.search(
                    r"\b(?:Admit|Admitted|Abort|Defined|Require|Import|Export|Notation|Module|Scope|Set|Unset|Definition|Axiom|Parameter|Section|Instance|Ltac|Hint|Arguments|Fixpoint|Theorem|Lemma)\b",
                    step,
                ),
                "unsafe_dependency_proof",
            )
            continue
        if re.fullmatch(r"(?:From [\w.]+ )?Require Import [\w. ]+", command):
            units.append(("imports", tuple(core._coq_required_modules(command + "."))))
        elif re.fullmatch(
            r"Import (?:ListNotations|SetsNotation|naive_C_Rules)", command
        ) or re.fullmatch(
            r"Local Open Scope (?:Z_scope|string_scope|list_scope|list|sets|string|sac)",
            command,
        ):
            continue
        else:
            m = re.match(
                rf"(Definition|Fixpoint|Lemma|Theorem|Corollary|Fact|Inductive) ({_ID})(?![\w'])",
                command,
            )
            defs.require(
                m
                and not re.search(
                    r"\b(?:where|Notation|ltac|with_definition)\b", command
                ),
                "unsupported_dependency_declaration",
            )
            proof = m[1] in {"Lemma", "Theorem", "Corollary", "Fact"}
            # A theorem statement itself may contain local let bindings.
            # Admit them only with a separate, opaque Proof ... Qed block.
            opening = proof
            if m[1] == "Inductive":
                defs.require(
                    re.fullmatch(r"[^|]+:=\s*\|[^;]+", command), "unsupported_inductive"
                )
                defs.require(
                    not re.search(r"\bwith\b", command), "unsupported_mutual_inductive"
                )
                for constructor in command.split("|")[1:]:
                    head = re.match(rf"\s*({_ID})(?![\w'])", constructor)
                    defs.require(head, "unsupported_constructor")
                    units.append(("name", head[1]))
            units.append(("name", m[2]))
            if not proof and m[1] != "Inductive":
                defs.require(
                    not re.search(r"\bwith\s+" + _ID + r"\s*(?:\(|:)", command),
                    "unsupported_mutual_dependency",
                )
                units.append(("declaration", command))
    defs.require(not proof, "unclosed_dependency_proof")
    return tuple(units)


def _prelude(module, source, config, receipts):
    defs.require(module in _STANDARD, "unsupported_dependency_import:" + module)
    if module in receipts:
        return
    path = core._runtime_coq_module(module, config.qcip_root)
    nearby = core._resolve_source_coq_module(module, source, config.qcip_root)
    defs.require(not nearby or path == nearby, "shadowed_dependency_prelude")
    for directory in config.include_dirs:
        candidate = directory.joinpath(*module.split(".")).with_suffix(".v")
        defs.require(
            not candidate.is_file() or candidate.resolve() == path,
            "ambiguous_dependency_prelude",
        )
    if module.startswith("Coq.") or module in {"Permutation", "String"}:
        defs.require(not path, "shadowed_standard_dependency")
        return
    reference = core._runtime_coq_module(module, core.bundled_qcip_root())
    defs.require(path and reference, "missing_dependency_prelude")
    expected = _PRIMITIVES.get(module) or core._sha256(reference)
    defs.frozen_bytes(path, expected)
    receipts[module] = expected
    if module == "AUXLib.ListLib":
        _prelude("ListLib.Base.Positional", source, config, receipts)


def _conjuncts(text):
    """Only project unconditional facts. A binder scopes over its tail."""
    text = defs.unparen(text)
    parts = []
    stack = []
    start = 0
    for token in re.finditer(r"[()\[\]]|/\\|\\/|<->|->|[\w']+", text):
        op = token[0]
        if op in ("(", "["):
            stack.append({"(": ")", "[": "]"}[op])
        elif op in (")", "]"):
            if not stack or stack.pop() != op:
                return []
        elif not stack:
            if op in {"forall", "exists", "fun", "let", "match", "if"}:
                if token.start() == start or not text[start : token.start()].strip():
                    break
                return []
            if op in {"->", "<->", "\\/"}:
                return []
            if op == "/\\":
                parts.append(text[start : token.start()])
                start = token.end()
    if stack:
        return []
    if not parts:
        return [text]
    return [term for part in [*parts, text[start:]] for term in _conjuncts(part)]


def _free_of(var, terms):
    return all(var not in re.findall(r"[\w']+", t) for t in terms)


def _determines(atom, output, var, known, extrema):
    """Test an equation or a call with an already determined position."""
    if "[" in atom or "]" in atom:
        return
    eq = defs.split_operator(atom, "=")
    if eq and not re.search(
        r"[<>|]|::|:=|\b(?:exists|forall|if|let|fun|match)\b", atom
    ):
        for lhs, rhs in (eq, eq[::-1]):
            if defs.unparen(lhs) == output and _free_of(var, [rhs]) and "=" not in rhs:
                return "equality"
    parts = _application_parts(atom)
    if not parts:
        return
    head, *args = parts
    if not all(re.fullmatch(r"[\w.']+|\(.*\)", arg) for arg in args):
        return
    if (
        extrema
        and head in _EXTREMA
        and len(args) == 4
        and args[0] == "Z.le"
        and defs.unparen(args[-1]) == output
        and _free_of(var, args[:-1])
    ):
        return "extremal_value"
    for inputs, j in known.get(head, []):
        if (
            len(args) == len(inputs) + 1
            and defs.unparen(args[j]) == output
            and _free_of(var, [args[k] for k in inputs])
        ):
            return "composition:" + head


def _pointwise(rel, output, atoms, known, extrema):
    """Lift a coordinate dependency over an exactly determined domain."""
    lengths = set()
    for eq in atoms:
        m = re.fullmatch(rf"Zlength {output} = ({defs.ID})", eq)
        if m and m[1] != output and m[1] in rel.args:
            lengths.add(m[1])
    for fact in atoms:
        q = re.fullmatch(
            rf"forall ({defs.ID})(?: : Z)?, 0 <= \1 < ({defs.ID}) -> (.+)", fact
        )
        if not q or q[2] not in lengths:
            continue
        index, _, body = q.groups()
        if index in rel.args or index in _RESERVED or index in known:
            continue
        value = f"Znth {index} {output} 0"
        if any(_determines(g, value, output, known, extrema) for g in _conjuncts(body)):
            return "pointwise"


def _infer(rel, known, prelude):
    atoms = _conjuncts(rel.body)
    extrema = "MaxMinLib.MaxMin" in prelude
    for i, y in enumerate(rel.args):
        rules = (_determines(fact, y, y, known, extrema) for fact in atoms)
        rule = next(filter(None, rules), None)
        if not rule and rel.types[i] == "list Z" and "AUXLib.ListLib" in prelude:
            rule = _pointwise(rel, y, atoms, known, extrema)
        if rule:
            yield rel.output(i), rule


def _step(rel, helpers):
    """Abstract a structural fold as a comparison between adjacent elements.

    The recursive state must receive the head as its next accumulator,
    and all remaining elements as its next argument. Exact equivalence is
    required for lower-bound reuse, so no further guard may be dropped.
    """
    m = re.fullmatch(
        rf"match ({_ID}) with \| (?:nil|\[\]) => True \| ({_ID}) :: ({_ID}) => (.+) end",
        rel.body,
    )
    if not m or m[1] not in rel.args:
        return
    xs, h, t, step = m.groups()
    if h == t or {h, t} & (
        set(rel.args) | _RESERVED | {f for f, _ in helpers} | {rel.name, "_"}
    ):
        return
    if not rel.recursive and rel.types == ("list Z",):
        for (fn, j), direction in helpers.items():
            if fn not in rel.args and step == fn + " " + " ".join(
                (t, h) if j == 0 else (h, t)
            ):
                return direction
    if rel.recursive and sorted(rel.types) == ["Z", "list Z"]:
        j = rel.types.index("list Z")
        if rel.args[j] != xs:
            return
        acc = rel.args[1 - j]
        call = rel.name + " " + " ".join((t, h) if j == 0 else (h, t))
        pair = _conjuncts(step)
        if len(pair) != 2 or call not in pair:
            return
        test = pair[1 - pair.index(call)]
        for op, reverse in _ORDER.items():
            if test == f"{acc} {op} {h}":
                helpers[rel.name, j] = op
            if test == f"{h} {op} {acc}":
                helpers[rel.name, j] = reverse


def _dual(rel):
    """A witness with a comparison contradicts its universal strict dual."""
    head = re.fullmatch(r"(exists|forall) ([\w ]+), (.+)", rel.body)
    if not head:
        return
    existential = head[1] == "exists"
    fields = head[2].split()
    if not fields or set(fields) & set(rel.args) or len(set(fields)) != len(fields):
        return
    parts = defs.split_operator(head[3], " /\\ " if existential else " -> ")
    if not parts:
        return
    guard, comparison = parts
    args = _application_parts(guard)
    if (
        not args
        or not re.fullmatch(_ID, args[0])
        or any(not re.fullmatch(r"\w+|\([\w ]+\)", a) for a in args[1:])
    ):
        return
    cmp = re.fullmatch(r"(\w+) (<=|<|>|>=) (\w+)", comparison)
    if not cmp:
        return
    a, op, b = cmp.groups()
    if op in {">", ">="}:
        a, b, op = b, a, _ORDER[op]
    if not existential:
        a, b, op = b, a, ("<" if op == "<=" else "<=")
    return (
        tuple(rel.args),
        tuple(rel.types),
        tuple(fields),
        guard,
        a,
        op,
        b,
    ), existential


def _interpret(commands, info, known):
    helpers = {}
    local = {}
    scope = None
    duals = {}
    for command, prelude in commands:
        # A new import can change the resolution of an unqualified helper.
        # Keep facts about its declaration but stop composing through it.
        if prelude != scope:
            duals.clear()
            helpers.clear()
            local.clear()
            scope = prelude
        if prelude & {"Permutation", "Coq.Sorting.Permutation"} and (
            m := re.fullmatch(
                rf"Definition ({defs.ID})\s*:\s*list Z -> list Z -> Prop := @Permutation Z",
                command,
            )
        ):
            info["multiset"].append(m[1])
            continue
        rel = _relation(command)
        if not rel:
            continue
        order = _step(rel, helpers)
        if order:
            info["order"][rel.name] = order
        if rel.recursive:
            continue
        if set(rel.args) & known.keys() or rel.name in rel.args:
            continue
        if dual := _dual(rel):
            key, polarity = dual
            if (key, not polarity) in duals:
                info.setdefault("disjoint", []).append(
                    [duals[key, not polarity], rel.name]
                )
            duals[key, polarity] = rel.name
        for (inputs, i), rule in _infer(rel, local, prelude):
            local.setdefault(rel.name, []).append((inputs, i))
            known[rel.name] = local[rel.name]
            info["rules"].append(
                {"name": rel.name, "inputs": list(inputs), "position": i, "rule": rule}
            )


def infer_dependencies(modules, source, config, record):
    """Summarize only root-visible names with one unambiguous interpretation."""
    info = {"definitions": {}, "rules": [], "multiset": [], "order": {}}
    record.pop("functional_dependencies", None)
    record.pop("dependency_error", None)
    if not modules:
        return {}
    known = {}
    seen = set()
    roots = {}
    try:
        receipts = info["definitions"]
        for module in dict.fromkeys(modules):
            if module in _STANDARD:
                units = [("imports", (module,))]
            else:
                provider = _provider(module, source, config)
                defs.require(provider and provider[1], "missing_dependency_module")
                logical, path, _ = provider
                raw = path.read_bytes()
                digest = sha256(raw).hexdigest()
                existing = record.get("definitions", {}).get(logical, digest)
                defs.require(existing == digest, "definition_dependency_hash_mismatch")
                if logical in roots:
                    defs.require(
                        roots[logical] == (path, digest), "ambiguous_dependency_alias"
                    )
                    continue
                receipts[logical] = digest
                units = _declarations(raw)
            prelude = set()
            declared = set()
            commands = []
            for tag, unit in units:
                if tag == "imports":
                    for name in unit:
                        if name in roots:
                            # Transitive imports must resolve to the very
                            # same checked unit. No short-name guessing.
                            provider = _provider(name, source, config)
                            defs.require(
                                provider and provider[1] == roots[name][0],
                                "ambiguous_dependency_alias",
                            )
                            defs.frozen_bytes(provider[1], roots[name][1])
                        else:
                            _prelude(name, source, config, receipts)
                        if name == "AUXLib.ListLib":
                            defs.require(
                                not declared or name in prelude,
                                "late_dependency_prelude",
                            )
                        prelude.add(name)
                elif tag == "name":
                    defs.require(
                        unit not in seen | _RESERVED, "ambiguous_dependency_name"
                    )
                    seen.add(unit)
                    declared.add(unit)
                else:
                    commands.append((unit, frozenset(prelude)))
            if (
                prelude & {"Permutation", "Coq.Sorting.Permutation"}
                and not info["multiset"]
            ):
                info["multiset"].append("Permutation")
            if module not in _STANDARD:
                roots[logical] = (path, digest)
            if "AUXLib.ListLib" in prelude:
                # Infer the fold from the pinned declaration just as for
                # any user library, respecting local shadowing below.
                path = core._runtime_coq_module("AUXLib.ListLib", config.qcip_root)
                raw = defs.frozen_bytes(path, receipts["AUXLib.ListLib"])
                imported = {"order": {}}
                _interpret([(cmd, frozenset()) for cmd in _folds(raw)], imported, {})
                for name, direction in imported["order"].items():
                    if name not in seen:
                        info["order"][name] = direction
                    elif name not in declared:
                        # Two public providers may disagree on this name.
                        info["order"].pop(name, None)
            for name in declared:
                info["order"].pop(name, None)
            local = {}
            _interpret(commands, info, local)
            known.update(local)
        check_prelude_scope(seen, set(modules) & _STANDARD, config)
    except (core.JobError, ValueError, OSError, RecursionError) as exc:
        record["dependency_error"] = str(exc)
        return {}
    if "sum" not in seen and "AUXLib.ListLib" in info["definitions"]:
        info["integer_sum"] = True
    record["functional_dependencies"] = info
    return known


@lru_cache(maxsize=4)
def _folds(raw):
    return tuple(
        " ".join(cmd.split())
        for cmd in _commands(raw)
        if cmd.startswith(("Definition ", "Fixpoint "))
        and ": Prop" in cmd
        and "match" in cmd
    )


def branch_dependencies(facts, record):
    """Equal multisets have at most one representative in a given order."""
    info = record.get("functional_dependencies", {})
    bag, chains = [], {}
    for fact in facts:
        try:
            name, args = qcp_import.call(fact)
        except Unsupported:
            continue
        if name in info.get("multiset", ()) and len(args) == 2:
            bag.append(tuple(args))
        order = info.get("order", {}).get(name)
        if order and len(args) == 1:
            chains[args[0]] = order
    result = []
    for x, y in bag:
        for source, target in ((x, y), (y, x)):
            if target in chains:
                tag = "ordered_multiset:" + chains[target]
                result.append((tag, (source,), target))
    return result
