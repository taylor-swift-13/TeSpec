"""One-step abstract interpretation of transparent spatial definitions.

A shape is the constructor count of a structural argument.  The interpreter
opens each constructor once, replacing recursive applications by calls on
an unknown strict subterm.  It never infers a law from sampled unfoldings.
"""

import re
from dataclasses import dataclass

import z3

from . import auto_definitions as defs
from . import qcp_import as qcp
from .heap_encoding import Expressions, Unsupported, boolean, type_info


@dataclass(frozen=True)
class _Spine:
    """An abstract sequence. No operation may inspect a symbolic suffix."""

    name: str


@dataclass(frozen=True)
class _Call:
    values: tuple


@dataclass(frozen=True)
class Clause:
    width: int
    children: int
    guard: tuple
    rigid: bool


@dataclass(frozen=True)
class Summary:
    parameter: int | None
    base: tuple
    step: tuple
    arity: int

    @property
    def rigid(self):
        # Constructor tags are disjoint for equal inputs. Inside one tag,
        # alternatives need a separate agreement argument, so forget the key.
        return all(len(cs) == 1 and cs[0].rigid for cs in (self.base, self.step) if cs)

    @property
    def affine(self):
        """Infer c + k*n by solving the constructor transfer equations."""
        offsets = {c.width for c in self.base}
        slopes = {c.width for c in self.step}
        if len(offsets) != 1 or len(slopes) > 1:
            return None
        if any(c.children != 1 for c in self.step):
            return None
        return next(iter(offsets)), next(iter(slopes), 0)

    @property
    def lower(self):
        # A clause that stops early might be cheaper than the nil arm.
        base = min(c.width for c in self.base)
        stop = [c.width for c in self.step if c.children == 0]
        offset = min([base, *stop])
        # Every recursive child consumes exactly the immediate suffix.
        # With branching recursion, retain one child's slope.
        slope = min((c.width for c in self.step), default=0) if not stop else 0
        return offset, slope

    def describe(self):
        return {
            "structural_parameter": self.parameter,
            "owned_affine": self.affine,
            "owned_lower": self.lower,
            "initialized": "all",
            "functional": self.rigid,
            "constructors": [
                [
                    {"guard": c.guard, "bytes": c.width, "children": c.children}
                    for c in arm
                ]
                for arm in (self.base, self.step)
                if arm
            ],
        }

    def constraints(self, args, length):
        """Instantiate guards on scalar formals only. Unsupported facts are top."""
        env = {f"arg{i}": a for i, a in enumerate(args)}

        def arm(clauses):
            alternatives = []
            for clause in clauses:
                parts = []
                for fact in clause.guard:
                    parser = Expressions()
                    try:
                        term = boolean(parser.parse(fact, env))
                        if not parser.variables:
                            parts.append(term)
                    except Unsupported:
                        pass
                alternatives.append(z3.And(parts))
            return z3.Or(alternatives)

        if self.parameter is None:
            return arm(self.base)
        return z3.And(length >= 0, z3.If(length == 0, arm(self.base), arm(self.step)))


class _Fold(defs.Reduction):
    """Use the concrete reducer's scope, conjunction, address and type rules."""

    def __init__(self, library, name):
        super().__init__(library.defs, library.layout, library.visible)
        self.root = name
        self.definition = self.defs[name]
        self.field_notation = self.definition.field_notation
        self.visible = self.definition.visible
        self.index = None
        self.tail = None

    def term(self, text, env, depth):
        name = defs.unparen(text)
        # _Spine is deliberately not a tuple. A use as an ordinary finite
        # list, an integer, or an address fails the original type checks.
        if isinstance(env.get(name), _Spine):
            return env[name]
        if name.startswith("&(") and any(
            re.search(r"\b" + re.escape(k) + r"\b", name)
            for k, v in env.items()
            if isinstance(v, _Spine)
        ):
            raise Unsupported("non_scalar_field_base")
        return super().term(text, env, depth)

    def apply(self, name, values, spatial, depth):
        if name == self.root:
            defs.require(
                spatial
                and name in self.visible
                and self.definition.recursive
                and self.index is not None
                and self.tail is not None
                and len(values) == len(self.definition.args)
                and values[self.index] is self.tail,
                "nonstructural_recursive_call",
            )
            for (_, ty), v in zip(self.definition.args, values, strict=True):
                defs.require(
                    isinstance(v, _Spine) if ty == "list Z" else isinstance(v, str),
                    "ill_typed_structural_substitution",
                )
            return [defs.Branch([], [_Call(tuple(values))], [], True)]
        # Nonrecursive helpers can be inlined by the same interpreter.
        # Other recursive components require their own induction hypothesis.
        defs.require(not self.defs[name].recursive, "nested_recursive_component")
        return super().apply(name, values, spatial, depth)

    def clauses(self, text, env):
        arms = []
        for b in self.formula(text, env, 0):
            defs.require(b.exact, "nonexact_predicate_clause")
            width = children = 0
            rigid = True
            for atom in b.cells:
                if isinstance(atom, _Call):
                    children += 1
                    operands = atom.values
                else:
                    tag, values = qcp.call(atom)
                    defs.require(
                        tag == "store" and len(values) == 3, "unknown_resource"
                    )
                    width += type_info(qcp.scalar_type(values[-1]), 32).size
                    operands = values[:-1]
                # Root parameters and the head/tail are fixed by the input.
                # Existentials in addresses, contents or recursive arguments
                # must not silently acquire functional dependence.
                for operand in operands:
                    if isinstance(operand, str) and set(
                        re.findall(r"[a-zA-Z_]\w*", operand)
                    ) & set(b.exists):
                        rigid = False
            arms.append(Clause(width, children, tuple(b.pure), rigid))
        defs.require(arms, "empty_predicate_definition")
        return tuple(arms)

    def infer(self):
        d = self.definition
        defs.require(d.result == "Assertion", "nonspatial_induction")
        names = [n for n, _ in d.args]
        env = {
            n: _Spine(n) if t == "list Z" else f"arg{i}"
            for i, (n, t) in enumerate(d.args)
        }
        if not d.body.startswith("match "):
            defs.require(not d.recursive, "unsupported_eliminator")
            return Summary(None, self.clauses(d.body, env), (), len(env))
        m = re.fullmatch(
            rf"match ({defs.ID}) with\s*\|?\s*nil\s*=>\s*(.+?)\s*\|\s*({defs.ID})\s*::\s*({defs.ID})\s*=>\s*(.+?)\s+end",
            d.body,
        )
        defs.require(m and isinstance(env.get(m[1]), _Spine), "unsupported_eliminator")
        defs.require(
            all(
                v == "_"
                or (v not in env and v not in self.visible and v not in defs.RESERVED)
                for v in (m[3], m[4])
            )
            and (m[3] != m[4] or m[3] == "_"),
            "ambiguous_structural_binder",
        )
        self.index = names.index(m[1])
        base = self.clauses(m[2], env)
        self.tail = _Spine(m[4])
        if m[3] != "_":
            env[m[3]] = "head"
        if m[4] != "_":
            env[m[4]] = self.tail
        step = self.clauses(m[5], env)
        return Summary(self.index, base, step, len(d.args))


class Invariants:
    def __init__(self, rules):
        self.rules = rules
        self.cache = {}
        self.structural = {}

    def array_stride(self, name):
        return self.rules.context[-1].get("product_arrays", {}).get(name)

    def interpret(self, red, record):
        from .contract_relations import analyze

        self.structural = analyze(red, record)

    def find(self, name):
        if name in self.cache:
            return self.cache[name]
        self.cache[name] = None
        try:
            library = self.rules.library()
            if name not in library.visible or name not in library.defs:
                return None
            summary = _Fold(library, name).infer()
        except (Unsupported, ValueError, TypeError, KeyError, RecursionError):
            return None
        self.cache[name] = summary
        self.rules.context[-1].setdefault("predicate_invariants", {})[name] = (
            summary.describe()
        )
        return summary

    def shape_from_observation(self, item, sequences, observation):
        """Invert an exact separation sum with a single unknown length."""
        if observation is None:
            return sequences
        try:
            (part,) = qcp.assertion_parts(item["text"])
            local = set(qcp.existential_names(part))
            fixed, rates = 0, {}
            for text in qcp.split_top(part["spatial"], ";"):
                name, args = qcp.call(text)
                if name in ("store", "has_permission"):
                    fixed += type_info(qcp.scalar_type(args[-1]), 32).size
                    continue
                summary = self.find(name)
                if not summary or summary.arity != len(args) or not summary.affine:
                    return sequences
                offset, stride = summary.affine
                fixed += offset
                if not stride:
                    continue
                symbol = args[summary.parameter].strip()
                if symbol not in sequences or symbol in local:
                    return sequences
                if sequences[symbol] is not None:
                    fixed += stride * len(sequences[symbol])
                else:
                    rates[symbol] = rates.get(symbol, 0) + stride
        except (Unsupported, ValueError, IndexError):
            return sequences
        if len(rates) != 1:
            return sequences
        ((key, rate),) = rates.items()
        n, r = divmod(len(observation) - fixed, rate)
        if r or n < 0:
            return None
        if n > 128:
            return sequences
        self.rules.context[-1].setdefault("inferred_lengths", []).append(
            {"argument": key, "length": n, "offset": fixed, "stride": rate}
        )
        return sequences | {key: [f"qcp_free_list_{key}_{i}" for i in range(n)]}
