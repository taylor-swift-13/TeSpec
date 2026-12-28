"""Attainable images of list-state actions, abstracted by origin and length.

Every element is drawn from the same carrier supplied by the visible input.
The abstract operations never inspect elements. An iterated command may use
data-dependent tests provided that every test has a covered alternative.
"""

import re

import z3

from . import core, qcp_import
from .auto_definitions import ID, require, split_operator, unparen
from .contract_entry_facts import checked_source
from .contract_extended_cover import _each
from .contract_folds import _ID, _match, _parts
from .contract_order import _entailed, _relation
from .contract_relational_entry import _call, _compact, _initial, _scope

_ELEMENT = object()
_UNIT = object()
_PRIMITIVES = {
    "rev",
    "removelast",
    "nil",
    "list",
    "cons",
    "tt",
    "id",
    "update'",
    "get'",
    "ret",
    "repeat_break",
    "assume",
    "by_continue",
    "by_break",
    "choice",
}


def _programs(rules, owner):
    """Use the actual qualified import, including its direct siblings."""
    (commands,) = [
        cmd
        for m in rules.context[0]
        if not m.startswith("Coq.")
        and (cmd := checked_source(m, rules))
        and any(s.startswith(f"Definition {owner} ") for s in cmd)
    ]

    def imports(cmd):
        return {
            m
            for s in cmd
            if s.startswith(("From ", "Require "))
            for m in core._coq_required_modules(s + ".")
        }

    (root,) = [
        s.split(" := ", 1)[1] for s in commands if s.startswith(f"Definition {owner} ")
    ]
    qualified, fn = root.split(".")
    origin = None
    (source,) = [s for s in imports(commands) if s.endswith("." + qualified)]
    body = checked_source(source, rules)
    scope = source.rsplit(".", 1)[0] + "."
    table = {}
    for module in sorted({source} | {m for m in imports(body) if m.startswith(scope)}):
        for cmd in checked_source(module, rules):
            m = re.match(rf"(Definition|Fixpoint) ({_ID})(?![\w'])", cmd)
            if m:
                name = m[2]
                require(name not in _PRIMITIVES, "shadowed_action")
                table[name] = cmd if name not in table else None
            if module == source and cmd.startswith(f"Definition {fn} "):
                origin = cmd
    require(origin and table[fn] == origin, "unresolved_action")
    return fn, table


def _bind(names, values):
    require(
        len(set(names)) == len(names) and not set(names) & _PRIMITIVES,
        "ambiguous_binding",
    )
    return dict(zip(names, values, strict=True))


class Effects:
    def __init__(self, definitions):
        self.defs = definitions
        self.cost = 0
        self.uses = set()

    def open(self, fn, args):
        self.cost += 1
        require(
            self.cost <= 96 and fn in self.defs and self.defs[fn],
            "unknown_state_effect",
        )
        cmd = self.defs[fn]
        self.uses.add(fn)
        header, body = cmd.split(" := ", 1)
        m = re.fullmatch(rf"Definition {fn}\s*((?:\([^()]*\)\s*)+):\s*.+", header)
        require(m, "unsupported_state_definition")
        names = [
            n
            for group in re.findall(r"\(([^()]+)\)", m[1])
            for n in group.split(":")[0].split()
        ]
        require(not set(names) & self.defs.keys(), "shadowed_action")
        return body, _bind(names, args)

    def value(self, text, env, facts):
        t = unparen(text)
        require(t != "_", "wildcard_value")
        if t in env:
            return env[t]
        if t == "tt":
            return _UNIT
        if t in ("[]", "nil"):
            return z3.IntVal(0)
        if t.startswith("match "):
            arg, branches = _match(t)
            size = self.value(arg, env, facts)
            require(
                [p for p, _ in branches] == ["[]", "[_]", "_"]
                and _entailed(z3.Implies(z3.And(facts), size >= 2)),
                "open_list_case",
            )
            return self.value(branches[-1][1], env, facts)
        for op in (" ++ ", " :: "):
            pair = split_operator(t, op)
            if pair:
                a, b = (self.value(x, env, facts) for x in pair)
                if op == " :: ":
                    require(a is _ELEMENT, "unknown_origin")
                    return 1 + b
                return a + b
        f, *args = _parts(t)
        vals = [self.value(x, env, facts) for x in args]
        if f in ("rev", "removelast"):
            (n,) = vals
            return n if f == "rev" else z3.If(n > 0, n - 1, 0)
        body, ctx = self.open(f, vals)
        return self.value(body, ctx, facts)

    def _loop(self, action, ctx, initial, facts):
        # Prove a total break/continue relation. Every continuation
        # descends and retains at least one element on nonempty input.
        fn = unparen(action).removeprefix("fun _ => ")
        require(action == f"(fun _ => {fn})", "open_loop_body")
        f, *names = _parts(fn)
        text, env = self.open(f, [ctx[x] for x in names])
        first, match = split_operator(text, " ;; ")
        subject, arms = _match(match)
        require(
            first == f"{subject} <- get' id"
            and subject not in env
            and subject not in _PRIMITIVES,
            "not_state_read",
        )
        (shape, action), (fallback, end) = arms
        *heads, tail = shape.split(" :: ")
        require(
            heads
            and not set(heads + [tail]) & (self.defs.keys() | {"_"})
            and all(re.fullmatch(_ID, x) for x in [*heads, tail, subject])
            and fallback == "_"
            and end == "ret (by_break tt)",
            "missing_break",
        )
        n = z3.FreshInt("loop_size")
        k = len(heads)
        scope = _bind([*heads, tail, subject], [_ELEMENT] * k + [n - k, n])
        require(not scope.keys() & env.keys(), "loop_capture")
        choice, *paths = _parts(action)
        require(choice == "choice" and len(paths) == 2, "partial_choice")
        tests = []
        for path in paths:
            guard, arm = split_operator(unparen(path), " ;; ")
            require(guard.startswith("assume!! "), "unknown_test")
            tests.append(unparen(guard[9:]))
            if arm == "ret (by_break tt)":
                continue
            update, cont = split_operator(arm, " ;; ")
            require(cont == "ret (by_continue tt)", "uncovered_step")
            value = self.write(update, env | scope, [n >= k])
            require(
                _entailed(z3.Implies(n >= k, z3.And(1 <= value, value < n))),
                "unproved_descent",
            )
        require(
            any(b == "~ " + a for a, b in (tests, tests[::-1]))
            and all(re.fullmatch(r"~?[\w' ]+", s) for s in tests),
            "guards_not_complementary",
        )
        after = z3.FreshInt("after_loop")
        facts.extend([after >= z3.If(initial > 0, 1, 0), after <= initial])
        return _UNIT, after

    def write(self, text, env, facts):
        m = re.fullmatch(r"update' \(fun _ => (.+)\)", text)
        require(m, "unknown_write")
        value = m[1]
        out = self.value(value, env, facts)
        require(z3.is_int(out), "untyped_state")
        return out

    def _iterate(self, op, step, length, initial, facts):
        # Recognize the structural iterator by its two defining equations.
        decl = self.defs[op]
        (_, body) = decl.split(" := ", 1)
        params = re.findall(r"\((\w+)\s*:", decl.partition(" := ")[0])
        fn, xs, acc = params
        subject, branches = _match(body)
        (nil, base), (pat, case) = branches
        x, rest = pat.split(" :: ")
        tmp, next_ = case.split(" <- ")
        require(
            subject == xs
            and nil in ("[]", "nil")
            and base == f"ret {acc}"
            and next_ == f"{fn} {x} {acc} ;; {op} {fn} {rest} {tmp}"
            and all(re.fullmatch(_ID, v) for v in (fn, xs, acc, tmp, x, rest))
            and not {fn, xs, acc, tmp, x, rest} & (_PRIMITIVES | {"_"})
            and decl.startswith("Fixpoint ")
            and len({op, fn, xs, acc, tmp, x, rest}) == 7,
            "unknown_iterator",
        )
        self.uses.add(op)
        size = z3.FreshInt("before_step")
        guards = [size >= 0]
        term, scope = self.open(step, [_ELEMENT, _UNIT])
        answer, effect = self.run(term, scope, size, guards)
        require(
            answer is _UNIT
            and _entailed(
                z3.Implies(
                    z3.And(guards),
                    z3.And(effect <= size + 1, effect >= z3.If(size > 0, 2, 1)),
                )
            ),
            "open_iteration_effect",
        )
        total = initial + length
        after = z3.FreshInt("after_steps")
        facts.extend([after >= z3.If(total >= 2, 2, total), after <= total])
        return _UNIT, after

    def run(self, text, env, state, facts):
        t = unparen(text)
        pair = split_operator(t, " ;; ")
        if pair:
            left, right = pair
            binding = split_operator(left, " <- ")
            result, mid = self.run(binding[1] if binding else left, env, state, facts)
            if binding:
                key = binding[0]
                require(
                    re.fullmatch(_ID, key) and key not in env and key not in self.defs,
                    "bind_capture",
                )
                env = env | _bind([key], [result])
            return self.run(right, env, mid, facts)
        op, *args = _parts(t)
        if t == "get' id":
            return state, state
        if op == "update'":
            return _UNIT, self.write(t, env, facts)
        if op == "ret":
            (value,) = args
            return self.value(value, env, facts), state
        if op == "repeat_break":
            fn, init = args
            require(init == "tt", "loop_argument")
            return self._loop(fn, env, state, facts)
        require(self.defs[op], "ambiguous_definition")
        if self.defs[op].startswith("Fixpoint "):
            step, seq, init = args
            require(init == "tt" and step not in env, "open_iteration")
            return self._iterate(op, step, self.value(seq, env, facts), state, facts)
        body, scope = self.open(op, [self.value(x, env, facts) for x in args])
        return self.run(body, scope, state, facts)


def derive(arm, lib, remaining, sort, head, xs, out):
    rules = arm.rules
    commands, hashes = _scope(rules, True)
    rules.context[-1]["definitions"].update(hashes)
    (start,) = [s for s in arm.pre.facts if s.startswith("safeExec{")]
    (end,) = [s for s in remaining if s.startswith("safeExec{")]
    _, (state, unit), (init, action, x) = _call(start)
    _, types, (observed, answer, y) = _call(end)
    eq, (ty,), (seq,) = _call(observed)
    name, actual = qcp_import.call(action)
    names = arm.shared | {arm.result}
    decls = {v["symbol"]: _compact(v["type"]) for v in arm.contract["with"]}
    require(
        x == y
        and decls[x] == f"(unit->({state}->Prop))"
        and eq == "equiv"
        and ty == state == f"list({sort})"
        and unit == "unit"
        and types == [state, unit]
        and _compact(answer) == f"return{{{state},unit}}(tt)"
        and seq in (out, f"rev{{{sort}}}({out})")
        and not names & {"safeExec", "equiv", "return", "tt", name},
        "ambiguous_state_action",
    )
    require(init.startswith("equiv{"), "nonunique_initial_state")
    _initial(init, state, commands)
    args = {xs: arm.lengths[xs]}
    if head:
        args[head] = _ELEMENT
    require(set(actual) == args.keys(), "unknown_origin")
    op, defs = _programs(rules, name)
    engine = Effects(defs)
    body, env = engine.open(op, [args[v] for v in actual])
    guards = list(arm.guards)
    answer, size = engine.run(body, env, z3.IntVal(0), guards)
    # The caller checks the inferred length against the declared capacity
    # and return type, jointly with every remaining exit obligation.
    require(answer is _UNIT and z3.is_int(size), "unknown_state_bound")
    remaining.remove(end)
    # An element-wise premise is inherited by every list of carrier elements.
    for f in list(remaining):
        if re.fullmatch(rf"{ID}\(rev\{{{sort}\}}\({out}\)\)", f):
            pred = f.split("(")[0]
            require(
                f"{pred}({xs})" in arm.pre.facts and _each(lib, pred, sort),
                "missing_list_property",
            )
            if head:
                (lst,), _, _, body = _relation(lib, pred)
                m = re.fullmatch(rf"Forall \(fun ({ID}) => ({ID}) \1\) {lst}", body)
                require(
                    m and f"{m[2]}({head})" in arm.pre.facts, "missing_element_property"
                )
            remaining.remove(f)
    return x, name, sorted(engine.uses), size, guards
