"""Construct a checked, partial ground instance of an entry over products.

A finite set of value templates is a search strategy only. Every retained
candidate satisfies all of the pure assertions. The caller must still prove
the resulting spatial formula satisfiable, including the original binding.
"""

import itertools
import re
from collections import defaultdict
from dataclasses import replace
from functools import lru_cache

from . import contract_products as p
from .auto_definitions import ID, require, unparen
from .contract_branch import checked_branch
from .core import BindCase
from .heap_encoding import Expressions, Unsupported


def _notations(commands, selectors):
    """Read projection notations in one imported namespace, without running tactics."""
    dispatch = {}
    fields = {}
    for cmd in commands:
        if m := re.fullmatch(
            rf"Ltac ({ID}) ({ID}) := match type of \2 with (.+) end", cmd
        ):
            table = {}
            for arm in m[3].split("| "):
                if not arm:
                    continue
                part = re.fullmatch(rf"({ID}) => exact \(({ID}) {m[2]}\)", arm.strip())
                if (
                    not part
                    or part[2] not in selectors
                    or selectors[part[2]][0] != part[1]
                ):
                    break
                p._unique(table, part[1], part[2])
            else:
                p._unique(dispatch, m[1], table)
        elif m := re.fullmatch(
            rf"""Notation "({ID}) '\.\(({ID})\)'" := \(({ID}) \1\) \(at level 1\)""",
            cmd,
        ):
            if m[3] in selectors:
                p._unique(fields, m[2], {selectors[m[3]][0]: m[3]})
        elif (
            m := re.fullmatch(
                rf"""Notation "({ID}) '\.\(({ID})\)'" := \(ltac:\(({ID}) \1\)\) \(at level 1, only parsing\)""",
                cmd,
            )
        ) and m[3] in dispatch:
            p._unique(fields, m[2], dispatch[m[3]])
    return fields


@lru_cache(maxsize=4)
def _catalog(sources, selectors):
    # Key the cache on the checked contents rather than path or mtime.
    result = Ground()
    result.selectors = dict(selectors)
    result.providers = dict(sources)
    result.index()
    return result


class Ground(p.Products):
    def imports(self):
        tree = _catalog(
            tuple(sorted((name, tuple(cmds)) for name, cmds in self.providers.items())),
            tuple(sorted(self.selectors.items())),
        )
        self.projections = tree.projections
        self.unsafe_arithmetic.update(tree.unsafe_arithmetic)
        for name, body in tree.functions.items():
            self.functions.setdefault(name, body)

    def index(self):
        """Retain unique exported names and each definition's own field syntax."""
        claims = defaultdict(list)
        namespaces = defaultdict(list)
        self.projections = {}
        for path, commands in sorted(self.providers.items()):
            for j, cmd in enumerate(commands):
                if m := re.fullmatch(rf"Module ({ID})", cmd):
                    end = next(
                        (
                            k
                            for k in range(j + 1, len(commands))
                            if commands[k] == "End " + m[1]
                        ),
                        None,
                    )
                    if end:
                        namespaces[m[1]].append(commands[j + 1 : end])
            for cmd in p._visible(commands):
                if m := re.match(
                    rf"(?:Definition|Fixpoint|Axiom|Lemma|Parameter) ({ID})", cmd
                ):
                    claims[m[1]].append(path)
        for path, commands in sorted(self.providers.items()):
            scope = path + "."
            for cmd in p._visible(commands):
                if m := re.fullmatch(rf"Import ({ID})", cmd):
                    blocks = namespaces[m[1]]
                    if len(blocks) == 1:
                        for label, fields in _notations(
                            blocks[0], self.selectors
                        ).items():
                            p._unique(self.projections, scope + label, fields)
            # Interpret only bodies from the digest-checked imported
            # environment. Unresolved calls within them keep this scope.
            visible = [
                cmd
                for cmd in p._visible(commands)
                if " Scope " in cmd or p._DEF.fullmatch(cmd)
            ]
            self.declare(visible, scope)
            for cmd in visible:
                if (
                    (m := p._DEF.fullmatch(cmd))
                    and claims[m[1]] == [path]
                    and m[1] not in self.functions
                    and m[1] not in self.selectors
                    and scope + m[1] not in self.unsafe_arithmetic
                ):
                    self.functions[m[1]] = self.functions[scope + m[1]]

    def eval(self, text, env, scope=""):
        t = unparen(text.strip())
        if m := re.fullmatch(rf"({ID})\.\(({ID})\)", t):
            row = env[m[1]]
            require(isinstance(row, p.Product), "unknown_record_projection")
            return self.apply(self.projections[scope + m[2]][row.sort], [row])
        if m := re.fullmatch(
            rf"Forall \(fun \(({ID})\s*:\s*({ID})\) => (.+)\) ({ID})", t
        ):
            data = p._list(env[m[4]])
            sort = self.aliases.get(m[2], m[2])
            require(
                all(isinstance(x, p.Product) and x.sort == sort for x in data),
                "unverified_forall_sort",
            )
            t = f"Forall (fun {m[1]} => {m[3]}) {m[4]}"
        if m := re.fullmatch(rf"exists ((?:{ID} )+{ID}), (.+)", t):
            names = m[1].split()
            require(
                len(set(names)) == len(names) <= 3
                and not set(names) & (env.keys() | p._PRIMITIVES)
                and all(re.search(rf"\b{n} < Zlength {ID}\b", m[2]) for n in names),
                "unbounded_product_witness",
            )
            for values in itertools.product(range(8), repeat=len(names)):
                if (
                    self.eval(m[2], env | dict(zip(names, values, strict=True)), scope)
                    is True
                ):
                    return True
            raise Unsupported("no_ground_witness")
        return super().eval(t, env, scope)

    def universal(self, text, env, scope):
        """Erase a lookup default only if every evaluated read proves its index."""
        if m := re.fullmatch(rf"forall ((?:{ID} )*{ID}) ({ID}), (.+)", text):
            names, unused, body = m.groups()
            rest = re.sub(rf"\(Znth {ID} {ID} {unused}\)", "", body)
            if rest != body and unused not in re.findall(ID, rest):
                require(
                    unused not in set(names.split()) | env.keys() | p._PRIMITIVES,
                    "captured_default",
                )
                # A sentinel is never inspected. Products.apply rejects
                # any out-of-bounds access before returning an element.
                env = env | {unused: object()}
                text = f"forall {names}, {body}"
        return super().universal(text, env, scope)


def _permission(lib, row):
    """Check that the uninitialized representation erases only field contents."""
    store, fn, stride, body = row
    (decl,) = [m for c in body if (m := p._DEF.fullmatch(c)) and m[1] == "undefstoreA"]
    base, index = p._args(decl[2])
    call = re.fullmatch(rf"({ID}) \({base} \+ {index} \* {stride}\)", decl[4])
    require(
        call
        and decl[3] == "Assertion"
        and call[1] not in {base, index}
        and stride not in {base, index}
        and not any(
            re.match(rf"(?:Definition|Fixpoint|Axiom|Parameter|Lemma) {call[1]}\b", cmd)
            for cmd in body
        ),
        "unverified_undef_store",
    )
    params, ty, expr, scope = lib.functions[call[1]]
    (addr,) = p._args(params)
    require(not scope and ty == "Assertion", "unverified_undef_store")
    groups, _, cells, _ = lib.functions[fn]
    p0, _ = p._args(groups)
    erased = [
        cell.partition(" |-> ")[0].replace(f"(({p0})", f"(({addr})") + " |->_)"
        for cell in cells.split(" ** ")
    ]
    require(expr == " ** ".join(erased), "unverified_undef_layout")
    return store


def _entry(lib, item, env):
    """Open records at checked offsets and instantiate the ordinary array atoms."""
    part = checked_branch(item)
    keep = []
    extra = []
    for text, name, args in part.calls():
        family, _, op = name.partition(".")
        if family in lib.rows and op in ("undef_full", "undef_seg"):
            require(len(args) == (2 if op == "undef_full" else 3), "wrong_undef_arity")
            base = args[0]
            require(
                re.fullmatch(ID, base) and base not in env, "unresolved_product_address"
            )
            store = _permission(lib, lib.rows[family])
            lo = 0 if op == "undef_full" else p._integer(p._term(lib, args[1], env))
            hi = p._integer(p._term(lib, args[-1], env))
            require(0 <= hi - lo <= 128, "product_length_budget")
            for i in range(lo, hi):
                for delta, _, ty in store.fields:
                    extra.append(
                        f"has_permission((({base}) + ({i * store.stride + delta})), {ty})"
                    )
        elif any(row[1] == name for row in lib.rows.values()):
            base, value = args
            require(
                re.fullmatch(ID, base) and base not in env, "unresolved_product_address"
            )
            row = p._term(lib, value, env)
            (store,) = {s for s, fn, _, _ in lib.rows.values() if fn == name}
            require(
                isinstance(row, p.Product) and row.sort == store.sort,
                "wrong_record_element",
            )
            for delta, field, ty in store.fields:
                extra.append(
                    f"store((({base}) + ({delta})), {row.children[field]}, {ty})"
                )
        else:
            keep.append(text)
    lo, hi = part.match.span("spatial")
    data = item["text"]
    inp = dict(item, text=data[:lo] + "; ".join(keep) + data[hi:])
    entry = p._specialize(lib, inp, env, None)
    require(entry != p._BOTTOM, "refuted_product_guard")
    return [*checked_branch(entry).atoms, *extra]


def lower(contract, rules, case=None):
    """Produce one entry candidate with fixed values and symbolic addresses."""
    case = case or BindCase("entry", {}, {}, {}, None)
    info = {}
    try:
        lib = p._setup(
            contract, case, *rules.context[:3], rules.layout, info, factory=Ground
        )
        lib.imports()
        require(
            not {
                d["symbol"]
                for d in contract["args"]
                + contract["with"]
                + contract.get("globals", [])
            }
            & lib.functions.keys(),
            "shadowed_product_operator",
        )
        require(
            not contract["result"]
            and not checked_branch(contract["ensure"][0]).facts
            and not checked_branch(contract["ensure"][0]).atoms,
            "entry_only",
        )
        nums = [
            d | {"layout": {"kind": "basic"}}
            for d in contract["with"]
            if d["type"] == "Z"
        ]
        fixed = {
            d["name"]: case.values[d["name"]] for d in nums if d["name"] in case.values
        }
        require(
            not {d["name"] for d in nums} & {d["name"] for d in contract["args"]},
            "ambiguous_scalar",
        )
        seed = {**contract, "args": contract["args"] + nums}
        args, env = p._scalars(seed, replace(case, arguments=case.arguments | fixed))
        values, lengths = p._values(
            lib,
            contract,
            replace(
                case, values=case.values | {d["name"]: args[d["name"]] for d in nums}
            ),
            env,
        )
        cells = _entry(lib, contract["require"][0], env)
        scalar = {
            d["name"]: env[d["symbol"]] for d in contract["args"] if d["symbol"] in env
        }
        facts = [
            f"{d['symbol']} == {scalar[d['name']]}"
            for d in contract["args"]
            if d["name"] in scalar
        ]
        entry = {
            "exists": [],
            "text": "PROP["
            + "; ".join(facts)
            + "]\nLOCAL[]\nSEP["
            + "; ".join(cells)
            + "]\n",
        }
        return contract | {"require": [entry], "with": []}, {
            "rule": "product",
            "args": scalar,
            "values": values,
            "lengths": lengths,
            "definitions": info["definitions"],
            "reductions": sorted(lib.used),
        }
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RecursionError,
        OverflowError,
        StopIteration,
    ) as exc:
        raise Unsupported("product_entry:" + str(exc)) from exc


def _covers_outputs(instances):
    """A cover over independent integer observations implies the original one.

    Abstract only after instantiating every output. Equal products share
    one observation across all branches. A model of this relaxation may
    be spurious, so only unsatisfiability discharges the query.
    """
    import time
    import z3

    started = time.monotonic()
    uncovered = z3.simplify(z3.Not(z3.Or(instances)))
    products = []
    pending, seen = [uncovered], set()
    while pending:
        t = pending.pop()
        if t.get_id() in seen:
            continue
        seen.add(t.get_id())
        if (
            z3.is_int(t)
            and z3.is_mul(t)
            and sum(not z3.is_int_value(x) for x in t.children()) > 1
        ):
            products.append((t, z3.FreshInt("product")))
        else:
            pending.extend(t.children())
    if products:
        abstract = z3.Solver()
        abstract.set(timeout=20)
        abstract.add(z3.substitute(uncovered, *products))
        if abstract.check() == z3.unsat:
            return True
    solver = z3.Solver()
    solver.set(timeout=max(1, 150 - int(1000 * (time.monotonic() - started))))
    solver.add(uncovered)
    return solver.check() == z3.unsat


def outcome(contract, rules, pre, post):
    """Check a finite set of representable result terms covers an entire relation.

    All non-result arguments are independent symbolic values of their
    declared sorts. Thus the test covers every tuple admitted at entry,
    including values computed by opaque functions. A failed check cannot
    exclude any outcome.
    """
    import z3

    from .contract_order import _Comparison, _relation
    from .contract_query import _range

    result = contract["result"]
    if (
        not result
        or pre.names
        or post.names
        or post.atoms
        or not rules.context[0]
        or rules.layout.get("architecture_bits") != 32
        or contract["return_layout"]["kind"] != "basic"
        or not contract.get("return_binder")
        or contract["return_binder"]["symbol"] != result
        or contract["return_binder"]["type"] != "Z"
    ):
        return None
    try:
        limits = []
        calls = []
        for f in post.facts:
            if f in pre.facts and result not in re.findall(ID, f):
                continue
            if re.fullmatch(rf"(?:{result}\s*[<>=!]+.+|.+[<>=!]+\s*{result})", f):
                limits.append(f)
            else:
                calls.append(p.qcp.call(f))
        ((fn, args),) = calls
        require(
            args.count(result) == 1
            and sum(re.findall(ID, arg).count(result) for arg in args) == 1,
            "nonlinear_result",
        )
        shared = {
            d["symbol"]
            for d in contract["args"] + contract["with"] + contract.get("globals", [])
        }
        require(
            fn not in shared | {result} and result not in shared, "captured_relation"
        )
        lib = p._load(
            contract, *rules.context[:3], rules.layout, rules.context[-1], relation=fn
        )
        names, types, kind, body = _relation(lib, fn)
        pos = args.index(result)
        require(
            len(args) == len(names) and types[pos] == "Z" and kind == "Prop",
            "unsupported_result_relation",
        )
        compiler = _Comparison(lib)
        env = {name: compiler.symbol(ty) for name, ty in zip(names, types, strict=True)}
        ret = env[names[pos]]
        formula = compiler.term(body, env)
        require(z3.is_bool(formula), "non_propositional_result_relation")
        bounds = [_range(ret, contract["return_layout"], 32)]
        for fact in limits:
            parser = Expressions()
            guard = parser.parse(fact, {result: ret})
            require(
                z3.is_bool(guard)
                and not parser.variables
                and re.fullmatch(r"[\w +()!<>=*\-]+", fact),
                "open_output_guard",
            )
            bounds.append(guard)
        candidates = sorted(set(map(int, re.findall(r"(?<![\w.])-?\d+\b", body))) | {0})
        require(len(candidates) <= 16, "result_search_budget")
        values = [
            v
            for v in candidates
            if z3.is_true(
                z3.simplify(z3.substitute(z3.And(*bounds), (ret, z3.IntVal(v))))
            )
        ]
        require(values, "unrepresentable_outputs")
        if _covers_outputs(
            [z3.substitute(formula, (ret, z3.IntVal(v))) for v in values]
        ):
            return {
                "rule": "finite_selector",
                "relation": fn,
                "results": values,
                "definitions": dict(rules.context[-1]["definitions"]),
            }
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RecursionError,
        OverflowError,
        OSError,
        z3.Z3Exception,
    ):
        return None
    return None
