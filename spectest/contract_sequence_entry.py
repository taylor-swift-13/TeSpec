"""Introduce a ground list through a transparent, length-indexed array view.

The guard interpreter checks each closed list predicate in its defining
module. The ordinary heap interpreter still checks the complete expanded
array, including any trailing element, together with every other resource.
"""

import re

from . import auto_definitions as defs
from . import qcp_import
from .auto_definitions import ID, require
from .contract_branch import checked_branch
from .contract_entry_facts import checked_source
from .contract_ground import _BUILTINS, _STANDARD, Ground, _parameters, _stream
from .contract_library import check_prelude_scope
from .contract_query import _type


def _scope(rules, interpreter_type=Ground):
    """Only use initial definition blocks from pinned libraries.

    Later proofs cannot affect elaboration of this block. Do not combine
    the modules into a single namespace when interpreting their bodies.
    """
    roots, source, cfg, record = rules.context
    seen = set(_BUILTINS) | qcp_import.ARRAYS.keys()
    owners = {}
    imports = set(roots) & _STANDARD
    for root in dict.fromkeys(roots):
        if root in _STANDARD:
            continue
        commands = checked_source(root, rules)
        end = max(i for i, c in enumerate(commands) if c.startswith("Definition "))
        require(
            not any(
                re.match(
                    r"(?:\w+ )?(?:Definition|Fixpoint|Axiom|Notation|Module|Inductive|Parameter|Variable|Record|Require Export)\b",
                    cmd,
                )
                for cmd in commands[end + 1 :]
            ),
            "open_sequence_scope",
        )
        names, deps, decls = _stream((".\n".join(commands[: end + 1]) + ".\n").encode())
        require(
            len(set(names)) == len(names) and not seen.intersection(names),
            "ambiguous_sequence_name",
        )
        imports.update(deps)
        seen.update(names)
        require(deps <= _STANDARD, "open_sequence_import")
        interpreter = interpreter_type(
            sorted(deps | (set(roots) & _STANDARD)), source, cfg, record
        )
        interpreter.declarations = decls
        owners.update(dict.fromkeys(decls, interpreter))
    check_prelude_scope(set(owners), imports, cfg)
    return owners


def _definition(interpreter, name, sorts, result):
    (kind, _, params, ty, body), deps = interpreter.declarations[name]
    args = _parameters(params)
    require(
        kind == "Definition" and tuple(args.values()) == sorts and ty == result,
        "invalid_sequence_signature",
    )
    return tuple(args), body, deps


def _view(ground, op):
    """Recognize Array.full p (measure xs + 1) (append_literal xs)."""
    (addr, seq), body, scope = _definition(ground, op, ("Z", "list Z"), "Assertion")
    match = re.fullmatch(
        rf"({ID})\.full {addr} \(({ID}) {seq} \+ 1\) \(({ID}) {seq}\)", body
    )
    require(
        match
        and match[1] in qcp_import.ARRAYS
        and "SimpleC.SL.SeparationLogic" in scope,
        "unsupported_sequence_store",
    )
    array, measure, encode = match.groups()
    (x,), length, deps = _definition(ground, measure, ("list Z",), "Z")
    require(length == f"Zlength {x}" and "AUXLib.ListLib" in deps, "sequence_measure")
    (x,), image, deps = _definition(ground, encode, ("list Z",), "list Z")
    tail = re.fullmatch(rf"{x} \+\+ \[(-?[0-9]+)\]", image)
    require(tail and "Coq.Lists.List" in deps, "sequence_encoding")
    return array, measure, int(tail[1])


def _witness(decl, case, tests, size):
    name = decl["name"]
    if name in case.values:
        xs = case.values[name]
        require(
            type(xs) is list and len(xs) <= 128 and all(type(x) is int for x in xs),
            "invalid_sequence_pin",
        )
        yield xs
        return
    # Literals provide search hints only. Every guard is re-evaluated.
    require(type(size) is int and 0 <= size <= 128, "sequence_length_budget")
    digits = {0, 1, -1}
    for ground, _ in tests:
        for (_, _, _, _, body), _ in ground.declarations.values():
            digits.update(map(int, re.findall(r"(?<!\w)-?\d{1,9}\b", body)))
    for x in sorted(digits, key=lambda v: (abs(v), v))[:128]:
        yield [x] * size


def lower(c, rules, case):
    (decl,) = c["with"]
    (item,) = c["require"]
    branch = checked_branch(item)
    require(_type(decl) == "list Z" and not branch.names, "sequence_domain")
    symbol = decl["symbol"]
    occurrence = re.compile(rf"\b{re.escape(symbol)}\b")
    (view,) = [call for call in branch.calls() if occurrence.search(call[0])]
    atom, op, (ptr, xs) = view
    args = {a["symbol"]: a["name"] for a in c["args"]}
    require(xs == symbol and ptr in args and symbol not in args, "sequence_arguments")
    owners = _scope(rules)
    require(not (args.keys() | {symbol}) & owners.keys(), "sequence_shadow")
    array, measure, tail = _view(owners[op], op)
    tests, facts, lengths = [], [], []
    size = 1
    for fact in branch.facts:
        if not occurrence.search(fact):
            facts.append(fact)
        elif m := re.fullmatch(rf"({ID})\({symbol}\)", fact):
            ground = owners[m[1]]
            _definition(ground, m[1], ("list Z",), "Prop")
            tests.append((ground, m[1]))
        else:
            m = re.fullmatch(rf"{measure}\({symbol}\) == ({ID}|[0-9]+)", fact)
            require(m and (m[1] in args or m[1].isdigit()), "open_sequence_fact")
            lengths.append(m[1])
            size = int(m[1]) if m[1].isdigit() else case.arguments.get(args[m[1]], size)

    for seq in _witness(decl, case, tests, size):
        if not all(g.apply(name, [seq]) is True for g, name in tests):
            continue
        values = defs.native_list([*map(str, seq), str(tail)])
        resource = f"{array}.full({ptr}, {len(seq) + 1}, {values})"
        spatial = "; ".join(resource if s == atom else s for s in branch.atoms)
        pure = "; ".join([*facts, *(f"{len(seq)} == {n}" for n in lengths)])
        changed = dict(item, text=f"PROP[{pure}] LOCAL[] SEP[{spatial}]")
        return dict(c, require=[changed], **{"with": []}), {
            "rule": "sequence_view",
            "values": {decl["name"]: seq},
            "view": op,
            "guards": [name for _, name in tests],
        }
    require(False, "no_sequence_witness")
