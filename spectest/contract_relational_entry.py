"""Positive entry instances for predicate parameters and open element types.

These choices restrict the legal entries. They never simplify a universal
obligation or justify rejection. In particular, a liberal precondition with a
constant true postcondition says nothing about termination of its program.
"""

import json
import re
from pathlib import Path

from . import auto_definitions as defs
from . import core
from .auto_definitions import ID, require
from .contract_branch import checked_branch
from .contract_folds import _match
from .predicate_imports import _normalized_commands, _provider

_STATE = "MonadLib.StateRelMonad.StateRelMonad"
_BUNDLE = "MonadLib.MonadLib"
_STATE_LIBS = {
    _STATE,
    "MonadLib.StateRelMonad.safeexec_lib",
    "MonadLib.StateRelMonad.StateRelBasic",
    "MonadLib.StateRelMonad.StateRelHoare",
    "MonadLib.Monad",
    "SetsClass.SetsDomain",
    "SetsClass.SetsClass",
}
_TOP = "fun _ _ => True"
_BOTTOM = "fun _ _ _ _ => False"
_IMPLICIT_IDENTITY = r"(fun x => (fun s y t => y = x /\ t = s))"


def _compact(text):
    return "".join(text.split())


def _check_image_layout(path, raw, layout):
    """Reproduce a prepared library from a bundled original, byte for byte.

    The staged name is only a lookup key. A manifest alone cannot certify a
    user-supplied library. Projected and rewritten imports remain unsupported.
    """
    from .layout import generate_layout_source, target_layout_digest
    from .layout_libraries import elaborate_library

    folder = path.parent
    require(folder.parts[-2:] == ("dependencies", "coq"), "unknown_layout_location")
    context = json.loads((folder.parents[1] / "job.json").read_bytes())["field_layout_context"]
    (module,) = [m for m, name in context["modules"].items() if name == path.stem]
    require(
        re.fullmatch(rf"{ID}(?:\.{ID})+", module)
        and context["target_layout_sha256"] == target_layout_digest(layout),
        "wrong_image_layout",
    )
    original = core._runtime_coq_module(module, core.bundled_qcip_root())
    address = Path(__file__).resolve().parents[1] / "runtime/tespec/LayoutAddress.v"
    require(
        original
        and raw == elaborate_library(original.read_text(), check_address_aliases=True).encode()
        and (folder / "GeneratedLayout.v").read_bytes() == generate_layout_source(layout).encode()
        and (folder / "LayoutAddress.v").read_bytes() == address.read_bytes(),
        "unverified_image_layout",
    )


def _scope(rules, relational, *, image=False):
    """Resolve only a verified state-relation export. Reject error monads.

    Installed libraries are matched to the distribution. A local wrapper
    may add transparent definitions but may not introduce notation, alternate
    imports, tactics or instances. Re-exports are checked recursively.
    """
    modules, source, config, record = rules.context
    hashes = {}
    visible = []
    found = False

    def read(module, *, direct=False):
        provider = _provider(module, source, config)
        require(provider and provider[1], "missing_relational_library")
        name, path, _ = provider
        ref = core._runtime_coq_module(name, core.bundled_qcip_root())
        digest = core._sha256(ref or path)
        require(
            record.get("definitions", {}).get(name, digest) == digest,
            "inconsistent_library",
        )
        raw = defs.frozen_bytes(path, digest)
        if image and direct and not ref and re.fullmatch(r"TeSpecLayout_[0-9a-f]{24}", name):
            _check_image_layout(path, raw, rules.layout)
            ref = path
        if name in hashes:
            return
        require(len(hashes) < 64, "relational_library_budget")
        hashes[name] = digest
        require(ref or direct, "unverified_relational_library")
        if not direct or name in _STATE_LIBS or name == "FP.PartialOrder_Setoid":
            return
        nonlocal found
        commands = _normalized_commands(raw)
        imported = set()
        for cmd in commands:
            if cmd.startswith(("From ", "Require ")):
                deps = core._coq_required_modules(cmd + ".")
                if not ref:
                    require(
                        all(n in defs.PRELUDE | {_STATE, _BUNDLE} for n in deps),
                        "unverified_relational_import",
                    )
                imported.update(deps)
                require(not any("MonadErr" in n for n in deps), "error_monad")
                if "Require Export " in cmd:
                    for dep in deps:
                        if not dep.startswith("Coq."):
                            read(dep, direct=True)
            elif not ref:
                require(
                    cmd.startswith(("Definition ", "Fixpoint "))
                    or cmd
                    in {
                        "Import naive_C_Rules",
                        "Local Open Scope sac",
                        "Export StateRelMonad",
                    },
                    "unverified_relational_scope",
                )
            require(
                not re.match(
                    r"(?:\w+ )?(?:Definition|Fixpoint|Parameter|Variable|Axiom|Inductive|Notation|Instance|Module|Class) (?:safeExec|ATrue|StateRelMonad|equiv|Equiv|program|NULL|emp|nil|tt|unit|cons|bind|Monad|list|True|False|nat|Z|bool|naive_C_Rules|Assertion)\b",
                    cmd,
                ),
                "shadowed_relational_primitive",
            )
        if _BUNDLE in imported and "Export StateRelMonad" in commands:
            read(_BUNDLE)
            found = True
        visible.extend(commands)

    for module in modules:
        if module.startswith("Coq."):
            require(
                module in defs.PRELUDE and not _provider(module, source, config),
                "unknown_relational_prelude",
            )
        else:
            read(module, direct=True)
    if not relational:
        read("SimpleC.SL.CommonAssertion")
        for suffix, digest in (
            defs.QCP_INTEGER_PRELUDE | defs._QCP_ADDRESS_PRELUDE
        ).items():
            path = config.qcip_root / "SeparationLogic" / "SeparationLogic" / suffix
            defs.frozen_bytes(path, digest)
            hashes["prelude/" + suffix] = digest
    if relational:
        require(found or _STATE in hashes, "missing_state_relation_export")
        for module in sorted(_STATE_LIBS):
            read(module)
    return visible, hashes


def _call(text):
    """A whole typed call. Nested type arguments may themselves use commas."""
    m = re.match(rf"({ID})\s*", text)
    require(m, "invalid_typed_call")
    types, end = core._consume_balanced(text, m.end(), "{", "}")
    args, stop = core._consume_balanced(text, end, "(", ")")
    require(stop == len(text), "trailing_typed_call")
    return (
        m[1],
        list(map(_compact, core._split_top_level(types, ","))),
        core._split_top_level(args, ","),
    )


def _initial(predicate, state, commands):
    if _compact(predicate) == "ATrue{" + state + "}":
        if re.fullmatch(r"list\(.+\)", state):
            return "nil"
        return {"unit": "tt", "Z": "0", "nat": "O", "bool": "false"}[state]
    op, (ty,), (value,) = _call(predicate)
    require(op == "equiv" and ty == state, "unknown_initial_predicate")
    # Equiv is a type class. Its name alone gives no reflexivity.
    m = re.fullmatch(r"list\((" + ID + r")\)", state)
    require(m and re.fullmatch(ID, value), "unknown_state_type")
    sort = "list " + m[1]
    instances = [
        cmd
        for cmd in commands
        if re.search(r"Instance \w+ : Equiv \(" + sort + r"\)", cmd)
    ]
    require(
        len(instances) == 1
        and re.fullmatch(
            r"#\[export\] Instance " + ID + r" : Equiv \(" + sort + r"\) := eq",
            instances[0],
        ),
        "unknown_state_equality",
    )
    require(f"Definition {value} : {sort} := nil" in commands, "unknown_initial_state")
    return value


def _argument(ty):
    return "(" + ty + ")" if " " in ty else ty


def _closed_sort(ty):
    """A closed first-order type witness over lists and binary products."""
    if ty in ("Z", "unit"):
        return True
    if ty.startswith("list "):
        return _closed_sort(defs.unparen(ty[5:]))
    if ty.startswith("(") and ty.endswith(")"):
        pair = defs.split_operator(ty[1:-1], " * ")
        return pair and all(_closed_sort(defs.unparen(s)) for s in pair)
    return False


def _sort(token, types):
    if token in types:
        return types[token]
    if m := re.fullmatch(rf"list\(({ID})\)", token):
        return "list " + m[1]
    if m := re.fullmatch(r"\(([^*]+)\*([^*]+)\)", token):
        left, right = (_argument(_sort(k, types)) for k in m.groups())
        return f"({left} * {right})"
    require(re.fullmatch(ID, token), "unsupported_image_sort")
    return token


def _closed(arg, decls, pinned):
    """Print the closed coordinates also checked by the remaining entry."""
    if arg == "nil{Z}":
        return "(@nil Z)"
    require(arg in decls and arg in pinned, "open_image_coordinate")

    def scalar(value, ty):
        if ty == "Z":
            require(type(value) is int, "noninteger_coordinate")
            return str(value) if value >= 0 else f"({value})"
        require(
            type(value) is dict
            and value.keys() == {"ctor", "args"}
            and isinstance(value["ctor"], str)
            and re.fullmatch(ID, value["ctor"])
            and value["ctor"] not in ("r", "s")
            and type(value["args"]) is list
            and value["args"],
            "open_constructor_coordinate",
        )
        fields = " ".join(scalar(x, "Z") for x in value["args"])
        return f"({value['ctor']} {fields})"

    ty = _compact(decls[arg]["type"])
    data = pinned[arg]
    if m := re.fullmatch(rf"list\(({ID})\)", ty):
        require(type(data) is list and len(data) <= 128, "invalid_image_sequence")
        acc = "(@nil Z)" if m[1] == "Z" else "nil"
        for x in reversed(data):
            acc = f"(cons {scalar(x, m[1])} {acc})"
        return acc
    return scalar(data, ty)


def _safety(fact, commands, decls, choose, types, pinned, *, exact=False):
    """Introduce either the greatest postcondition or the exact state image."""
    _, (state, result), (initial, program, post) = _call(fact)
    require(
        post in decls
        and _compact(decls[post]["type"]) == f"({result}->({state}->Prop))",
        "unbound_postcondition",
    )
    start = _initial(initial, state, commands)
    action = program
    continuation = None
    if program.startswith("bind{"):
        _, (sigma, arg, ret), (action, cont) = _call(program)
        require(
            sigma == state
            and result == ret
            and cont in decls
            and _compact(decls[cont]["type"]) == f"({arg}->program({state}{ret}))",
            "unknown_continuation",
        )
        continuation = _BOTTOM
        if exact or cont in pinned:
            domain = _sort(arg, types)
            world = _sort(state, types)
            ty = f"{domain} -> program {_argument(world)} {_argument(domain)}"
            # After substitution both sides of a reflexive equality can
            # be lambdas. Neither side then supplies an expected type.
            term = rf"(fun (x : {domain}) (s : {world}) y t => y = x /\ t = s)"
            identity = {"type": ty, "rocq": term}
            # Preserve a user-supplied implicit identity verbatim.
            if pinned.get(cont) == {"type": ty, "rocq": _IMPLICIT_IDENTITY}:
                identity = pinned[cont]
            require(
                pinned.get(cont, identity) == identity and domain == _sort(ret, types),
                "unsupported_fixed_continuation",
            )
            continuation = identity
        choose(cont, continuation)
    # The program body is opaque to this rule, but the head must have
    # one actual provider in the imported declaration environment.
    head = re.match(rf"({ID})(?:\(|$)", action)
    require(
        head
        and head[1] not in decls
        and sum(
            cmd.startswith(("Definition " + head[1] + " ", "Fixpoint " + head[1] + " "))
            for cmd in commands
        )
        == 1,
        "unknown_relational_program",
    )
    if not exact and (post not in pinned or pinned[post] == _TOP):
        choose(post, _TOP)
    else:
        # The strongest post-image at this state is itself an admissible
        # liberal postcondition. No reachability or termination is inferred.
        require(start not in ("r", "s") and head[1] not in ("r", "s"), "image_capture")
        term = head[1]
        if action != term:
            args, stop = core._consume_balanced(action, len(term), "(", ")")
            require(stop == len(action), "open_image_program")
            for a in core._split_top_level(args, ","):
                term += " " + _closed(a, decls, pinned)
        if continuation is not None:
            require(isinstance(continuation, dict), "open_image_continuation")
            term = f"Monad.bind ({term}) {continuation['rocq']}"
        ty = " -> ".join(
            [_argument(_sort(t, types)) for t in (result, state)] + ["Prop"]
        )
        choose(post, {"type": ty, "rocq": f"(fun r s => {term} {start} r s)"})
    return {"state": start, "post": post, "program": program}


def exact_inputs(contract, rules, initial, bound, missing, observed):
    """Propose a state image for one captured call. Never project its contract.

    At a unique start s, safeExec P m X requires inclusion of m s in X.
    Choose m s itself, even if it is empty. A continuation may be tested at
    the identity when its result type is free. Neither choice proves a VC.
    """
    (entry,) = contract["require"]
    (exit_,) = contract["ensure"]
    pre, post = map(checked_branch, (entry, exit_))
    (guard,) = [f for f in pre.facts if f.startswith("safeExec{")]
    (goal,) = [f for f in post.facts if f.startswith("safeExec{")]
    _, (state, result), (start, program, image) = _call(guard)
    _, outputs, (_, observation, target) = _call(goal)
    require(
        (state == "unit" or start.startswith("equiv{"))
        and outputs == [state, result] and image == target,
        "unsupported_state_image",
    )
    params = set(contract["type_parameters"])
    decls = {d["symbol"]: d for d in contract["with"]}
    locals_ = contract["args"] + contract["with"] + contract.get("globals", [])
    symbols = {d["symbol"] for d in locals_}
    require(
        len(symbols) == len(locals_)
        and not symbols.intersection(pre.names)
        and not symbols.intersection(post.names)
        and not symbols.intersection(params | {"safeExec", "bind", "ATrue", "equiv", "applyf", "return"})
        and image in decls and decls[image]["name"] in missing,
        "ambiguous_image_binder",
    )
    # Only coordinates fixed by a user or a heap read may enter the image.
    pinned = {
        s: bound.values[name]
        for s, d in decls.items()
        if (name := d["name"]) in bound.values
        and any(name in fixed and fixed[name] == bound.values[name] for fixed in (observed, initial.values))
    }
    types = dict(initial.types)
    used = {image}
    op, sorts, args = _call(observation)
    if program.startswith("bind{"):
        _, (_, domain, _), (_, cont) = _call(program)
        require(
            op == "applyf" and sorts == [domain, f"program({state}{result})"]
            and len(args) == 2 and args[0] == cont,
            "unknown_image_observation",
        )
        used.add(cont)
        if result in params:
            ty = _sort(domain, {})
            require(_closed_sort(ty), "open_continuation_domain")
            types.setdefault(result, ty)
    else:
        require(op == "return" and sorts == outputs and len(args) == 1,
                "unknown_image_observation")
    require(
        types.keys() == params and params <= {result}
        and not params.intersection(re.findall(ID, state))
        and not initial.values.keys() & set(missing),
        "unknown_image_parameters",
    )
    # An image or continuation shared with a second constraint may require a
    # different witness. Do not retry by replacing an explicit value.
    for clause in (entry, exit_):
        names = re.findall(ID, clause["text"])
        require(all(names.count(k) == 1 for k in used), "escaping_image")
    values = {}

    def choose(symbol, value):
        name = decls[symbol]["name"]
        if name in bound.values:
            require(bound.values[name] == value, "changed_image_binding")
        else:
            values[name] = value

    commands, _ = _scope(rules, True, image=True)
    _safety(guard, commands, decls, choose, types, pinned, exact=True)
    require(values.keys() == set(missing), "incomplete_image")
    return values, types


def _empty(atom, commands, decls, choose, params, pinned):
    """Project a typed empty sequence arm without evaluating its step.

    In the selected branch the storage relation is not applied. Choosing
    the constant empty assertion supplies a total inhabitant of its type.
    """
    op, (ty,), args = _call(atom)
    require(ty in params, "nonparametric_constructor")
    (cmd,) = [c for c in commands if c.startswith("Fixpoint " + op + " ")]
    sig = re.fullmatch(
        rf"Fixpoint {op} \{{({ID})\s*:\s*Type\}} ((?:\([^()]+\)\s*)+): Assertion := (.+)",
        cmd,
    )
    require(sig, "unknown_parametric_signature")
    param, groups, body = sig.groups()
    key, arms = _match(body.replace("|->", "⟼"))
    (base, step) = arms
    require(
        base[0] == "nil" and re.fullmatch(rf"{ID} :: {ID}", step[0]),
        "unknown_base_constructor",
    )
    scalar = {}
    names = set()
    empty = False
    for group, actual in zip(re.findall(r"\(([^()]+)\)", groups), args, strict=True):
        formal, _, kind = group.partition(":")
        formal = formal.strip()
        require(
            re.fullmatch(ID, formal)
            and formal not in names | {param, "NULL", "nil", "emp"}
            and re.fullmatch(ID, actual),
            "ambiguous_formal",
        )
        names.add(formal)
        if formal == key:
            require(
                kind.strip() == "list " + param
                and _compact(decls[actual]["type"]) == "list(" + ty + ")",
                "not_a_sequence",
            )
            typed = {"type": "list " + params[ty], "value": []}
            choose(actual, typed if pinned.get(actual) == typed else [])
            empty = True
        elif kind.strip() in ("addr", "Z"):
            scalar[formal] = actual
        else:
            require(
                kind.strip()
                in (
                    "addr -> " + param + " -> Assertion",
                    "Z -> " + param + " -> Assertion",
                )
                and _compact(decls[actual]["type"]) == "(Z->(" + ty + "->Assertion))",
                "unknown_storage_relation",
            )
            store = {"type": "Z -> Z -> Assertion", "rocq": "naive_C_Rules.store_int"}
            choose(
                actual,
                store
                if params[ty] == "Z" and pinned.get(actual) == store
                else "fun _ _ => emp",
            )
    require(empty, "missing_sequence")
    if base[1] == "emp":
        return []
    m = re.fullmatch(rf"“\s*({ID}) = ({ID}|0)\s*” && emp", base[1])
    require(m, "unsupported_base")
    scalar.update(NULL="0")
    scalar["0"] = "0"
    return [scalar[m[1]] + " == " + scalar[m[2]]]


def lower(contract, rules, case=None):
    """Specialize one Require only. All remaining pure and spatial goals stay."""
    (item,) = contract["require"]
    pre = checked_branch(item)
    monad = any(f.startswith("safeExec{") for f in pre.facts)
    params = set(contract["type_parameters"])
    if not (monad or params):
        return contract, {}
    commands, definitions = _scope(rules, monad)
    decls = {d["symbol"]: d for d in contract["with"]}
    bound = [
        d["symbol"]
        for d in contract["args"] + contract["with"] + contract.get("globals", [])
    ] + list(pre.names)
    require(
        len(bound) == len(set(bound))
        and not (set(bound) & ({"ATrue", "safeExec", "bind", "equiv"} | params)),
        "ambiguous_input_binder",
    )
    values = {}
    types = {}
    used = set()
    states = []
    for name in sorted(params):
        ty = case.types.get(name, "unit") if case else "unit"
        require(
            ty in ("unit", "Z")
            or monad
            and isinstance(ty, str)
            and len(ty) <= 256
            and _closed_sort(ty),
            "unsupported_type_witness",
        )
        types[name] = ty
    pinned = {
        symbol: case.values[d["name"]]
        for symbol, d in decls.items()
        if case and d["name"] in case.values
    }

    def choose(symbol, value):
        name = decls[symbol]["name"]
        if case and name in case.values:
            require(case.values[name] == value, "fixed_relational_witness")
        require(
            values.setdefault(name, value) == value, "inconsistent_relational_witness"
        )
        used.add(symbol)

    pure = []
    spatial = []
    for fact in pre.facts:
        if fact.startswith("safeExec{"):
            states.append(_safety(fact, commands, decls, choose, types, pinned))
        else:
            pure.append(fact)
    for atom in pre.atoms:
        if params and re.match(ID + r"\s*\{", atom):
            pure.extend(_empty(atom, commands, decls, choose, types, pinned))
        else:
            spatial.append(atom)
    require(used, "missing_relational_witness")
    keep = [d for d in contract["with"] if d["symbol"] not in used]
    text = item["text"]
    for group, remaining in (("spatial", spatial), ("pure", pure)):
        lo, hi = pre.match.span(group)
        text = text[:lo] + "; ".join(remaining) + text[hi:]
    remaining_types = [d["type"] for d in keep + item["exists"]]
    require(
        not (used | params).intersection(
            re.findall(ID, " ".join([text, *remaining_types]))
        ),
        "escaping_relational_parameter",
    )
    result = dict(contract, require=[dict(item, text=text)], type_parameters=[])
    result["with"] = keep
    return result, {
        "rule": "liberal_precondition" if monad else "empty_constructor",
        "values": values,
        "types": types,
        "states": states,
        "definitions": definitions,
    }
