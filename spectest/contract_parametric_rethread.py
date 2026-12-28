"""A uniform output by rewiring a typed spine, with opaque payloads.

The owned successor cells determine the same node addresses for every
explanation of one input. Reverse those edges, leaving every other byte
and each node's private payload subheap untouched. This realizes the
shared_reversal rule without choosing a type or interpreting its predicate.
"""

import re

from . import auto_definitions as defs
from .auto_definitions import ID, require, unparen
from .contract_branch import checked_branch
from .contract_folds import _match
from .contract_library import _commands, check_prelude_scope
from .contract_relational_entry import _call, _compact
from .contract_terms import Terms
from .errors import JobError
from .heap_encoding import memory_profile
from .predicate_imports import _provider

_RESERVED = defs.RESERVED | {"_", "NULL", "addr", "rev", "Type"}


def _definition(rules, name):
    """Recover the polymorphic body from the *same* verified module."""
    modules, source, config, state = rules.context
    (module,) = modules
    memo = {}
    lib = Terms(rules.layout, modules, source, config, memo).library()
    require(name in lib.visible and name in lib.list_scope, "opaque_reversal")
    logical, path, _ = _provider(module, source, config)
    hashes = memo["definitions"]
    digest = hashes[logical]
    require(
        len(hashes) == 1
        and state.get("definitions", {}).get(logical, digest) == digest,
        "ambiguous_provider",
    )
    header = memo["definition_context"][logical]
    check_prelude_scope({name, "rev"}, header["prelude"], config)
    commands, _ = _commands(defs.frozen_bytes(path, digest))
    (cmd,) = [s for s in commands if s.startswith("Fixpoint " + name + " ")]
    scope = commands.index("Local Open Scope sac")
    require(
        "GeneratedLayout" in header["imports"]
        and "Import naive_C_Rules" in commands[:scope]
        and scope < commands.index(cmd)
        and not any(
            s.startswith(("Import ", "Require ", "From "))
            for s in commands[scope + 1 :]
        ),
        "unverified_field_notation",
    )
    return cmd, hashes, memo["address_interpretation"]["generated_layout_sha256"]


def _signature(name, cmd):
    m = re.fullmatch(
        rf"Fixpoint {name} \{{({ID})\s*:\s*Type\}} ((?:\([^()]+\)\s*)+): Assertion := (.+)",
        cmd,
    )
    require(m, "nonparametric_signature")
    ty, params, body = m.groups()
    formals = []
    roles = []
    for group in re.findall(r"\(([^()]+)\)", params):
        symbol, kind = map(str.strip, group.split(":"))
        require(re.fullmatch(ID, symbol), "invalid_formal")
        formals.append(symbol)
        if kind in ("Z", "addr"):
            roles.append("root")
        elif kind == "list " + ty:
            roles.append("sequence")
        else:
            require(
                re.fullmatch(rf"(?:addr|Z) -> {ty} -> Assertion", kind),
                "unknown_payload_type",
            )
            roles.append("payload")
    require(sorted(roles) == ["payload", "root", "sequence"], "missing_spine_parameter")
    return ty, roles, formals, body


def _spine(name, cmd, layout, target):
    ty, roles, formals, body = _signature(name, cmd)
    p = dict(zip(roles, formals, strict=True))
    root = p["root"]
    require("⟼" not in body, "ambiguous_notation")
    key, ((base, empty), (pattern, step)) = _match(body.replace("|->", "⟼"))
    require(
        key == p["sequence"]
        and base == "nil"
        and re.fullmatch(rf"“\s*{root} = (?:NULL|0)\s*” && emp", empty),
        "unknown_terminal",
    )
    head, tail = pattern.split(" :: ")
    m = re.fullmatch(
        rf"“\s*{root} <> (?:NULL|0)\s*” && EX ([\w ]+?)\s*:\s*(?:addr|Z), (.+)",
        step,
    )
    require(m, "unknown_step_guard")
    local = m[1].split()
    names = [name, ty, *formals, head, tail, *local]
    require(
        all(re.fullmatch(ID, s) for s in names)
        and len(set(names)) == len(names)
        and not set(names) & _RESERVED,
        "ambiguous_spine_binder",
    )
    (record,) = [a for a in layout["aggregates"] if a["id"] == target["id"]]
    require(target["kind"] == record["kind"] == "struct", "invalid_root_type")
    # Each factor owns a disjoint subheap. The only occurrence of the
    # successor besides its store is as the next recursive root.
    slots = {}
    child = payload = None
    for atom in m[2].split(" ** "):
        atom = unparen(atom)
        if cell := re.fullmatch(rf"(.+) # Ptr ⟼ ({ID})", atom):
            base, tag, (field,) = defs.field_access(cell[1])
            (slot,) = [s for s in record["fields"] if s["name"] == field]
            (offset,) = defs.resolve_field_path(layout, tag, [field])
            require(
                base == root
                and tag == record["name"]
                and slot["type"]["kind"] == "pointer"
                and slot["alignment"] == slot["size"] == 4
                and offset == slot["offset"]
                and offset % 4 == 0
                and cell[2] in local
                and cell[2] not in slots,
                "invalid_pointer_slot",
            )
            slots[cell[2]] = slot
        elif atom.startswith(name + " "):
            _, *args = atom.split()
            call = dict(zip(roles, args, strict=True))
            require(
                child is None
                and call["payload"] == p["payload"]
                and call["sequence"] == tail,
                "nonstructural_step",
            )
            child = call["root"]
        else:
            pred, addr, value = atom.split()
            require(
                payload is None and pred == p["payload"] and value == head,
                "changed_payload",
            )
            payload = addr
    offsets = [s["offset"] for s in slots.values()]
    require(
        child in slots
        and slots[child]["type"]["target"] == target
        and slots.keys() == set(local)
        and 0 in offsets
        and len(set(offsets)) == len(slots)
        and payload in ({root} | slots.keys()) - {child},
        "unproved_route",
    )
    return roles, slots[child]["offset"], sorted(offsets)


def _atom(item):
    branch = checked_branch(item)
    require(not branch.names and not branch.facts, "unresolved_constraints")
    (text,) = branch.atoms
    return _call(text)


def _cover(c, rules):
    from .contract_query import _checked_symbol

    (pre,), (post,) = c["require"], c["ensure"]
    (arg,), (ty,) = c["args"], c["type_parameters"]
    op, (param,), before = _atom(pre)
    end, (other,), after = _atom(post)
    ret = c["return_binder"]
    ptr = arg["layout"]
    decls = {d["symbol"]: _compact(d["type"]) for d in c["with"]}
    names = [_checked_symbol(d["symbol"]) for d in [arg, ret, *c["with"]]] + [ty, op]
    require(
        c["heap_mode"] == "exact"
        and not c.get("globals")
        and c["return_type"] != "void"
        and c["result"] == ret["symbol"]
        and arg["type"] == ret["type"] == "Z"
        and ptr["kind"] == "pointer"
        and ptr == c["return_layout"]
        and param == other == ty
        and op == end
        and re.fullmatch(ID, ty)
        and len(set(names)) == len(names)
        and not set(names) & _RESERVED,
        "ambiguous_reversal",
    )
    require(
        memory_profile(
            {
                k: rules.layout[k]
                for k in ("architecture_bits", "byte_order", "memory_rules")
            }
        )
        == 32,
        "pointer_layout",
    )
    cmd, hashes, digest = _definition(rules, op)
    roles, link, offsets = _spine(op, cmd, rules.layout, ptr["target"])
    src, dst = [dict(zip(roles, args, strict=True)) for args in (before, after)]
    seq, payload = src["sequence"], src["payload"]
    require(
        decls == {seq: f"list({ty})", payload: f"(Z->({ty}->Assertion))"}
        and seq != payload
        and src["root"] == arg["symbol"]
        and dst["root"] == ret["symbol"]
        and dst["payload"] == payload
        and _call(dst["sequence"]) == ("rev", [ty], [seq]),
        "different_payload_or_order",
    )
    proof = {
        "rule": "parametric_rethread",
        "predicate": op,
        "link_offset": link,
        "offsets": offsets,
        "layout": digest,
    }
    return [
        {
            "require_branch": 0,
            "definitions": hashes,
            "alternatives": [{"ensure_branch": 0, "recursive": proof}],
        }
    ]


def rethread(c, rules):
    """Produce one common physical exit for every legal type and binding."""
    try:
        return _cover(c, rules)
    except (
        ValueError,
        TypeError,
        IndexError,
        KeyError,
        OSError,
        RecursionError,
        JobError,
    ):
        return None
