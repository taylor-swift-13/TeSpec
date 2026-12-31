"""Propose truth values and nonzero observations during a QCP call.

The controller only supplies bits. The executor keeps the original terms
and emits a separate VC for every symbolic successor it excludes.
"""

import json
import operator
import re
import socket
from contextlib import contextmanager, suppress
from functools import cached_property, lru_cache
from threading import Thread
from typing import NamedTuple

from .auto_definitions import frozen_bytes, require, split_operator, unparen
from .contract_folds import Folds, _check_infix, _header, _parts, _split
from .errors import JobError
from .predicate_imports import _normalized_commands


class _Results(NamedTuple):
    """Integer sets with a default membership and finitely many exceptions."""

    default: bool
    exceptions: frozenset[int] = frozenset()

    def contains(self, x):
        return self.default != (x in self.exceptions)

    def nonzero(self):
        zero = self.contains(0)
        other = self.default or bool(self.exceptions - {0})
        if zero == other:  # both possible, or no witnesses at all
            return None
        return other


def _combine(conjunction, terms):
    """Intersection for conjunction/forall, union for disjunction/exists."""
    op = operator.and_ if conjunction else operator.or_
    result = _Results(conjunction)
    for term in terms:
        default = op(result.default, term.default)
        points = frozenset(
            x
            for x in result.exceptions | term.exceptions
            if op(result.contains(x), term.contains(x)) != default
        )
        require(len(points) <= 128, "observation_set_budget")
        result = _Results(default, points)
        if not points and default != conjunction:
            break
    return result


class GroundQueries(Folds):
    def __init__(self, commands, runtime=()):
        super().__init__(commands, {})
        self.runtime = runtime
        self.answers = {}

    @cached_property
    def _relations(self):
        # Only N requests need runtime helpers. Reuse the same frozen imports
        # across every branch queried through this socket.
        if not self.runtime:
            return self
        return GroundQueries(_definitions(self.runtime, "source") | self.commands)

    def _call(self, name, args, depth):
        if (
            name in {"List.In", "In"}
            and name not in self.commands
            and len(args) == 2
            and isinstance(args[1], list)
        ):
            return args[0] in args[1]
        return super()._call(name, args, depth)

    def _term(self, text, env, owner, depth, extra=()):
        if not extra and (body := unparen(text)).startswith("~"):
            self._budget(depth)
            bit = self._term(body[1:].strip(), env, owner, depth + 1)
            if type(bit) is not bool:
                raise ValueError("open negation")
            return not bit
        return super()._term(text, env, owner, depth, extra)

    def _interval(self, guard, index, closed):
        parts = _parts(guard)
        ops = [i for i, p in enumerate(parts) if p in {"<", "<=", ">", ">="}]
        require(len(ops) == 2, "unbounded_observation")
        i, j = ops
        require(
            parts[i + 1 : j] == [index] and parts[i][0] == parts[j][0],
            "unbounded_observation",
        )
        lo = closed(" ".join(parts[:i]))
        hi = closed(" ".join(parts[j + 1 :]))
        require(type(lo) is type(hi) is int, "open_observation_range")
        if parts[i][0] == ">":
            lo, hi, i, j = hi, lo, j, i
        start, stop = lo + (len(parts[i]) == 1), hi + (len(parts[j]) == 2)
        require(stop - start <= 128, "observation_range_budget")
        return range(start, stop)

    def _results(self, text, env, owner, hole, depth):
        """Project one free integer from a bounded relation without choosing a witness."""
        self._budget(depth)

        def closed(expr):
            # Never resolve the free variable as a module-level constant.
            require(
                hole not in re.findall(r"[A-Za-z_][\w']*", expr), "open_observation"
            )
            return self._term(expr, env, owner, depth + 1)

        t = unparen(text)
        binder = re.fullmatch(
            r"(forall|exists) ([A-Za-z_][\w']*)(?:\s*:\s*Z)?,\s*(.+)", t
        )
        if binder:
            universal, index, body = binder[1] == "forall", binder[2], binder[3]
            require(index != hole and index not in env, "shadowed_observation")
            _check_infix(body)
            if not universal:
                # A guard in only one disjunct cannot bound the existential.
                require(
                    not {"\\/", "->"}.intersection(_parts(body)),
                    "unguarded_observation",
                )
            pair = split_operator(body, " -> " if universal else " /\\ ")
            require(pair, "unbounded_observation")
            domain = self._interval(pair[0], index, closed)
            return _combine(
                universal,
                (
                    self._results(
                        pair[1], env | self._bind([index], [i]), owner, hole, depth + 1
                    )
                    for i in domain
                ),
            )
        _check_infix(t)
        parts = _parts(t)
        require(
            not {"->", "<->"}.intersection(parts), "unsupported_observation_connective"
        )
        for op in ("\\/", "/\\"):
            if op in parts:
                return _combine(
                    op == "/\\",
                    (
                        self._results(s, env, owner, hole, depth + 1)
                        for s in _split(t, " " + op + " ")
                    ),
                )
        if t.startswith("~"):
            result = self._results(t[1:], env, owner, hole, depth + 1)
            return _Results(not result.default, result.exceptions)
        for op in ("=", "<>"):
            if op in parts:
                left, right = split_operator(t, " " + op + " ")
                if unparen(right) == hole:
                    left, right = right, left
                if unparen(left) == hole:
                    value = closed(right)
                    require(type(value) is int, "open_observation_value")
                    return _Results(op == "<>", frozenset([value]))
        bit = closed(t)
        require(type(bit) is bool, "open_observation")
        return _Results(bit)

    def evaluate(self, key):
        found = re.fullmatch(
            r"([PN]):([A-Za-z_]\w{0,127})\(([0-9,\[\]?-]{1,4096})\)", key
        )
        if not found:
            return None
        kind, name, raw = found.groups()
        if raw.count("?") != (kind == "N"):
            return None
        args = json.loads("[" + raw.replace("?", "null") + "]")
        if not 1 <= len(args) <= 8 or any(
            v is not None
            and type(v) is not int
            and not (
                type(v) is list and len(v) <= 128 and all(type(i) is int for i in v)
            )
            for v in args
        ):
            return None
        if kind == "N":
            oracle = self._relations
            if not oracle.has(name):
                return None
            params, body = _header(name, oracle.commands[name])
            env = oracle._bind(params, args)
            hole = params[args.index(None)]
            del env[hole]
            oracle.steps = 0
            return oracle._results(body, env, name, hole, 0).nonzero()
        if not self.has(name):
            return None
        self.steps = 0
        result = self._call(name, args, 0)
        return result if type(result) is bool else None

    def answer(self, key):
        if key not in self.answers:
            try:
                self.answers[key] = self.evaluate(key)
            except (
                ValueError,
                TypeError,
                LookupError,
                ArithmeticError,
                JobError,
                OSError,
                RecursionError,
            ):
                self.answers[key] = None
        return {True: b"1", False: b"0", None: b"?"}[self.answers[key]]

    def serve(self, endpoint):
        try:
            with endpoint.makefile("rb") as reader:
                for _ in range(512):
                    line = reader.readline(4098)
                    if not line.endswith(b"\n") or len(line) > 4097:
                        break
                    endpoint.sendall(self.answer(line[:-1].decode("ascii")))
        except (OSError, UnicodeError):
            return


@lru_cache(maxsize=64)
def _declarations(raw):
    """Share only the immutable index, never name resolution or a call answer."""
    return tuple(
        (m[1], cmd.replace("[]", "nil"))
        for cmd in _normalized_commands(raw)
        if (m := re.match(r"(?:Definition|Fixpoint|Inductive) (\w+)\b", cmd))
    )


def _definitions(dependencies, field):
    commands = {}
    for dep in dependencies:
        raw = frozen_bytes(dep[field], dep["sha256"])
        for name, command in _declarations(raw):
            commands[name] = command if name not in commands else ""
    return commands


def definitions(manifest):
    return _definitions(manifest["coq_dependencies"], "staged")


@lru_cache(maxsize=16)
def callees(source, function):
    """Index the called contracts once across inference and both VC policies."""
    from .core import _consume_balanced, _function_definitions, _function_specs

    definition = next(_function_definitions(source, function), None)
    if definition is None:
        return "", ()
    code, _ = _consume_balanced(definition.string, definition.start("body"), "{", "}")
    names = dict.fromkeys(re.findall(r"\b([a-zA-Z_]\w*)\s*\(", code))
    return code, tuple(
        spec.body.partition("Ensure")[2]
        for name in names
        for spec in _function_specs(source, name)
    )


def prepare(manifest, source, function, signatures):
    props = {
        name
        for name, domain in signatures.producers.get("Prop", ())
        if domain and set(domain) <= {"Z", "list Z"}
    }
    if not props:
        return None
    # A relation on a returned integer or address may be introduced by
    # preprocessing. The instantiated request identifies its actual slot.
    if not any(
        name in props and "Z" in domain for name, domain in signatures.producers["Prop"]
    ):
        _, posts = callees(source, function)
        if not any(
            "||" in post and props.intersection(re.findall(r"\b(\w+)\s*\(", post))
            for post in posts
        ):
            return None
    commands = definitions(manifest)
    runtime = manifest.get("runtime_dependencies", ())
    return (
        GroundQueries(commands, runtime)
        if props.intersection(commands) or runtime
        else None
    )


@contextmanager
def channel(queries):
    """Keep query traffic out of stdout, stderr, resource files and argv data."""
    server, client = socket.socketpair()
    with server, client:
        worker = Thread(target=queries.serve, args=(server,), daemon=True)
        worker.start()
        try:
            yield client.fileno()
        finally:
            client.close()
            with suppress(OSError):
                server.shutdown(socket.SHUT_RDWR)
            worker.join()
