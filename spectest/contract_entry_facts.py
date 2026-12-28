"""Ground introductions from the declaration's verified dependency scope.

A theorem of the form P M.c N.d gives a closed tuple, not a rewrite or
a claim about the remaining cases of P. Only resolved, shipped module
instances contribute such facts. User assertions remain obligations.
"""

import re
from functools import lru_cache

from . import auto_definitions as defs
from . import core
from .auto_definitions import ID, require
from .contract_branch import checked_branch
from .contract_constructors import _Reducer
from .contract_inductive import _prelude
from .predicate_imports import _commands, _provider


@lru_cache(maxsize=24)
def _units(raw):
    return tuple(" ".join(c.split()) for c in _commands(raw))


def checked_source(name, rules):
    _, source, config, record = rules.context
    provider = _provider(name, source, config)
    require(provider and provider[1], "missing_entry_context")
    actual, path, _ = provider
    bundled = core._runtime_coq_module(actual, core.bundled_qcip_root())
    require(path and bundled, "unsealed_entry_context")
    digest = core._sha256(bundled)
    require(
        record.setdefault("definitions", {}).setdefault(actual, digest) == digest,
        "entry_definition_changed",
    )
    return _units(defs.frozen_bytes(path, digest))


def project(c, rules):
    """Restrict the interpreter to the unique provider of a closed sublanguage."""
    roots, source, config, _ = rules.context
    require(len(roots) > 1, "singleton_scope")
    part = checked_branch(c["require"][0])
    calls = {
        op
        for _, op, _ in part.calls()
        if op not in ("store", "has_permission") and "." not in op
    }
    require(
        calls and not re.search(r"\b\w+\(", part.match["pure"]), "open_dependency_slice"
    )
    owners = set()
    for mod in roots:
        if mod in defs.PRELUDE:
            _prelude(mod, source, config)
            continue
        units = checked_source(mod, rules)
        for cmd in units:
            m = re.match(
                rf"(?:Definition|Fixpoint|Inductive|Parameter|Axiom|Notation|Lemma|Theorem) ({ID})\b",
                cmd,
            )
            if m and m[1] in calls:
                owners.add(mod)
    (owner,) = owners
    return [owner]


def _scopes(units):
    """Resolve plain non-nested modules and their public includes."""
    sections = {}
    pos = None
    for cmd in units:
        if cmd.startswith("Module ") and ":=" in cmd:
            continue
        if m := re.fullmatch(rf"Module (?:Type )?({ID})(.*)", cmd):
            require(pos is None and m[1] not in sections, "nested_source_scope")
            pos = m[1]
            sections[pos] = [cmd]
        elif pos and cmd == "End " + pos:
            pos = None
        elif pos:
            sections[pos].append(cmd)
    require(not pos, "unclosed_source_scope")
    return sections


def _qualified(s):
    return re.fullmatch(ID + r"\." + ID, s)


def _facts(root, scopes, rules):
    """Join qualified theorem arguments with the actual functor parameters."""
    index = {}
    for cmd in root:
        if "Require Import " not in cmd:
            continue
        for mod in core._coq_required_modules(cmd + "."):
            if mod in defs.PRELUDE or mod.startswith("Coq."):
                continue
            other = checked_source(mod, rules)
            if not any(x.startswith("Module Type ") for x in other):
                continue
            for name, body in _scopes(other).items():
                if body[0].startswith("Module Type "):
                    require(name not in index, "ambiguous_module_type")
                    index[name] = body
    public = {}
    for name, body in scopes.items():
        if "Export " + name not in root and "Import " + name not in root:
            continue
        for cmd in body:
            if not cmd.startswith("Include "):
                continue
            _, signature, *actual = cmd.split()
            if signature not in index or not set(actual) <= scopes.keys():
                continue
            header, *decls = index[signature]
            # Imported premises are supplied by the enclosing Include.
            formal = re.findall(r"\((" + ID + r")\s*:", header)
            if len(formal) != len(actual):
                continue
            aliases = dict(zip(formal, actual, strict=True))
            for j, unit in enumerate(decls):
                m = re.fullmatch(rf"(?:Theorem|Lemma) ({ID})\s*:\s*({ID}) (.+)", unit)
                if not m or not all(_qualified(a) for a in m[3].split()):
                    continue
                if j + 1 >= len(decls) or decls[j + 1] != "Proof":
                    continue
                if (
                    next(
                        (
                            x
                            for x in decls[j + 2 :]
                            if x in ("Qed", "Admitted", "Abort", "Defined")
                        ),
                        None,
                    )
                    != "Qed"
                ):
                    continue
                terms = []
                for a in m[3].split():
                    prefix, field = a.split(".")
                    if prefix not in aliases:
                        break
                    namespace = aliases[prefix]
                    terms.append(namespace + "." + field)
                else:
                    public.setdefault(m[2], []).append((name + "." + m[1], terms))
    return public, index


def _constant(term, scopes, index):
    namespace, field = term.split(".")
    block = scopes[namespace]
    if f"Definition {field} := {field}" in block:
        return field
    for include in block:
        if not include.startswith("Include "):
            continue
        signature = include.split()[1]
        for cmd in index.get(signature, []):
            if re.fullmatch(
                rf"Definition {field}\s*:\s*[\w.]+ -> option [\w.]+ := fun {ID} => None",
                cmd,
            ):
                return "fun _ => None"
    return term


def lower(c, rules, case):
    """Open an existential conjunction and join its ground introductions."""
    modules, source, config, record = rules.context
    (module,) = modules
    (parameter,) = c["with"]
    red = _Reducer(modules, source, config, rules.layout, record)
    ty = parameter["type"]
    require(ty in red.context.function_sorts, "unsupported_abstract_coordinate")
    root = checked_source(module, rules)
    scopes = _scopes(root)
    item = c["require"][0]
    branch = checked_branch(item)
    (atom,) = [t for t in branch.calls() if "." in t[1]]
    _, fn, actual = atom
    ns, op = fn.split(".")
    (command,) = [cmd for cmd in scopes[ns] if cmd.startswith("Definition " + op + " ")]
    m = re.fullmatch(
        rf"Definition {op} \(({ID})\s*:\s*addr\) \(({ID})\s*:\s*{ty}\)\s*:\s*Assertion := EX ({ID})\s*:\s*({ID}), (.+)",
        command,
    )
    require(m and len(set(m.groups()[:3])) == 3, "unsupported_existential_wrapper")
    ptr, abstract, hidden, sort, body = m.groups()
    require(
        len(actual) == 2
        and actual[1] == parameter["symbol"]
        and re.fullmatch(ID, actual[0]),
        "open_wrapper_argument",
    )
    guards = body.split(" && ")
    pred, *args = guards.pop().split()
    require(
        guards
        and set(args) <= {ptr, hidden, "0"}
        and hidden in args
        and pred in red.visible,
        "unsupported_spatial_premise",
    )
    facts, index = _facts(root, scopes, rules)
    choices = {}
    lemmas = []
    for fact in guards:
        mat = re.fullmatch(rf"“ ({ID}) ([\w ]+) ”", fact)
        require(
            mat and set(mat[2].split()) <= {abstract, hidden}, "unsupported_ground_fact"
        )
        ((lemma, values),) = facts[mat[1]]
        lemmas.append(lemma)
        for var, value in zip(mat[2].split(), values, strict=True):
            term = _constant(value, scopes, index)
            require(
                choices.setdefault(var, term) == term, "incompatible_intro_arguments"
            )
    tag = choices[hidden]
    require(red.types[sort][tag] == [], "nonconstant_constructor")
    name = parameter["name"]
    value = choices[abstract]
    given = case.values.get(name)
    if name in case.values:
        require(
            isinstance(given, dict)
            and set(given) == {"type", "rocq"}
            and given["type"] == ty
            and value == "fun _ => None",
            "unsupported_constant_instance",
        )
        (sig,) = (
            t
            for t in root
            if t.startswith(("Definition " + ty + ":", "Definition " + ty + " :"))
        )
        m = re.fullmatch(rf"Definition {ty}\s*:\s*Type := ({ID}) -> option ({ID})", sig)
        require(
            m
            and all(red.aliases.get(t, t) == "Z" for t in m.groups())
            and re.fullmatch(r"\(fun _ : Z => @None Z\)", given["rocq"]),
            "mismatched_intro_value",
        )
    env = {ptr: actual[0], hidden: {"ctor": tag, "args": []}, "0": "0"}
    (b,) = red.apply(pred, [env[arg] for arg in args], True, 1)
    require(b.exact and not b.exists, "unclosed_constructor")
    proof = {
        "rule": "ground_introduction",
        "lemmas": lemmas,
        "constructor": tag,
        "values": {name: given or {"type": ty, "rocq": value}},
    }
    pure = [*branch.facts, *b.pure]
    cells = [*branch.atoms]
    cells.remove(atom[0])
    text = defs.write_branch(
        defs.Branch(pure, cells + b.cells, list(branch.names), True)
    )
    require(
        not re.search(r"\b" + parameter["symbol"] + r"\b", text),
        "incomplete_abstraction",
    )
    return dict(c, require=[dict(item, text=text)], **{"with": []}), proof
