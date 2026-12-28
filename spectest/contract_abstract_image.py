"""Transport facts through an existential representation relation.

If I(t) and R(t,m) are the hidden premises of an assertion, a commuting
square for f and g lifts a physical implementation of t -> f(t) to m ->
g(m). The construction need not recover or even compare the logical m.
For exclusion, a lower bound on *all* representatives is essential. We
derive it from disjoint labels in the finite support of a partial function.
"""

import re

from . import qcp_import as qcp
from .auto_definitions import ID, require
from .contract_capacity import _WORD, _branch, _holds, _pack
from .contract_constructors import _Reducer
from .contract_entry_facts import _constant, _facts, _scopes, checked_source
from .contract_extended_cover import _MISS, _laws
from .contract_folds import _parts
from .contract_inductive_transport import transport
from .contract_library import checked_layout
from .contract_terms import Terms
from .heap_encoding import memory_profile


def _wrapper(scopes, op, ty):
    namespace, fn = op.split(".")
    (command,) = [c for c in scopes[namespace] if c.startswith(f"Definition {fn} ")]
    m = re.fullmatch(
        rf"Definition {fn} \(({ID})\s*:\s*addr\) \(({ID})\s*:\s*{ty}\)\s*:\s*Assertion := EX ({ID})\s*:\s*({ID}), (.+)",
        command,
    )
    require(m and len(set(m.groups()[:3])) == 3, "ambiguous_representation")
    p, a, t, sort, body = m.groups()
    *facts, atom = body.split(" && ")
    inv, rel = sorted(facts, key=lambda f: len(f.split()))
    i = re.fullmatch(rf"“ ({ID}) {t} ”", inv)
    r = re.fullmatch(rf"“ ({ID}) {t} {a} ”", rel)
    pred, first, *rest, last = atom.split()
    require(
        i
        and r
        and first == p
        and last == t
        and set(rest) <= {"0"}
        and not {i[1], r[1], pred}.intersection({p, a, t}),
        "open_representation",
    )
    return i[1], r[1], pred, sort, len(rest)


def _simulation(laws, inv, rel, op, arity):
    """Find the *same* transformer in two closed, quantified lemmas."""
    actual = " ".join(f"#{j + 2}" for j in range(arity))
    short = " ".join(f"#{j + 1}" for j in range(arity))
    for statement, theorem in laws.items():
        m = re.fullmatch(
            rf"{inv} #0 -> {rel} #0 #1 -> {rel} \(({ID}) {actual} #0\) \({op} {actual} #1\)",
            statement,
        )
        if m and (valid := laws.get(f"{inv} #0 -> {inv} ({m[1]} {short} #0)")):
            return m[1], [valid, theorem]
    raise ValueError("no_commuting_square")


def _instances(scopes, index, namespace):
    """Instantiate the public declarations of included parametric libraries."""
    for cmd in scopes[namespace]:
        if not cmd.startswith("Include "):
            continue
        _, signature, *actual = cmd.split()
        if signature not in index or not set(actual) <= scopes.keys():
            continue
        header, *decls = index[signature]
        formal = re.findall(r"\((" + ID + r")\s*:", header)
        aliases = dict(zip(formal, actual, strict=True))
        yield [
            re.sub(
                r"\b(" + ID + r")(?=\.|\)$)",
                lambda m, aliases=aliases: aliases.get(m[1], m[1]),
                s,
            )
            for s in decls
        ]


def _constructor(scopes, shape, module, lib):
    """Resolve an imported constructor to a label and all recursive fields."""
    n = shape["constructor"]
    sorts = lib.types[shape["sort"]][n]
    # The lifted constructor law must cover *every* concrete constructor.
    # Distinct projections of an unrestricted product give a right inverse.
    signature = re.fullmatch(rf"Module {module} <: {ID} ({ID})", scopes[module][0])
    require(signature, "unresolved_constructor_label")
    (_, definition) = scopes[signature[1]]
    m = re.fullmatch(rf"Definition t := \(({ID}) \* ({ID})\)%type", definition)
    require(
        m and all(lib.aliases.get(x, x) == "Z" for x in m.groups()), "restricted_label"
    )
    (spec,) = [s for s in scopes[module] if re.match(rf"Definition {n} ", s)]
    header, rhs = spec.split(" := ")
    _, _, label, *children = header.split()
    head, *fields = _parts(rhs)
    require(
        head == n
        and len(fields) == len(sorts)
        and len(children) == len(shape["links"])
        and len(set(children + [label, n])) == len(children) + 2,
        "nonlinear_constructor",
    )
    # The single label may contribute many scalars. Its children carry
    # exactly the rank of their respective subterms, in any field order.
    selected, labels = [], []
    for f, ty in zip(fields, sorts, strict=True):
        if ty == shape["sort"]:
            selected.append(f)
        else:
            labels.append(f)
    require(
        sorted(labels) == [f"(fst {label})", f"(snd {label})"], "nonsurjective_label"
    )
    require(sorted(selected) == sorted(children), "incomplete_child_cover")


def _point_update(scopes, index, command, domain):
    """The operation changes one coordinate and preserves all others."""
    alias = re.fullmatch(rf"Definition {ID} := ({ID}\.{ID})", command)
    require(alias, "unknown_update_alias")
    target = alias[1]
    module, op = target.split(".")
    (rule,) = [
        s
        for block in _instances(scopes, index, module)
        for s in block
        if s.startswith(f"Definition {op} ")
    ]
    head, body = rule.split(" := ")
    key, value, base = re.findall(r"\((" + ID + r")\s*:", head)
    m = re.fullmatch(
        rf"fun ({ID}) => if {domain}\.eq_dec \1 {key} then Some {value} else {base} \1",
        body,
    )
    require(
        m
        and len({key, value, base, m[1]}) == 4
        and "Definition eq_dec := Z.eq_dec" in scopes[domain],
        "unknown_update_semantics",
    )
    return target


def _support(proof, scopes, index, provider, lib, empty, shape):
    """Derive |dom(m)| <= rank(t) for every related representation.

    The empty case contributes no label. A step can add at most one key
    to the union of its children's supports. Neither order nor uniqueness
    of labels in the representation is needed.
    """
    module, _ = empty.split(".")
    rel = proof["relation"]
    ((block, definition),) = [
        (block, s)
        for block in _instances(scopes, index, provider)
        for s in block
        if s.startswith(f"Definition {rel} ")
    ]
    m = re.fullmatch(
        rf"Definition {rel} \(({ID})\s*:\s*{module}\.t\) \(({ID})\s*:\s*({ID})\.t -> option {ID}\.t\)\s*:\s*Prop := forall ({ID}) ({ID}), \2 \4 = Some \5 <-> ({ID}) \1 \4 \5",
        definition,
    )
    require(m and len(set(m.groups())) == 6, "nonextensional_view")
    domain, edge = m[3], m[6]
    require(
        {"Definition t := Z", "Definition eq := @eq Z"} <= set(scopes[domain])
        and f"Definition t := {shape['sort']}" in scopes[module],
        "nonstandard_label_type",
    )
    require(
        any(
            f"Include (EqLtLeNotation {domain})" in b
            for b in _instances(scopes, index, provider)
        ),
        "unresolved_equality",
    )
    _constructor(scopes, shape, module, lib)
    laws = _laws(block)
    n = len(shape["links"])
    xv = f"#{n + 1} #{n + 2}"
    params = " ".join(f"#{i}" for i in range(n + 1))
    prefix = f"{edge} ({module}.{shape['constructor']} {params}) {xv} <-> "
    ((statement, law),) = [(s, th) for s, th in laws.items() if s.startswith(prefix)]
    terms = statement[len(prefix) :].split(r" \/ ")
    for i in range(1, n + 1):
        terms.remove(f"{edge} #{i} {xv}")
    (label,) = terms
    require(
        re.fullmatch(rf"#{n + 1} == #0\.\({ID}\) /\\ #{n + 2} = #0\.\({ID}\)", label),
        "unbounded_support",
    )
    base = laws[f"{edge} {empty} #0 #1 <-> False"]
    proof["lemmas"].extend([provider + "." + base, provider + "." + law])
    proof["update"] = _point_update(
        scopes, index, lib.context.pure[proof["operation"]], domain
    )
    proof["support"] = {"relation": edge, "leaf": 0, "local": 1, "children": n}


def _instance(c, rules, *, growth):
    from .contract_query import _checked_symbol, _validate_names

    (ghost,) = c["with"]
    (pre,), (post,) = c["require"], c["ensure"]
    roots, source, cfg, _ = rules.context
    (root,) = roots
    require(
        not c["type_parameters"]
        and not c.get("globals")
        and c.get("heap_mode", "exact") == "exact"
        and rules.layout["architecture_bits"] == 32,
        "unsupported_image_scope",
    )
    (pointer,) = [x for x in c["args"] if x["layout"]["kind"] == "pointer"]
    ptr, data, ty = pointer["symbol"], ghost["symbol"], ghost["type"]
    scalars = {
        x["symbol"]
        for x in c["args"]
        if x["layout"] == {"kind": "basic", "name": "int"}
    }
    symbols = {_checked_symbol(x["symbol"]) for x in c["args"] + [ghost]}
    require(
        len(scalars) + 1 == len(c["args"])
        and len(symbols) == len(c["args"]) + 1
        and all(x["type"] == "Z" for x in c["args"])
        and re.fullmatch(ID, ty),
        "invalid_map_parameter",
    )
    result = c["result"]
    if result:
        require(
            result not in symbols
            and result == _checked_symbol(c["return_binder"]["symbol"])
            and c["return_binder"]["type"] == "Z"
            and pointer["layout"] == c["return_layout"],
            "invalid_map_result",
        )
        symbols.add(result)
    _validate_names(c)
    guards, pred, before, x, frame = _branch(pre, ptr, symbols)
    facts, other, after, y, cell = _branch(post, ptr, symbols)
    require(
        frame == cell
        and pred == other
        and before == (x, data)
        and len(after) == 2
        and not facts
        and (
            (frame and not result and c["return_type"] == "void" and after[0] == y)
            or (not frame and result and after[0] == result)
        ),
        "different_resources",
    )
    op, args = qcp.call(after[1])
    require(
        re.fullmatch(ID, op)
        and "." in pred
        and op not in symbols | {x, y}
        and args[-1] == data
        and set(args[:-1]) <= scalars
        and (len(args) == 3 if growth else len(args) >= 2),
        "invalid_abstract_transform",
    )
    memory_profile(
        {
            k: rules.layout[k]
            for k in ("architecture_bits", "memory_rules", "byte_order")
        }
    )
    info = {}
    checked_layout(rules.layout, info)
    local = Terms(rules.layout, roots, source, cfg, info)
    commands = checked_source(root, local)
    scopes = _scopes(commands)
    inv, rel, physical, sort, attrs = _wrapper(scopes, pred, ty)
    lib = _Reducer(roots, source, cfg, rules.layout, info)
    require(
        ty in lib.context.function_sorts
        and op in lib.context.exported
        and not {inv, rel} & lib.context.names,
        "nonlocal_view",
    )
    fn, lemmas = _simulation(_laws(commands), inv, rel, op, len(args) - 1)
    require(fn in lib.context.exported, "nonlocal_transform")
    proof = {
        "rule": "abstract_transport",
        "representation": pred,
        "invariant": inv,
        "relation": rel,
        "operation": op,
        "transform": fn,
        "lemmas": lemmas,
        "predicate": physical,
        "layout": info["address_interpretation"]["generated_layout_sha256"],
        "definitions": info["definitions"],
    }
    if not growth:
        shape = transport(lib, physical, fn, len(args) - 1)
        require(
            shape["attributes"] == attrs and shape["sort"] == sort and shape["uniform"],
            "incomplete_decoder",
        )
        return {**proof, "uniform": True, "transport": shape}
    # The simulation preserves validity. Its concrete fold increases rank by
    # at most one. Applying it to a legal base for keys 0,...,n-1 produces
    # a legal representative of rank <= n. The support law gives >= n and
    # excludes *all* results of the next update, even with different shapes.
    shape = transport(lib, physical, fn, 2, allowance=1)
    require(
        shape["sort"] == sort and shape["attributes"] == attrs, "wrong_constructor_sort"
    )
    facts, index = _facts(commands, scopes, local)
    ((law1, (zero,)),) = facts[inv]
    ((law2, (empty, abstract)),) = facts[rel]
    require(
        zero == empty and _constant(empty, scopes, index) == shape["empty"],
        "inconsistent_base",
    )
    proof["lemmas"] += [law1, law2]
    provider, _ = law2.split(".")
    _support(proof, scopes, index, provider, lib, empty, shape)
    proof["folds"] = shape["folds"]
    packed = _pack(shape["width"], _WORD if frame else 0, 1)
    n = packed["count"]
    key, payload, _ = args
    values = dict.fromkeys(sorted(scalars), 0)
    values[key] = n
    require(
        n < 2**31 and key != payload and _holds(guards, values),
        "unverified_initial_values",
    )
    witness = {
        **packed,
        "predicate": pred,
        "constructor": shape["constructor"],
        "args": {ptr: _WORD, **values},
        "values": {
            data: {"initial": abstract, "operation": op, "keys": [0, n], "payload": 0}
        },
        "encoding": {"initial": shape["empty"], "operation": fn, "order": "preorder"},
        "fields": shape["fields"],
        "links": shape["links"],
        "inherited": shape["inherited"],
    }
    return {
        "rule": "capacity",
        "layout": proof.pop("layout"),
        "definitions": proof.pop("definitions"),
        "image": proof,
        "input": witness,
    }


def derive(c, rules):
    try:
        return _instance(c, rules, growth=False)
    except _MISS:
        return None


def refute(c, rules):
    try:
        return _instance(c, rules, growth=True)
    except _MISS:
        return None
