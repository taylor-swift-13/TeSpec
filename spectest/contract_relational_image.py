"""Eliminate a predicate-valued parameter by constructing a relation image.

Over a singleton state, safeExec R X means R is included in X. A witness
from R itself therefore works for *every* admissible X. Liberal safety or
a Hoare triple alone cannot provide it.

Interpret transparent positive relation terms on sequences and products.
For each step synthesize a smaller argument and a conserved payload bag.
The count of an arbitrary marked element is ghost state: no relation choice
or branch test may inspect it. Thus one run preserves every multiplicity.
"""

import itertools
import re
from collections import Counter
from dataclasses import dataclass

import z3

from . import core
from . import qcp_import as qcp
from .auto_definitions import require, split_operator, unparen
from .contract_branch import checked_branch
from .contract_dependencies import _relation, _step
from .contract_entry_facts import project
from .contract_folds import _ID, _match
from .contract_observable import _recursive
from .contract_relational_entry import _call, _compact, _scope
from .contract_rethread import _plan
from .contract_terms import Terms
from .errors import JobError
from .rocq_predicates import _application_parts as parts

_PRIMITIVES = {
    "choice",
    "return",
    "by_continue",
    "by_break",
    "Permutation",
    "repeat_break",
    "nil",
    "Lfix",
    "test'",
}


@dataclass(frozen=True)
class Seq:
    size: object
    count: object

    def __add__(self, other):
        return Seq(self.size + other.size, self.count + other.count)


def _fresh(n):
    require(1 <= n <= 5, "image_arity")
    return tuple(Seq(z3.FreshInt("length"), z3.FreshInt("count")) for _ in range(n))


def _valid(xs):
    return z3.And([z3.And(0 <= x.count, x.count <= x.size) for x in xs])


def _sum(xs):
    return sum(xs, Seq(0, 0))


def _conserve(xs, ys):
    a, b = _sum(xs), _sum(ys)
    return z3.And(a.size == b.size, a.count == b.count)


def _dot(k, xs):
    return sum(i * x.size for i, x in zip(k, xs, strict=True))


def _balance(k, xs, ys):
    left, right = ys
    delta = left.size - right.size - _dot(k, xs)
    return z3.And(0 <= delta, delta <= 1)


def _proves(goals):
    s = z3.SolverFor("QF_LIA")
    s.set(timeout=150)
    s.add(z3.Not(z3.And(goals)))
    return s.check() == z3.unsat


def _names(s):
    s = unparen(s.removeprefix("'"))
    names = [x.strip() for x in s.split(",")]
    require(
        len(names) == len(set(names))
        and all(
            re.fullmatch(_ID, x) and x != "_" and x not in _PRIMITIVES for x in names
        ),
        "invalid_pattern",
    )
    return names


def _assign(env, pat, values):
    keys = _names(pat)
    if len(keys) == 1:
        return env | {keys[0]: values}
    return env | dict(zip(keys, [(v,) for v in values], strict=True))


@dataclass(frozen=True)
class Image:
    arity: int
    rank: tuple
    balance: tuple = ()

    def apply(self, xs, path):
        require(len(xs) == len(self.rank), "ill_typed_call")
        out = _fresh(self.arity)
        facts = [_valid(out), _conserve(xs, out)]
        if self.balance:
            facts.append(_balance(self.balance, xs, out))
        return [(path + facts, out)]


def _infer(xs, arity, calls, branches):
    """Prove the summary by well-founded induction, checking rank *before*
    assuming anything about the current recursive response. Only after
    conservation succeeds can an auxiliary balance invariant be inferred.
    """

    def hyp(path, k=None):
        return z3.And(
            [
                _balance(k, *p) if k else _conserve(*p)
                for p in path
                if isinstance(p, tuple)
            ]
            + [p for p in path if not isinstance(p, tuple)]
        )

    ranks = itertools.product((0, 1), repeat=len(xs))
    rank = next(
        k
        for k in ranks
        if _proves(
            [z3.Implies(hyp(path), _dot(k, sub) < _dot(k, xs)) for path, sub in calls]
        )
    )
    require(
        branches
        and _proves(
            [
                z3.Implies(hyp(path), _conserve(xs, out))
                for path, out in branches
                if len(out) == arity
            ]
        )
        and all(len(out) == arity for _, out in branches),
        "lost_payload",
    )
    if arity == 2:
        for k in itertools.product((0, 1, -1), repeat=len(xs)):
            if _proves(
                [
                    z3.Implies(z3.And(hyp(path), hyp(path, k)), _balance(k, xs, out))
                    for path, out in branches
                ]
            ):
                return Image(arity, rank, k)
    return Image(arity, rank)


class Relations:
    """Symbolically execute one open induction step per recursive relation."""

    def __init__(self, commands):
        self.commands = commands
        self.defs = {}
        for s in commands:
            if m := re.match(rf"(?:Definition|Fixpoint) ({_ID})", s):
                name = m[1]
                self.defs[name] = None if name in self.defs else s
        require(
            not self.defs.keys() & _PRIMITIVES,
            "shadowed_relation_operator",
        )
        self.summaries = {}
        self.roles = {}
        self.orders = {}
        self.mark = z3.FreshInt("marked")
        self.fuel = 192

    def definition(self, name):
        s = self.defs[name]
        require(s and s.startswith("Definition "), "ambiguous_relation")
        title, _, body = s[len("Definition " + name) :].partition(":=")
        return title.strip(), body.strip()

    def equation(self, name, fn):
        statement = f"{name} == {fn} {name}"
        for i, s in enumerate(self.commands):
            if re.fullmatch(
                rf"(?:Lemma|Theorem) ({_ID})\s*: " + re.escape(statement), s
            ):
                require(self.commands[i + 1] == "Proof", "unproved_equation")
                end = next(
                    t
                    for t in self.commands[i + 2 :]
                    if t in ("Qed", "Admitted", "Abort", "Defined")
                )
                require(end == "Qed", "unproved_equation")
                return
        raise ValueError("unverified_fixed_point")

    def value(self, expr, env):
        s = unparen(expr)
        if s == "nil":
            return (Seq(0, 0),)
        if s in env:
            values = env[s]
            require(isinstance(values, tuple), "expected_sequence")
            return values
        if pair := split_operator(s, ","):
            a, *_ = pair
            (head,) = self.value(a, env)
            return (head, *self.value(pair[1], env))
        if app := split_operator(s, "++"):
            (a,), (b,) = [self.value(x, env) for x in app]
            return (a + b,)
        cons = split_operator(s, "::")
        require(cons, "unknown_sequence")
        h, t = cons
        (xs,) = self.value(t, env)
        require(z3.is_int(env[h]), "non_scalar_head")
        return (Seq(1, z3.If(env[h] == self.mark, 1, 0)) + xs,)

    def ordered(self, s, env):
        # An existential branch constrained by Permutation and a total order.
        m = re.fullmatch(
            rf"fun _ ({_ID}) _ => Permutation ({_ID}) \1 /\\ ({_ID}) \1", s
        )
        require(
            m
            and m[1] not in env
            and m[1] not in _PRIMITIVES
            and m[3] not in env
            and m[3] != m[1],
            "unknown_pure_relation",
        )
        rel = _relation(self.defs[m[3]])
        require(rel, "unknown_order")
        helpers = {}
        for cmd in self.defs.values():
            if cmd and (helper := _relation(cmd)) and helper.recursive:
                _step(helper, helpers)
        direction = _step(rel, helpers)
        require(direction in ("<=", ">="), "non_total_order")
        self.orders[m[3]] = direction
        (value,) = env[m[2]]
        return (value,)

    def invoke(self, name, args, path):
        title, body = self.definition(name)
        if body.startswith("Lfix "):
            op, fn = parts(body)
            fn = unparen(fn)
            require(op == "Lfix" and re.fullmatch(_ID, fn), "unknown_fixed_point")
            (xs,) = args
            return self.induct(name, fn, xs, False).apply(xs, path)
        params = core._top_level_colon(title)
        params = title if params is None else title[:params]
        fields = []
        for word in parts(params):
            fields.extend(unparen(word).split(":")[0].split())
        require(
            len(fields) == len(set(fields)) and not set(fields) & _PRIMITIVES,
            "shadowed_operator",
        )
        env = dict(zip(fields, args, strict=True)) if fields else {}
        if not fields and body.startswith("fun "):
            (value,) = args
            pat, body = body[4:].split(" => ", 1)
            env = _assign({}, pat, value)
        else:
            require(len(fields) == len(args), "wrong_signature")
        return self.run(body, env, path, None)

    def induct(self, name, fn, xs, loop):
        require(
            self.roles.setdefault(name, (fn, loop)) == (fn, loop), "ambiguous_loop_role"
        )
        if name in self.summaries:
            require(self.summaries[name], "cyclic_image")
            return self.summaries[name]
        self.summaries[name] = None
        title, body = self.definition(fn)
        if loop:
            require(title.startswith(":"), "captured_loop")
            binder = None
            arity = 1
        else:
            self.equation(name, fn)
            head, tail = core._consume_balanced(title, 0, "(", ")")
            binder = head.split(":")[0].strip()
            require(
                re.fullmatch(_ID, binder)
                and binder not in _PRIMITIVES
                and title[tail:].strip().startswith(":"),
                "extra_parameter",
            )
            target = title.rsplit("MONAD", 1)[1]
            arity = target.count("*") + 1
        require(body.startswith("fun "), "open_functional")
        pat, body = body[4:].split(" => ", 1)
        src = _fresh(len(xs))
        env = _assign({}, pat, src)
        calls = []
        rows = self.run(body, env, [_valid(src)], (binder, arity, calls))
        out = _infer(src, arity, calls, rows)
        self.summaries[name] = out
        return out

    def cases(self, text, env, path, rec):
        subject, arms = _match(text)
        seq = self.value(subject, env)
        covered = []
        answer = []
        for pattern, body in arms:
            local = dict(env)
            bound = set()
            guards = []
            eqs = []
            for pat, cell in zip(pattern.split(","), seq, strict=True):
                pat = pat.strip()
                if pat == "_":
                    continue
                if pat == "nil":
                    guards.append(cell.size == 0)
                else:
                    head, tail = pat.split(" :: ")
                    require(
                        all(re.fullmatch(_ID, k) for k in (head, tail)),
                        "bad_constructor",
                    )
                    h = z3.FreshInt("head")
                    (t,) = _fresh(1)
                    for key in (head, tail):
                        if key != "_":
                            require(
                                key not in _PRIMITIVES and key not in bound,
                                "invalid_pattern",
                            )
                            bound.add(key)
                    local.update(
                        {k: v for k, v in ((head, h), (tail, (t,))) if k != "_"}
                    )
                    guards.append(cell.size > 0)
                    eqs.extend(
                        [
                            _valid([t]),
                            t.size + 1 == cell.size,
                            t.count + z3.If(h == self.mark, 1, 0) == cell.count,
                        ]
                    )
            selected = z3.And(guards)
            branch = [*path, selected, z3.Not(z3.Or(covered)), *eqs]
            answer += self.run(body, local, branch, rec)
            covered.append(selected)
        require(
            _proves([z3.Implies(_valid(seq), z3.Or(covered))]), "missing_constructor"
        )
        return answer

    def choice(self, arms, env, path, rec):
        left, right = map(unparen, arms)
        if not left.startswith("test' "):
            # Choosing one unconditionally productive arm is sufficient.
            return self.run(left, env, path, rec)
        guards = []
        out = []
        for arm in (left, right):
            guard, body = split_operator(arm, ";;")
            op, term = parts(guard)
            x, cmp, y = unparen(term).split()
            require(
                op == "test'"
                and cmp == "<="
                and all(z3.is_int(env[v]) for v in (x, y)),
                "unknown_choice",
            )
            pred = env[x] <= env[y]
            guards.append(pred)
            out += self.run(body, env, path + [pred], rec)
        require(_proves([z3.Or(guards)]), "partial_choice")
        return out

    def run(self, s, env, path, rec):
        self.fuel -= 1
        require(self.fuel >= 0, "image_budget")
        s = unparen(s)
        loop_tail = rec is not None and rec[0] is None
        if s.startswith("match "):
            return self.cases(s, env, path, rec)
        if s.startswith("fun "):
            require(not loop_tail, "missing_loop_control")
            return [(path, self.ordered(s, env))]
        if pair := split_operator(s, ";;"):
            lhs, rhs = pair
            pat, action = split_operator(lhs, "<-")
            out = []
            # repeat_break examines the final result of the step. A control
            # constructor inside a bound action is just data at this point.
            for g, ys in self.run(action, env, path, None if loop_tail else rec):
                out += self.run(rhs, _assign(env, pat, ys), g, rec)
            return out
        fn, *args = parts(s)
        require(fn not in env, "shadowed_function")
        if fn == "choice":
            return self.choice(args, env, path, rec)
        require(not loop_tail or fn == "return", "missing_loop_control")
        if fn == "repeat_break":
            helper, actual = args
            require(
                re.fullmatch(_ID, helper)
                and helper not in env
                and (rec is None or helper != rec[0]),
                "shadowed_loop",
            )
            xs = self.value(actual, env)
            return self.induct(helper, helper, xs, True).apply(xs, path)
        if fn == "return":
            (v,) = args
            if loop_tail:
                tag, arg = parts(unparen(v))
                require(tag in ("by_break", "by_continue"), "open_loop")
                if tag == "by_continue":
                    return self.recur(self.value(arg, env), path, rec)
                v = arg
            return [(path, self.value(v, env))]
        args = [self.value(x, env) for x in args]
        if rec and fn == rec[0]:
            (xs,) = args
            return self.recur(xs, path, rec)
        return self.invoke(fn, args, path)

    @staticmethod
    def recur(xs, path, rec):
        _, width, calls = rec
        calls.append((path, xs))
        out = _fresh(width)
        return [(path + [_valid(out), (xs, out)], out)]

    def prove(self, name, n, width):
        xs = _fresh(n)
        rows = self.invoke(name, [(x,) for x in xs], [_valid(xs)])
        _infer(xs, width, [], rows)
        return {
            "ranks": {fn: list(v.rank) for fn, v in self.summaries.items()},
            "balances": {
                fn: list(v.balance) for fn, v in self.summaries.items() if v.balance
            },
            "ordered": self.orders,
        }


def _interface(c, rules, pre, post):
    from .contract_query import _checked_symbol, _validate_names

    _validate_names(c)
    entry = c["require"][0]
    final = c["ensure"][0]
    ret = c["result"]
    require(
        not c["type_parameters"]
        and not c.get("globals")
        and rules.layout["architecture_bits"] == 32
        and c["heap_mode"] == "exact",
        "unsupported_scope",
    )
    require((ret is None) == (c["return_type"] == "void"), "unknown_return")
    if ret:
        require(
            c["return_layout"]["kind"] == "pointer"
            and c["return_binder"]["symbol"] == ret
            and c["return_binder"]["type"] == "Z",
            "invalid_root_result",
        )
    names = [
        _checked_symbol(d["symbol"])
        for d in c["args"] + c["with"] + entry["exists"] + final["exists"]
    ]
    if ret:
        names.append(_checked_symbol(ret))
    require(
        len(names) == len(set(names))
        and not set(names)
        & {"safeExec", "return", "ATrue", "nil", "unit", "list", "Z", "store"},
        "name_capture",
    )
    require(
        not (set(post.names) | {ret}) & set(re.findall(_ID, entry["text"])),
        "name_capture",
    )
    (guard,) = [s for s in pre.facts if s.startswith("safeExec{")]
    (exit_,) = post.facts
    op, (state, result), (initial, action, prop) = _call(guard)
    end, types, (start, returned, other) = _call(exit_)
    cmd, output, (value,) = _call(returned)
    require(
        op == end == "safeExec"
        and cmd == "return"
        and state == "unit"
        and _compact(initial) == _compact(start) == "ATrue{unit}"
        and prop == other
        and output == types == [state, result],
        "different_transformer",
    )
    decls = {d["symbol"]: _compact(d["type"]) for d in c["with"]}
    require(
        decls.pop(prop) == f"({result}->(unit->Prop))"
        and set(decls.values()) == {"list(Z)"},
        "unknown_postcondition",
    )
    name, actual = qcp.call(action)
    require(
        name not in names and set(actual) <= decls.keys() | {"nil{Z}"}, "unfixed_input"
    )
    return name, list(actual), prop, result, value, set(names)


def _outcome(result, value, definitions, names):
    if result == "list(Z)":
        return [value]
    require(result == "(list(Z)*list(Z))", "open_result")
    op, args = qcp.call(value)
    require(op not in names, "shadowed_product")
    title, body = definitions.definition(op)
    m = re.fullmatch(rf"\(({_ID})\s+({_ID})\s*:\s*list Z\)\s*:\s*(.+)", title)
    require(
        m and m[1] != m[2] and _compact(body) == f"({m[1]},{m[2]})" and len(args) == 2,
        "not_product",
    )
    return args


def _storage(c, rules, pre, post, inputs, outputs, names):
    # The program's arguments must be determined by visible roots, including
    # pointers read from stored lvalues. Every output root is independently
    # selectable. Reserve those lvalues at their old addresses.
    entry = c["require"][0]
    lo, hi = pre.match.span("pure")
    sliced = dict(
        c, require=[dict(entry, text=entry["text"][:lo] + entry["text"][hi:])]
    )
    modules = project(sliced, rules)
    lib = Terms(rules.layout, modules, *rules.context[1:3], {}).library()
    args = {
        d["symbol"]
        for d in c["args"]
        if d["layout"]["kind"] == "pointer" and d["type"] == "Z"
    }
    require(all(d["type"] == "Z" for d in entry["exists"]), "unobservable_attribute")
    roots = set(pre.names)
    heads = {d["symbol"] for d in c["ensure"][0]["exists"] if d["type"] == "Z"}
    data = {
        d["symbol"]
        for d in c["ensure"][0]["exists"]
        if _compact(d["type"]) == "list(Z)"
    }
    require(
        heads | data == set(post.names) and Counter(outputs) == Counter(data),
        "missing_component",
    )
    (name,) = {
        op for branch in (pre, post) for _, op, _ in branch.calls() if op != "store"
    }
    require(name not in names and name in lib.visible, "unverified_spatial_signature")
    plan = _plan(lib, name)
    slot = plan.parameter
    require(slot in (0, 1) and plan.outputs == (1 - slot,), "ambiguous_resource")

    def decompose(branch, local):
        cells, columns = [], []
        for _, op, a in branch.calls():
            if op == "store":
                addr, target, ty = a
                require(
                    addr in args and target in local and ty == "PTR",
                    "unverified_lvalue",
                )
                cells.append((addr, target))
            else:
                require(
                    len(a) == 2 and a[1 - slot] in local | args | {c["result"]},
                    "unknown_root",
                )
                columns.append((a[1 - slot], a[slot]))
        require(Counter(t for _, t in cells) == Counter(local), "ambiguous_link")
        return [addr for addr, _ in cells], columns

    before, xs = decompose(pre, roots)
    after, ys = decompose(post, heads)
    require(Counter(before) == Counter(after), "changed_frame")
    targets = heads | ({c["result"]} if c["result"] else set())
    require(
        Counter(r for r, _ in ys) == Counter(targets)
        and Counter(v for _, v in ys) == Counter(outputs),
        "fixed_target",
    )
    require(
        all(r in roots | args for r, _ in xs)
        and Counter(x for x in inputs if x != "nil{Z}")
        == Counter(v for _, v in xs if v != "nil{Z}"),
        "unbalanced_domain",
    )
    for _, op, terms in pre.calls():
        if op == name:
            require(_recursive(lib, name, set(), terms) == slot, "unobservable_input")
    return {
        "predicate": name,
        "payload": plan.payload,
        "fields": [list(f) for f in plan.fields],
        "frame": before,
    }


def _derive(c, rules):
    (a,), (b,) = c["require"], c["ensure"]
    pre, post = checked_branch(a), checked_branch(b)
    require(any(f.startswith("safeExec{unit,") for f in pre.facts), "not_relational")
    rules = Terms(rules.layout, *rules.context[:3], {})
    name, inputs, prop, result, value, names = _interface(c, rules, pre, post)
    commands, hashes = _scope(rules, True)
    engine = Relations(commands)
    outputs = _outcome(result, value, engine, names)
    storage = _storage(c, rules, pre, post, inputs, outputs, names)
    summary = engine.prove(name, len(inputs), len(outputs))
    return {
        "rule": "predicate_image",
        "uniform": True,
        "relation": name,
        "inputs": inputs,
        "outputs": outputs,
        "postcondition": prop,
        "storage": storage,
        "induction": summary,
        "definitions": hashes,
    }


def derive(c, rules):
    """Prove one physical outcome, uniformly over all post-predicates."""
    try:
        return _derive(c, rules)
    except (
        KeyError,
        IndexError,
        ValueError,
        TypeError,
        StopIteration,
        OSError,
        RecursionError,
        JobError,
        z3.Z3Exception,
    ):
        return None
