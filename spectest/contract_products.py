"""Ground instances of first-order product and sequence predicates.

A characteristic tuple fixes all *values* in one shared entry.  Addresses
stay symbolic.  Only a complete derivation on that tuple can witness SAT.
The general heap congruence key comes from the element store declaration,
independently of this choice of tuple. There is always a residual.
"""

import ast
import itertools
import math
import operator
import re
from collections import Counter
from dataclasses import dataclass, replace
from enum import Enum

import z3

from . import auto_definitions as defs
from . import core
from . import qcp_import as qcp
from .auto_definitions import ID, require
from .contract_bounds import scalar_guard
from .contract_branch import parse_branch
from .contract_inductive import _prelude, parse_signature
from .contract_library import checked_layout
from .errors import JobError
from .heap_encoding import CONSTANTS, Unsupported, type_info
from .layout import resolve_field_path
from .predicate_imports import _normalized_commands, _provider
from .rocq_predicates import _application_parts

_DECISIONS = {
    "Z_lt_dec": operator.lt,
    "Z_gt_dec": operator.gt,
    "Z_le_dec": operator.le,
    "Z_ge_dec": operator.ge,
}
_PRIMITIVES = set(_DECISIONS) | {
    "Z",
    "Zlength",
    "Znth",
    "replace_Znth",
    "fst",
    "snd",
    "Forall",
    "sublist",
    "rev",
    "true",
    "false",
    "orb",
    "andb",
    "Permutation",
    "cons",
    "nil",
    "ArrayLib",
}
_DEF = re.compile(
    rf"(?:Definition|Fixpoint) ({ID})\s*((?:\([^()]*\)\s*)*):\s*([^:=]+?)\s*:=\s*(.+)"
)
_CMP = {
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "=": operator.eq,
    "<>": operator.ne,
}


class _Bit(Enum):
    """Booleans are data, distinct from truth values of propositions."""

    ZERO = False
    ONE = True


@dataclass(frozen=True)
class Product:
    sort: str
    children: tuple


@dataclass(frozen=True)
class Store:
    sort: str
    stride: int
    fields: tuple


def _args(groups):
    names = []
    for group in re.findall(r"\(([^()]*)\)", groups):
        variables, sep, _ = group.partition(":")
        require(sep and variables.strip(), "untyped_product_parameter")
        names.extend(variables.split())
    require(
        len(names) == len(set(names))
        and all(re.fullmatch(ID, x) and x not in _PRIMITIVES for x in names),
        "ambiguous_product_parameters",
    )
    return names


def _unique(table, name, value):
    require(
        name not in table and name not in _PRIMITIVES, "shadowed_product_symbol:" + name
    )
    table[name] = value


def _integer(v):
    require(type(v) is int and v.bit_length() <= 4096, "integer_expected_in_product")
    return v


def _list(xs):
    require(isinstance(xs, list), "expected_product_sequence")
    return xs


def _visible(commands):
    """Only file-level commands affect unqualified and qualified lookups."""
    stack = []
    for cmd in commands:
        if cmd.startswith("End ") and (end := re.fullmatch(rf"End ({ID})", cmd)):
            require(stack and stack.pop() == end[1], "unbalanced_product_scope")
            continue
        if (
            cmd.startswith(("Section ", "Module "))
            and ":=" not in cmd
            and (
                begin := re.match(
                    rf"(?:Section|Module(?: Type| Import| Export)?) ({ID})\b", cmd
                )
            )
        ):
            stack.append(begin[1])
        if not stack:
            yield cmd
    require(not stack, "unbalanced_product_scope")


class Products:
    def __init__(self):
        self.permutation_scopes = set()
        self.types = {}
        self.pairs = set()
        self.selectors = {}
        self.aliases = {}
        self.functions = {}
        self.arrays = {}
        # Preserve the declarations behind the checked layouts. Entry
        # construction can refer to the same row outside its array.
        self.rows = {}
        self.providers = {}
        self.used = set()
        self.remaining = 8192
        self.unsafe_arithmetic = set()

    def declare(self, commands, scope="", *, records_only=False):
        integers = False
        for c in _visible(commands):
            if "Require Import " in c and set(core._coq_required_modules(c + ".")) & {
                "Permutation",
                "Coq.Sorting.Permutation",
            }:
                self.permutation_scopes.add(scope)
            if records_only and not c.startswith("Record "):
                continue
            if c.startswith("Module "):
                require(
                    re.fullmatch(rf"Module {ID} := ArrayLib \({ID}\)", c),
                    "unsupported_product_scope",
                )
                continue
            if opened := re.fullmatch(
                rf"(?:(?:Local|Global) )?(Open|Close) Scope ({ID})", c
            ):
                if opened[2] in {"Z", "Z_scope"}:
                    integers = opened[1] == "Open"
                elif opened[2] not in {
                    "sets",
                    "string",
                    "list",
                    "sac",
                    "monad_scope",
                    "string_scope",
                    "list_scope",
                }:
                    integers = False
                continue
            if n := re.match(
                rf"(?:Definition|Fixpoint|Lemma|Axiom|Parameter|Variable|Record|Inductive) ({ID})",
                c,
            ):
                require(n[1] not in _PRIMITIVES, "shadowed_product_symbol:" + n[1])
            if not c.startswith(("Definition ", "Fixpoint ", "Record ", "Notation ")):
                continue
            if m := re.fullmatch(
                rf"(?:Notation|Definition) ({ID})\s*(?::\s*Type\s*)?:=\s*({ID})", c
            ):
                _unique(self.aliases, scope + m[1], m[2])
            elif c.startswith("Record "):
                types, projections = parse_signature(c)
                for sort, ctors in types.items():
                    ((ctor, fields),) = ctors.items()
                    if fields and set(fields) == {"Z"}:
                        _unique(self.types, sort, (ctor, tuple(projections)))
                        for name, (_, index) in projections.items():
                            _unique(self.selectors, name, (sort, index))
            elif m := re.fullmatch(
                rf"Definition ({ID})\s*:\s*Type\s*:=\s*\(Z\s*\*\s*Z\)%type", c
            ):
                _unique(self.types, m[1], ("pair", ("fst", "snd")))
                self.pairs.add(m[1])
            elif m := _DEF.fullmatch(c):
                key = scope + m[1]
                if not integers and re.search(r"[-+*<>]|\b[0-9]+\b", m[4]):
                    self.unsafe_arithmetic.add(key)
                _unique(self.functions, key, (m[2], m[3], m[4], scope))

    def store(self, commands, module, layout, *, family=None):
        """Derive an affine array translation only for disjoint complete rows."""
        start = commands.index("Module " + module + " <: ELEMENT_STORE")
        end = commands.index("End " + module, start)
        body = commands[start + 1 : end]
        element = [m for c in body if (m := _DEF.fullmatch(c)) and m[1] == "storeA"]
        require(len(element) == 1, "unknown_product_store")
        _, params, result, call = element[0].groups()
        names = _args(params)
        require(len(names) == 3 and result == "Assertion", "product_store_telescope")
        base, index, obj = names
        app = re.fullmatch(rf"({ID}) \({base} \+ {index} \* ({ID})\) {obj}", call)
        require(
            app and "Definition sizeA := " + app[2] in body, "non_affine_product_store"
        )
        require(
            app[1] in self.functions and app[2] in self.functions,
            "unknown_product_storage",
        )
        local = set(names)
        for cmd in body:
            require(
                not cmd.startswith(
                    (
                        "Module ",
                        "Section ",
                        "Import ",
                        "Include ",
                        "Export ",
                        "Notation ",
                    )
                ),
                "unknown_element_store_scope",
            )
            if symbol := re.match(
                rf"(?:Definition|Fixpoint|Lemma|Parameter|Axiom) ({ID})", cmd
            ):
                local.add(symbol[1])
        require(not local.intersection((app[1], app[2])), "shadowed_element_store")
        size = self.functions[app[2]]
        tag = re.fullmatch(rf'sizeof_front_end_type \(FET_alias "({ID})"\)', size[2])
        require(tag and size[:2] == ("", "Z"), "unknown_product_stride")
        header = (
            rf"\({base}\s*:\s*addr\)\s*\({index}\s*:\s*Z\)\s*\({obj}\s*:\s*({ID})\)\s*"
        )
        element_sort = re.fullmatch(header, params)
        params, ret, expr, _ = self.functions[app[1]]
        names = _args(params)
        require(len(names) == 2 and ret == "Assertion", "unknown_product_row")
        p, v = names
        match = re.fullmatch(rf"\({p}\s*:\s*addr\)\s*\({v}\s*:\s*({ID})\)\s*", params)
        require(
            match
            and element_sort
            and element_sort[1] == match[1]
            and "Definition A := " + match[1] in body,
            "wrong_product_store_sort",
        )
        sort = self.aliases.get(match[1], match[1])
        require(sort in self.types, "undeclared_product_sort")
        projections = {}
        for c in _visible(commands[:start]):
            m = re.fullmatch(
                rf"""Notation "({ID}) '\.\(({ID})\)'" := \(({ID}) \1\) \(at level 1\)""",
                c,
            )
            if m:
                _unique(projections, m[2], m[3])
        fields = []
        occupied = set()
        for cell in expr.split(" ** "):
            m = re.fullmatch(
                rf'\(&\(\({p}\) # "{tag[1]}" ->ₛ "({ID})"\) # ({ID}) \|-> (.+)\)', cell
            )
            require(m and m[2] in defs.TYPES, "unsupported_product_cell")
            selector = re.fullmatch(rf"{v}\.\(({ID})\)", m[3])
            direct = re.fullmatch(rf"({ID}) {v}", m[3])
            name = projections.get(selector[1]) if selector else direct and direct[1]
            require(
                name in self.selectors and self.selectors[name][0] == sort,
                "unknown_product_projection",
            )
            (offset,) = resolve_field_path(layout, tag[1], [m[1]])
            kind = defs.TYPES[m[2]]
            width = type_info(qcp.scalar_type(kind), 32).size
            require(
                any(
                    r["name"] == tag[1]
                    and any(
                        f["name"] == m[1] and f["size"] == width for f in r["fields"]
                    )
                    for r in layout["aggregates"]
                ),
                "mismatched_product_cell_width",
            )
            occupied.update(range(offset, offset + width))
            fields.append((offset, self.selectors[name][1], kind))
        rows = [
            r
            for r in layout["aggregates"]
            if r["name"] == tag[1] and r["kind"] == "struct" and r["defined"]
        ]
        require(
            len(rows) == 1
            and rows[0]["size"]
            == len(occupied)
            == sum(type_info(qcp.scalar_type(t), 32).size for _, _, t in fields)
            and min(occupied) == 0
            and max(occupied) + 1 == len(occupied),
            "noncontiguous_product_layout",
        )
        row = Store(sort, len(occupied), tuple(fields))
        if family is not None:
            self.rows[family] = (row, app[1], app[2], body)
        return row

    def identity(self, value):
        """Transparent products share equality. Records keep their nominal sort."""
        if isinstance(value, Product) and value.sort in self.pairs:
            return (Product, value.children)
        if isinstance(value, list):
            return tuple(self.identity(item) for item in value)
        return value

    def apply(self, name, args, scope=""):
        if name == "rev" and len(args) == 1:
            return _list(args[0])[::-1]
        if name == "sublist" and len(args) == 3:
            start, end, xs = _integer(args[0]), _integer(args[1]), _list(args[2])
            require(0 <= start <= end <= len(xs), "unproved_sublist_interval")
            return xs[start:end]
        if name in {"Z.ltb", "Z.leb", "Z.eqb"} and len(args) == 2:
            return _Bit(
                {"Z.ltb": operator.lt, "Z.leb": operator.le, "Z.eqb": operator.eq}[
                    name
                ](*map(_integer, args))
            )
        if (
            name in {"andb", "orb"}
            and len(args) == 2
            and all(type(a) is _Bit for a in args)
        ):
            return _Bit((all if name == "andb" else any)(a.value for a in args))
        if name == "Zlength" and len(args) == 1:
            return len(_list(args[0]))
        if name == "cons" and len(args) == 2:
            return [args[0]] + _list(args[1])
        if name in ("Znth", "replace_Znth") and len(args) == 3:
            i = _integer(args[0])
            xs = _list(args[1] if name == "Znth" else args[2])
            require(0 <= i < len(xs), "unproved_sequence_index")
            return xs[i] if name == "Znth" else xs[:i] + [args[1]] + xs[i + 1 :]
        if name in self.selectors or name in ("fst", "snd"):
            require(
                len(args) == 1 and isinstance(args[0], Product),
                "wrong_projection_argument",
            )
            value = args[0]
            if name in self.selectors:
                sort, index = self.selectors[name]
                require(value.sort == sort, "wrong_product_projection")
            else:
                require(self.types[value.sort][0] == "pair", "pair_expected")
                index = int(name == "snd")
            return value.children[index]
        for sort, (ctor, fields) in self.types.items():
            if ctor == name and name != "pair":
                require(len(args) == len(fields), "wrong_product_arity")
                return Product(sort, tuple(map(_integer, args)))
        key = scope + name
        require(key in self.functions, "unresolved_product_operator:" + key)
        groups, kind, body, scope = self.functions[key]
        require(
            key not in self.unsafe_arithmetic, "unknown_product_arithmetic_scope:" + key
        )
        require(
            not re.search(r"\b(?:nat|positive|N|Q|R)\b", groups + " " + kind),
            "unsupported_product_numeric_type",
        )
        self.used.add(key)
        names = _args(groups)
        if not names and args:
            if re.fullmatch(r"@Permutation " + ID, body) and len(args) == 2:
                return Counter(self.identity(_list(args[0]))) == Counter(
                    self.identity(_list(args[1]))
                )
            require(re.fullmatch(rf"{ID}(?:\.{ID})?", body), "higher_order_product")
            return self.apply(body, args, scope)
        require(len(names) == len(args), "wrong_product_operator_arity")
        env = dict(zip(names, args, strict=True))
        sort = self.aliases.get(kind, kind)
        if sort in self.types and body.startswith(("{|", "(")):
            ctor, fields = self.types[sort]
            if ctor == "pair":
                require(body.startswith("(") and body.endswith(")"), "invalid_pair")
                expressions = qcp.split_top(body[1:-1])
            else:
                require(
                    body.startswith("{|") and body.endswith("|}"),
                    "invalid_product_literal",
                )
                items = {}
                for field in body[2:-2].rstrip("; ").split(";"):
                    var, _, term = field.strip().partition(" := ")
                    _unique(items, var, term)
                require(set(items) == set(fields), "incomplete_product_literal")
                expressions = [items[k] for k in fields]
            require(len(fields) == len(expressions), "wrong_product_literal_arity")
            return Product(
                sort, tuple(_integer(self.eval(e, env, scope)) for e in expressions)
            )
        return self.eval(body, env, scope)

    def universal(self, text, env, scope):
        """Close the transitive interval bounds of a guarded integer tuple.

        Only a prefix of inequalities is needed to bound the box. Every
        point in that box still checks the whole original implication.
        """
        m = re.fullmatch(rf"forall ((?:{ID} )*{ID}), (.+)", text)
        require(m, "unbounded_product_index")
        names = m[1].split()
        require(
            len(set(names)) == len(names) <= 6
            and not set(names) & (env.keys() | _PRIMITIVES),
            "unbounded_product_index",
        )
        unknown = set(names)
        body = m[2]
        lower, upper = {}, {}
        edges = []

        def term(words):
            part = " ".join(words)
            if part in unknown:
                return part
            require(not set(re.findall(ID, part)) & unknown, "nonlinear_product_index")
            return _integer(self.eval(part, env, scope))

        while arrow := defs.split_operator(body, " -> "):
            guard, tail = arrow
            parts = _application_parts(defs.unparen(guard))
            if any(
                op in parts
                for op in ["\\/", "/\\", "exists", "forall", "let", "if", "match"]
            ):
                break
            tests = [i for i, x in enumerate(parts) if x in _CMP]
            if not (
                1 <= len(tests) <= 2 and all(parts[i] in ("<", "<=") for i in tests)
            ):
                break
            bounds = [
                term(parts[i + 1 : j])
                for i, j in zip([-1, *tests], [*tests, len(parts)])
            ]
            for i, pos in enumerate(tests):
                a, b = bounds[i : i + 2]
                edges.append((a, b, int(parts[pos] == "<")))
            body = tail
        for _ in names:
            for a, b, d in edges:
                lo = a if type(a) is int else lower.get(a)
                hi = b if type(b) is int else upper.get(b)
                if lo is not None and type(b) is str:
                    lower[b] = max(lower.get(b, lo + d), lo + d)
                if hi is not None and type(a) is str:
                    upper[a] = min(upper.get(a, hi - d), hi - d)
        if any(lower[n] > upper[n] for n in lower.keys() & upper.keys()):
            return True
        require(unknown <= lower.keys() & upper.keys(), "unbounded_product_index")
        require(
            math.prod(upper[n] - lower[n] + 1 for n in names) <= 512,
            "product_interval_budget",
        )
        axes = [range(lower[n], upper[n] + 1) for n in names]
        for values in itertools.product(*axes):
            point = env | dict(zip(names, values, strict=True))
            decision = self.eval(m[2], point, scope)
            require(type(decision) is bool, "non_proposition_in_product")
            if not decision:
                return False
        return True

    def eval(self, text, env, scope=""):
        self.remaining -= 1
        require(self.remaining >= 0, "product_evaluation_budget")
        t = defs.unparen(text.strip())

        def sub(s):
            return self.eval(s, env, scope)

        if t in env:
            return env[t]
        if re.fullmatch(r"-?[0-9]+", t):
            return int(t)
        if t in {"true", "false"}:
            return _Bit(t == "true")
        if t == "nil":
            return []
        if t.startswith("let "):
            pair = defs.split_operator(t[4:], " in ")
            require(pair, "malformed_product_let")
            name, sep, expr = pair[0].partition(" := ")
            require(
                sep and re.fullmatch(ID, name) and name not in _PRIMITIVES,
                "unexpected_product_let",
            )
            return self.eval(pair[1], env | {name: sub(expr)}, scope)
        if t.startswith("if "):
            # A chain of binary integer decisions. A nested conditional
            # is only admitted in the else arm, avoiding dangling elses.
            m = re.fullmatch(rf"if ({ID}) (.+?) then (.+?) else (.+)", t)
            require(
                m and m[1] in _DECISIONS and "if " not in m[3],
                "noninteger_product_decision",
            )
            left, right = _application_parts(m[2])
            return sub(
                m[3]
                if _DECISIONS[m[1]](_integer(sub(left)), _integer(sub(right)))
                else m[4]
            )
        if t.startswith("match "):
            return self.fold(t, env, scope)
        if t.startswith("exists "):
            # An existential in a positive proposition needs one witness.
            m = re.fullmatch(rf"exists ({ID}), (.+)", t)
            require(
                m and m[1] not in env and m[1] not in _PRIMITIVES,
                "nonfirstorder_product_witness",
            )
            # Try witnesses of a guarded index without inferring a negative
            # answer on exhaustion. Retain the list case for structural folds.
            witnesses = range(8) if re.match(rf".+? <= {m[1]} <", m[2]) else ([],)
            require(
                any(self.eval(m[2], env | {m[1]: x}, scope) is True for x in witnesses),
                "unresolved_product_existential",
            )
            return True
        if t.startswith("forall "):
            return self.universal(t, env, scope)
        parts = _application_parts(t)
        # These terms own their suffix. Splitting at the arithmetic or logical
        # operators in that suffix would move them outside their binder.
        require(
            not {"if", "let", "match", "fun"}.intersection(parts[1:]),
            "unparenthesized_product_binder",
        )
        # Implication and disjunction have lower precedence than conjunction.
        # An unparenthesized quantifier owns the whole suffix.
        end = next(
            (i for i, x in enumerate(parts) if x in {"exists", "forall"}), len(parts)
        )
        for connective in ("->", "\\/", "/\\"):
            if connective in parts[:end]:
                i = parts.index(connective)
                left = sub(" ".join(parts[:i]))
                require(type(left) is bool, "non_boolean_product_guard")
                if connective == "->" and not left or connective == "\\/" and left:
                    return True
                if connective == "/\\" and not left:
                    return False
                return sub(" ".join(parts[i + 1 :])) is True
        if parts[:1] == ["~"]:
            answer = sub(" ".join(parts[1:]))
            require(type(answer) is bool, "non_boolean_negation")
            return not answer
        if parts[:1] == ["@Permutation"] and len(parts) == 4:
            require(
                scope in self.permutation_scopes
                and self.aliases.get(parts[1], parts[1]) in self.types,
                "unverified_product_permutation",
            )
            left, right = (_list(sub(x)) for x in parts[2:])
            return Counter(self.identity(left)) == Counter(self.identity(right))
        tests = [i for i, p in enumerate(parts) if p in _CMP]
        if tests:
            require(
                len(tests) == 1
                or len(tests) == 2
                and all(parts[i] in {"<", "<="} for i in tests),
                "unsupported_product_chain",
            )
            terms = [
                sub(" ".join(parts[a + 1 : b]))
                for a, b in zip([-1] + tests, tests + [len(parts)])
            ]
            require(
                not any(type(t) is bool for t in terms)
                and (
                    all(type(t) is int for t in terms)
                    or len(terms) == 2
                    and type(terms[0]) is type(terms[1])
                    and parts[tests[0]] in {"=", "<>"}
                ),
                "noninteger_product_comparison",
            )
            return all(
                _CMP[parts[i]](self.identity(terms[j]), self.identity(terms[j + 1]))
                for j, i in enumerate(tests)
            )
        for ops in (("+", "-"), ("*",)):
            for i in reversed(range(1, len(parts))):
                if parts[i] in ops:
                    return {"+": operator.add, "-": operator.sub, "*": operator.mul}[
                        parts[i]
                    ](
                        _integer(sub(" ".join(parts[:i]))),
                        _integer(sub(" ".join(parts[i + 1 :]))),
                    )
        if t.startswith("-"):
            return -_integer(sub(t[1:]))
        require(
            parts and re.fullmatch(rf"{ID}(?:\.{ID})?", parts[0]),
            "unsupported_product_term",
        )
        if parts[0] == "Forall" and len(parts) == 3:
            pred = re.fullmatch(rf"\(fun ({ID}) => (.+)\)", parts[1])
            require(pred and pred[1] not in _PRIMITIVES, "nonfirstorder_universal")
            return all(
                self.eval(pred[2], env | {pred[1]: x}, scope) is True
                for x in _list(sub(parts[2]))
            )
        require(parts[0] not in env, "shadowed_product_application")
        return self.apply(parts[0], [sub(e) for e in parts[1:]], scope)

    def fold(self, t, env, scope):
        """A list homomorphism represented as a recursive Prop graph."""
        m = re.fullmatch(
            rf"match ({ID}) with \| nil => ({ID}) = nil \| ({ID}) :: ({ID}) => exists ({ID}), \2 = (.+) :: \5 /\\ ({ID}) \5 \4 end",
            t,
        )
        require(
            m and len(set(m.groups()[:5])) == 5 and m[1] in env and m[2] in env,
            "unsupported_product_fold",
        )
        key = scope + m[7]
        require(
            key in self.functions
            and self.functions[key][2] == t
            and _args(self.functions[key][0]) == [m[2], m[1]],
            "unproved_product_recurrence",
        )
        require(
            not set(re.findall(ID, m[6])).intersection({m[1], m[2], m[4], m[5]})
            and not set(m.groups()[:5]) & _PRIMITIVES,
            "dependent_product_fold",
        )
        flat = []
        for row in _list(env[m[1]]):
            for term in m[6].split(" :: "):
                flat.append(_integer(self.eval(term, {m[3]: row}, scope)))
        return flat == _list(env[m[2]])


def _load(
    contract,
    modules,
    source,
    config,
    layout,
    record,
    *,
    factory=Products,
    relation=None,
):
    """Use the source-selected declaration, including qualified dependencies.

    Libraries with sections, tactics or custom notation have to match the
    installed distribution. A local library may use the transparent grammar.
    """
    cache = {}
    checked = set()

    def prelude(name):
        # The same standard dependency may occur in every imported header.
        # Its resolution depends on this load's source and include paths.
        if name not in checked:
            _prelude(name, source, config)
            checked.add(name)

    def read(module):
        if module in cache:
            return cache[module]
        provider = _provider(module, source, config)
        require(provider and provider[1], "missing_product_provider:" + module)
        logical, path, _ = provider
        bundled = core._runtime_coq_module(logical, core.bundled_qcip_root())
        digest = core._sha256(path)
        raw = defs.frozen_bytes(path, digest)
        commands = _normalized_commands(raw)
        if bundled:
            require(
                core._sha256(bundled) == digest, "unverified_product_import:" + logical
            )
        else:
            for c in commands:
                if re.fullmatch(r"(?:From [\w.]+ )?Require Import [\w. ]+", c):
                    for name in core._coq_required_modules(c + "."):
                        require(
                            name in defs.PRELUDE or name == "SimpleC.SL.ArrayLib",
                            "unknown_product_prelude",
                        )
                        prelude(name)
                else:
                    require(
                        c.startswith(("Record ", "Definition ", "Fixpoint "))
                        or c in {"Local Open Scope Z_scope", "Import ListNotations"},
                        "unsupported_product_context",
                    )
        for c in commands:
            if c.startswith(("From ", "Require ")) and re.fullmatch(
                r"(?:From [\w.]+ )?Require (?:Import|Export) [\w. ]+", c
            ):
                for name in core._coq_required_modules(c + "."):
                    if name in defs.PRELUDE or name.startswith("Coq."):
                        prelude(name)
        cache[module] = commands
        require(
            digest == record.setdefault("definitions", {}).setdefault(logical, digest),
            "changed_product_provider",
        )
        return commands

    candidates = []
    other = set()
    for module in modules:
        if module in defs.PRELUDE:
            prelude(module)
            continue
        commands = read(module)
        # For result coverage a named relation also supplies an
        # unambiguous source scope on purely scalar signatures.
        if relation is not None:
            candidate = any(
                (m := _DEF.fullmatch(c)) and m[1] == relation
                for c in _visible(commands)
            )
        else:
            candidate = any(
                re.match(
                    rf"(?:Record |Notation {ID} := {ID}$|Definition {ID}\s*:\s*Type\s*:=\s*\(Z\s*\*)",
                    c,
                )
                for c in commands
            )
        if candidate:
            candidates.append(commands)
        else:
            other.update(
                m[1]
                for c in commands
                if (
                    m := re.match(
                        rf"(?:Definition|Fixpoint|Axiom|Module|Parameter) ({ID})", c
                    )
                )
            )
    require(len(candidates) == 1, "ambiguous_or_missing_product_signature")
    root = candidates[0]
    lib = factory()
    lib.declare(root)
    imports = {}
    seen = set()

    def imported(commands):
        for cmd in _visible(commands):
            if "Require Export " not in cmd and "Require Import " not in cmd:
                continue
            for name in core._coq_required_modules(cmd + "."):
                if name.startswith("SimpleC.EE."):
                    if commands is root:
                        imports.setdefault(name.split(".")[-1], set()).add(name)
                    if "Require Export " in cmd and name not in seen:
                        seen.add(name)
                        parent = read(name)
                        lib.declare(parent, records_only=True)
                        imported(parent)

    imported(root)
    # Only an unqualified, unique transparent alias of a known projection
    # is visible to sibling definitions. Qualified lookups retain their scope.
    claims = {}
    for path in seen.union(*(paths for paths in imports.values())):
        for command in _visible(read(path)):
            if named := re.match(
                rf"(?:Definition|Lemma|Fixpoint|Parameter|Axiom) ({ID})", command
            ):
                claims.setdefault(named[1], []).append(command)
    # Commands have already passed the source, digest and visibility
    # checks above. Preserve ambiguous claims as such for later lookups.
    lib.providers = {
        path: cache[path] for path in seen.union(*(paths for paths in imports.values()))
    }
    for name, decls in claims.items():
        if (
            (
                len(decls) == 1
                and name not in lib.functions
                and (decl := _DEF.fullmatch(decls[0]))
            )
            and not decl[2]
            and decl[4] in lib.selectors
        ):
            sort, _ = lib.selectors[decl[4]]
            if decl[3] == sort + " -> Z":
                _unique(lib.selectors, name, lib.selectors[decl[4]])
    for name, paths in imports.items():
        if any(
            re.fullmatch(name + rf"\.{ID}", body)
            for _, _, body, _ in lib.functions.values()
        ):
            require(len(paths) == 1, "ambiguous_product_import")
            lib.declare(
                read(next(iter(paths))),
                name + ".",
            )
    require(
        (lib.types or relation in lib.functions)
        and not other.intersection(
            lib.types.keys()
            | lib.functions.keys()
            | lib.aliases.keys()
            | lib.selectors.keys()
            | _PRIMITIVES
        ),
        "ambiguous_product_scope",
    )
    for dependency in ("AUXLib.ListLib", "ListLib.Base.Positional"):
        prelude(dependency)
    for cmd in _visible(root):
        if m := re.fullmatch(rf"Module ({ID}) := ArrayLib \(({ID})\)", cmd):
            if m[1] + "." not in str(contract):
                continue
            for dependency in (
                "SimpleC.SL.ArrayLibCore",
                "SimpleC.SL.ArrayLib",
                "SimpleC.SL.CommonAssertion",
            ):
                prelude(dependency)
            checked_layout(layout, record)
            require(
                m[1] not in other and m[1] not in qcp.ARRAYS, "shadowed_product_array"
            )
            store = lib.store(root, m[2], layout, family=m[1])
            for op in ("full", "seg"):
                _unique(lib.arrays, m[1] + "." + op, store)
    return lib


def _term(lib, text, env):
    """Interpret only closed QCP terms, with integer comparisons over Z."""

    def evaluate(node):
        if isinstance(node, ast.Constant):
            return _integer(node.value)
        if isinstance(node, ast.Name):
            if node.id in {"INT_MAX", "INT_MIN", "UINT_MAX"}:
                return CONSTANTS[node.id]
            return env[node.id] if node.id in env else lib.apply(node.id, [])
        if isinstance(node, ast.Subscript):
            seq = _list(evaluate(node.value))
            i = _integer(evaluate(node.slice))
            require(0 <= i < len(seq), "assignment_index")
            return seq[i]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -_integer(evaluate(node.operand))
        op = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}
        if isinstance(node, ast.BinOp) and type(node.op) in op:
            return op[type(node.op)](
                _integer(evaluate(node.left)), _integer(evaluate(node.right))
            )
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and not node.keywords
            and node.func.id not in env
        ):
            return lib.apply(node.func.id, [evaluate(v) for v in node.args])
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            op = {
                ast.Lt: operator.lt,
                ast.LtE: operator.le,
                ast.Gt: operator.gt,
                ast.GtE: operator.ge,
                ast.Eq: operator.eq,
                ast.NotEq: operator.ne,
            }
            if type(node.ops[0]) in op:
                return op[type(node.ops[0])](
                    _integer(evaluate(node.left)),
                    _integer(evaluate(node.comparators[0])),
                )
        raise Unsupported("unsupported_product_expression")

    text = re.sub(rf"\b(Zlength|cons|rev)\{{{ID}\}}", r"\1", text)
    try:
        node = ast.parse(text.strip(), mode="eval").body
    except SyntaxError as error:
        raise Unsupported("unsupported_product_syntax:" + text[:80]) from error
    return evaluate(node)


_BOTTOM = {"exists": [], "text": "PROP[0 == 1]\nLOCAL[]\nSEP[]\n"}


def _specialize(lib, item, env, result, *, locals_=()):
    part = parse_branch(item["text"], "open_product_branch")
    part.check_binders(item.get("exists", ()), "open_product_branch")
    require(part.names == tuple(locals_), "open_product_branch")
    pure = [f"{result} == {env[result]}"] if result and result in env else []
    cells = []
    for fact in part.facts:
        if (
            result
            and result not in env
            and (m := re.fullmatch(re.escape(result) + r" == (.+)", fact))
        ):
            pure.append(result + " == " + str(_integer(_term(lib, m[1], env))))
        else:
            value = _term(lib, fact, env)
            require(type(value) is bool, "non_proposition_in_product")
            if not value:
                return _BOTTOM
    for _, name, args in part.calls():
        require(
            args and not set(env).intersection(re.findall(ID, args[0])),
            "unresolved_product_address",
        )
        if name == "store" and len(args) == 3:
            cells.append(
                f"store({args[0]}, {_integer(_term(lib, args[1], env))}, {args[2]})"
            )
            continue
        group, _, op = name.partition(".")
        require(
            (op, len(args)) in {("full", 3), ("seg", 4)}
            and (name in lib.arrays or group in qcp.ARRAYS),
            "unsupported_product_resource:" + name,
        )
        lo = 0 if op == "full" else _integer(_term(lib, args[1], env))
        hi = _integer(_term(lib, args[-2], env))
        rows = _list(_term(lib, args[-1], env))
        require(len(rows) <= 128, "product_length_budget")
        if hi - lo != len(rows):
            return _BOTTOM
        if name not in lib.arrays:
            cells.append(
                name
                + "("
                + ", ".join(
                    [args[0]]
                    + ([str(lo)] if op == "seg" else [])
                    + [str(hi), defs.native_list([str(_integer(x)) for x in rows])]
                )
                + ")"
            )
            continue
        store = lib.arrays[name]
        for index, row in enumerate(rows, lo):
            require(
                isinstance(row, Product) and row.sort == store.sort,
                "wrong_array_element_type",
            )
            for delta, field, ctype in store.fields:
                offset = index * store.stride + delta
                cells.append(
                    f"store((({args[0]}) + ({offset})), {row.children[field]}, {ctype})"
                )
    return {
        "exists": [],
        "text": "PROP["
        + "; ".join(pure)
        + "]\nLOCAL[]\nSEP["
        + "; ".join(cells)
        + "]\n",
    }


def _exits(lib, contract, env, info):
    """Instantiate local sequences from the same sort, checking every conjunct.

    A return coordinate may have multiple solutions for the very same output
    list. Each one is retained as a separate branch for self-composition.
    """
    item = contract["ensure"][0]
    result = contract["result"]
    if not item.get("exists"):
        return [_specialize(lib, item, env, result)]
    typed = {}
    for d in contract["with"]:
        ty = "".join(d["type"].split())
        if ty.startswith("list("):
            typed.setdefault(ty, env[d["symbol"]])
    local = {}
    numeric = set()
    for d in item["exists"]:
        ty = "".join(d["type"].split())
        name = d["symbol"]
        require(
            (ty in typed or ty == "Z")
            and name not in env
            and name != result
            and name not in _PRIMITIVES,
            "unresolved_product_local:" + name,
        )
        if ty == "Z":
            numeric.add(name)
            _unique(local, name, None)
        else:
            _unique(local, name, typed[ty])
    if result:
        require(
            contract["return_binder"] and result == contract["return_binder"]["symbol"],
            "unbound_product_return",
        )
    # Enumerate all coordinates of a single restricted output together.
    # Only retain conjunctions satisfying the original postcondition.
    indices = range(min(8, 1 + max((len(xs) for xs in typed.values()), default=1)))
    axes = {}
    for name, xs in local.items():
        if name in numeric:
            axes[name] = indices
        elif numeric and 1 < len(xs) <= 5:
            axes[name] = list(
                map(list, itertools.islice(itertools.permutations(xs), 8))
            )
        else:
            axes[name] = [xs]
    if result:
        axes[result] = indices
    outputs = []
    for row in itertools.islice(itertools.product(*axes.values()), 128):
        trial = env | dict(zip(axes, row, strict=True))
        try:
            specialized = _specialize(lib, item, trial, result, locals_=local)
        except Unsupported as exc:
            info.setdefault("unresolved", []).append(str(exc))
            continue
        if specialized != _BOTTOM and specialized not in outputs:
            outputs.append(specialized)
            if len(outputs) >= 8:
                break
    require(outputs, "no_product_exit_instance")
    return outputs


def _scalars(contract, case):
    """Choose one finite model of scalar guards. Replay every guard later."""
    inp = contract["require"][0]
    scalar = [d for d in contract["args"] if d["layout"]["kind"] == "basic"]
    sym = {d["symbol"]: z3.Int("var::" + d["symbol"]) for d in scalar}
    solver = z3.Solver()
    solver.set(timeout=100)
    guard = scalar_guard(inp, set(sym))
    solver.add(guard)
    for d in scalar:
        x = sym[d["symbol"]]
        if d["name"] in case.arguments:
            solver.add(x == _integer(case.arguments[d["name"]]))
        else:
            solver.add(x >= -1, x <= 4)
    # Distinguish the guard indices on the smallest integer interval.
    # This avoids collapsing a sequence and all its subranges to a singleton.
    active = list(z3.z3util.get_vars(guard))
    choices = []
    if contract["ensure"][0].get("exists") and contract["result"] and len(active) >= 2:
        choices.append(
            [
                z3.Distinct(active),
                *(z3.And(x >= 0, x < len(active)) for x in active),
                *(x == 0 for x in sym.values() if x not in active),
            ]
        )
    if any(d["type"] == "Z" for d in contract["ensure"][0].get("exists", [])):
        choices.insert(
            0,
            [
                z3.Or([x == 2 for x in sym.values()]),
                *[z3.And(x >= 0, x <= 2) for x in sym.values()],
            ],
        )
    choices.extend([[x == 0 for x in sym.values()], []])
    require(
        any(solver.check(*choice) == z3.sat for choice in choices),
        "unresolved_product_indices",
    )
    model = solver.model()
    env = {k: model.eval(v, model_completion=True).as_long() for k, v in sym.items()}
    args = case.arguments | {d["name"]: env[d["symbol"]] for d in scalar}
    return args, env


def _values(lib, contract, case, env):
    """Use the same finite alphabet for each row and its flat encoding.

    This is only a search order. The actual projection order, multiplicity
    and length equalities are checked by the imported predicates.
    """
    inp = contract["require"][0]
    values = {}
    for d in contract["with"]:
        if d["type"] == "Z":
            env[d["symbol"]] = values[d["name"]] = _integer(
                case.values.get(d["name"], 0)
            )
    part = parse_branch(inp["text"], "open_product_branch")
    lengths = {}
    for fact in part.facts:
        if (m := re.fullmatch(rf"Zlength\{{{ID}\}}\(({ID})\) == ({ID})", fact)) and m[
            2
        ] in env:
            lengths[m[1]] = env[m[2]]
    for _, name, params in part.calls():
        if name.endswith(".full") and len(params) == 3:
            lengths[params[2]] = _integer(_term(lib, params[1], env))
    widths = set()
    for d in contract["with"]:
        ty = "".join(d["type"].split())
        if ty.startswith("list(") and ty.endswith(")"):
            sort = lib.aliases.get(ty[5:-1], ty[5:-1])
            if sort in lib.types:
                widths.add(len(lib.types[sort][1]))
    width = next(iter(widths)) if len(widths) == 1 else 1
    for d in contract["with"]:
        if d["type"] == "Z":
            continue
        name, symbol = d["name"], d["symbol"]
        ty = "".join(d["type"].split())
        many = ty.startswith("list(") and ty.endswith(")")
        sort = ty[5:-1] if many else ty
        sort = lib.aliases.get(sort, sort)
        require(sort == "Z" or sort in lib.types, "unknown_product_type:" + sort)
        if name in case.values:
            rows = _list(case.values[name]) if many else [case.values[name]]
        else:
            n = lengths.get(symbol, 0) if many else 1
            require(0 <= n <= 128, "product_shape_budget")
            if sort == "Z":
                rows = [i // width for i in range(n)]
            else:
                ctor, fields = lib.types[sort]
                rows = [{"ctor": ctor, "args": [i] * len(fields)} for i in range(n)]
        require(len(rows) <= 128, "product_shape_budget")
        data = []
        for item in rows:
            if sort == "Z":
                data.append(_integer(item))
                continue
            require(
                isinstance(item, dict)
                and item.keys() == {"ctor", "args"}
                and type(item["ctor"]) is str,
                "invalid_product_value",
            )
            fields = tuple(map(_integer, _list(item["args"])))
            if (
                item["ctor"] == "pair"
                and lib.types[sort][0] == "pair"
                and len(fields) == 2
            ):
                value = Product(sort, fields)
            else:
                value = lib.apply(item["ctor"], list(fields))
            require(
                isinstance(value, Product) and value.sort == sort,
                "invalid_constructor_result",
            )
            data.append(value)
        values[name] = rows if many else rows[0]
        env[symbol] = data if many else data[0]
    return values, lengths


def _setup(
    contract, case, modules, source, config, layout, record, *, factory=Products
):
    require(
        not contract["type_parameters"]
        and len(contract["require"]) == len(contract["ensure"]) == 1,
        "unsupported_product_branching",
    )
    from .contract_query import _checked_symbol

    symbols = [
        _checked_symbol(d["symbol"])
        for d in contract["args"] + contract["with"] + contract.get("globals", [])
    ]
    if contract["return_binder"]:
        symbols.append(_checked_symbol(contract["return_binder"]["symbol"]))
    lib = _load(contract, modules, source, config, layout, record, factory=factory)
    require(
        not set(symbols).intersection(
            lib.functions.keys() | _PRIMITIVES | lib.selectors.keys()
        ),
        "ambiguous_product_symbol",
    )
    require(
        len(set(symbols)) == len(symbols)
        and len({d["name"] for d in contract["with"]}) == len(contract["with"]),
        "ambiguous_product_binders",
    )
    require(
        not case.values.keys() - {d["name"] for d in contract["with"]},
        "unknown_product_binding",
    )
    return lib


def _instance(contract, case, modules, source, config, layout, record):
    lib = _setup(contract, case, modules, source, config, layout, record)
    args, env = _scalars(contract, case)
    values, lengths = _values(lib, contract, case, env)
    inp = contract["require"][0]
    entry = _specialize(lib, inp, env, None)
    info = {"complete": False, "shapes": 1, "lengths": lengths}
    try:
        exits = _exits(lib, contract, env, info)
    except Unsupported as failure:
        info["unresolved"] = sorted(set(info.get("unresolved", []) + [str(failure)]))
        exits = [_BOTTOM]
    record["constructor_cover"] = info
    record["product_arrays"] = {name: s.stride for name, s in lib.arrays.items()}
    record["product_reductions"] = sorted(lib.used)

    def decode(witness):
        branch = {"ensure_branch": 0} if "ensure_branch" in witness else {}
        return witness | {"values": values} | branch

    return (
        contract | {"with": [], "require": [entry], "ensure": exits},
        replace(case, arguments=args, values={}),
        decode,
    )


def build_instances(contract, case, modules, source, config, layout, record):
    try:
        yield _instance(contract, case, modules, source, config, layout, record)
    except (
        JobError,
        ValueError,
        SyntaxError,
        TypeError,
        RecursionError,
        IndexError,
        KeyError,
    ) as e:
        raise Unsupported("unsupported_product_context:" + str(e)[:96]) from e
