"""Recover local existential proposals from a frozen entailment.

A root's antecedent records the state at its own program point. A resource
with identical ground parameters suggests its last argument. Equalities
propagate these observations both ways. Inverting a finite concatenation
enumerates cuts of the known word, sharing each binding across the branch.
No parsed clause supplies evidence. Only the original Rocq goal does.
"""

import re
from itertools import islice

from .auto_definitions import ID, list_application_parts, split_operator, typ, unparen
from .certificates import strip_comments
from .core import JobError
from .heap_encoding import CONSTANTS, Unsupported
from .rocq_predicates import _application_parts


def _integer(text):
    """Decode QCP integer spellings for proposals only, never as premises."""
    if re.fullmatch(r"-?\d{1,20}", text):
        return int(text)
    return CONSTANTS.get(text)


def _term(text, names):
    text = unparen(text)
    if text in names:
        return text
    literal = _integer(text)
    if literal is not None:
        return literal
    parts = list_application_parts(text)
    if parts == ["@nil", "Z"]:
        return []
    if len(parts) == 5 and parts[:2] == ["@Znth", "Z"]:
        return ("Znth", *(_term(arg, names) for arg in parts[2:]))
    if len(parts) == 3 and parts[:2] in (["@rev", "Z"], ["@Zlength", "Z"]):
        return (parts[0][1:], _term(parts[2], names))
    if len(parts) == 3 and parts[0] in ("cons", "app"):
        return (parts[0], _term(parts[1], names), _term(parts[2], names))
    raise Unsupported("no_ground_projection")


def _value(expr, env):
    if isinstance(expr, str):
        return env.get(expr)
    if not isinstance(expr, tuple):
        return expr
    op, *args = expr
    values = [_value(arg, env) for arg in args]
    if None in values:
        return None
    if op == "rev":
        return values[0][::-1]
    if op == "Zlength":
        return len(values[0])
    if op == "Znth":
        index, items, default = values
        return items[index] if 0 <= index < len(items) else default
    a, b = values
    a = [a] if op == "cons" else a
    if len(a) + len(b) <= 128:
        return a + b


def _solutions(equations, names, env, fuel, observations):
    """Orient a grounded equality, then invert its constructor or enumerate its cuts."""
    fuel[0] -= 1
    if fuel[0] < 0:
        raise Unsupported("root_witness_budget")
    for i, (lhs, rhs) in enumerate(equations):
        x, y = _value(lhs, env), _value(rhs, env)
        if x is not None and y is not None:
            if x != y:
                return
            continue
        if x is None and y is None:
            continue
        pattern, value = (lhs, y) if x is None else (rhs, x)
        rest = equations[:i] + equations[i + 1 :]
        if isinstance(pattern, str):
            if isinstance(value, list) == (names[pattern] == "list Z"):
                yield from _solutions(rest, names, {**env, pattern: value}, fuel, observations)
            return
        op, *args = pattern
        if op in {"Zlength", "Znth"}:
            continue  # A projection alone cannot recover the full sequence.
        if op == "rev":
            yield from _solutions([(args[0], value[::-1])] + rest, names, env, fuel, observations)
        elif op == "cons":
            if value:
                yield from _solutions(
                    list(zip(args, (value[0], value[1:]))) + rest, names, env, fuel, observations
                )
        else:
            for cut in range(len(value) + 1):
                pieces = [(args[0], value[:cut]), (args[1], value[cut:])]
                yield from _solutions(pieces + rest, names, env, fuel, observations)
        return
    if names.keys() <= env.keys():
        yield tuple(env[k] for k in names)
    elif len(missing := names.keys() - env.keys()) == 1:
        # A scalar may occur only under a logical predicate. Try observed
        # payloads, keeping the same cut and rechecking any open equations.
        name, = missing
        if names[name] == "Z" and 0 < len(observations) <= 8:
            for value in observations:
                yield from _solutions(equations, names, {**env, name: value}, fuel, ())


def _resources(text, aliases=None):
    """Index closed projections by application prefix, including typed cells."""
    for atom in re.split(r"\*\*|&&", text):
        atom = unparen(atom)
        if "“" in atom:
            continue
        parts = _application_parts(atom)
        if len(parts) >= 2:
            if aliases:
                parts = [parts[0], *(aliases.get(v, v) for v in parts[1:])]
            yield tuple(parts[:-1]), parts[-1]


def _header(lhs):
    """Read simple closed aliases in the universal prefix for projection lookup."""
    if not lhs.startswith("forall "):
        return 0, lhs, {}
    header, heap = split_operator(lhs[7:], ",")
    binders = _application_parts(header)
    aliases = {}
    for binder in binders:
        _, clause = unparen(binder).split(":", 1)
        pair = split_operator(unparen(clause), " = ")
        if not pair:
            continue
        for key, term in (pair, pair[::-1]):
            if not re.fullmatch(ID, key):
                continue
            try:
                if _value(_term(term, {}), {}) is not None:
                    aliases[key] = term
            except Unsupported:
                continue
    return len(binders), heap, aliases


def _propose(lhs, rhs, aliases):
    if not rhs.startswith("EX "):
        return
    header, formula = split_operator(rhs[3:], ",")
    names = {}
    for item in _application_parts(header):
        name, ty = unparen(item).split(":")
        name = name.strip()
        if name in names or not re.fullmatch(ID, name):
            return
        names[name] = typ(ty)
    if "list Z" not in names.values() or len(names) > 12:
        return
    equations = []
    before = dict(_resources(lhs, aliases))
    after = list(_resources(formula))
    pairs = [(arg, before[key]) for key, arg in after if key in before]
    for fact in re.findall(r"“([^”]*)”", formula):
        pair = split_operator(unparen(fact), " = ")
        if pair:
            pairs.append(pair)
    for a, b in pairs:
        try:
            equations.append((_term(a, names), _term(b, names)))
        except Unsupported:
            continue
    # Order ambiguous cuts by any visible payload at the resource base.
    # Arbitrary definitions need not store their head there. No resource or
    # list equality is inferred from this ranking.
    cells = {
        unparen(key[0]): _integer(unparen(value))
        for key, value in before.items()
        if len(key) == 4 and key[1] == "#" and key[3] == "|->"
    }
    positions = {
        name: unparen(key[1]) for key, name in after if len(key) >= 2 and name in names
    }

    def priority(values):
        score = 0
        for name, value in zip(names, values, strict=True):
            if isinstance(value, list) and name in positions:
                location = positions[name]
                if value:
                    score += cells.get(location) == value[0]
                elif location == "0":
                    score += 1
        return -score

    observations = tuple(dict.fromkeys(v for v in cells.values() if v is not None))
    trials = _solutions(equations, names, {}, [512], observations)
    yield from sorted(islice(trials, 32), key=priority)


def root_bodies(raw, roots):
    """Index the requested definitions once for syntactic proof proposals."""
    wanted = set(roots)
    return {
        m[1]: m[2]
        for m in re.finditer(
            rf"^Definition ({ID})\s*:=\s*(.*?)\.(?=\s|$)",
            strip_comments(raw.decode()),
            re.MULTILINE | re.DOTALL,
        )
        if m[1] in wanted
    }


def pure_projection(body):
    """Prefer computation when a pure goal reads only bound inputs."""
    if "emp" not in body or len(body) > 16384:
        return False
    try:
        arms = split_operator(body, r"\/")
        lhs, rhs = split_operator(unparen(arms[0] if arms else body), "|--")
        atom = re.fullmatch(r"“\s*\(([^()]*)\)\s*”\s*&&\s*emp", rhs)
        if not atom:
            return False
        _, heap, aliases = _header(lhs)
        args = atom[1].split()[1:]
        return heap == "TT && emp" and bool(args) and set(args) <= aliases.keys()
    except (Unsupported, JobError, ValueError, TypeError, IndexError, RecursionError):
        return False


def proposals(raw, roots):
    return propose_bodies(root_bodies(raw, roots))


def _alternatives(text, operator):
    parts = split_operator(text, operator, stop_at_binder=operator == "||")
    if not parts:
        yield "", text
    else:
        yield "left", unparen(parts[0])
        yield "right", unparen(parts[1])


def _from_cells(lhs, rhs, aliases):
    """Read one closed list from initialized slots, preserving their multiplicity.

    The printer may visit the spatial atoms in either direction. Only the
    subsequent proof of the entire implication justifies a proposed order.
    """
    if not rhs.startswith("EX "):
        return
    binders, rest = split_operator(rhs[3:], ",")
    items = _application_parts(binders)
    if len(items) != 1:
        return
    name, ty = unparen(items[0]).split(":")
    if typ(ty) != "list Z" or not re.search(rf"\b{re.escape(name.strip())}\b", rest):
        return
    cells = []
    for key, value in _resources(lhs, aliases):
        if len(key) == 4 and key[1] == "#" and key[3] == "|->":
            v = _integer(unparen(value))
            if v is None:
                return
            cells.append(v)
    if 0 < len(cells) <= 8:
        yield (cells[::-1],)
        if cells != cells[::-1]:
            yield (cells,)


def propose_bodies(bodies):
    """Preserve binder counts, aliases and branch choices per QCP disjunct."""
    output = {}
    errors = (Unsupported, JobError, ValueError, TypeError, IndexError, RecursionError)
    for name, body in bodies.items():
        if "EX " not in body or "list Z" not in body or len(body) > 16384:
            continue
        try:
            arms = list(_alternatives(body, r"\/"))
        except errors:
            continue
        for arm, clause in arms:
            try:
                lhs, rhs = split_operator(clause, "|--")
                count, heap, aliases = _header(lhs)
                branches = list(_alternatives(rhs, "||"))
            except errors:
                continue
            for step, branch in branches:
                try:
                    choices = list(islice(_propose(heap, branch, aliases), 8))
                    if not choices:
                        choices = list(_from_cells(heap, branch, aliases))
                    if choices:
                        output.setdefault(name, []).append((arm, count, step, choices))
                except errors:
                    continue
    return output
