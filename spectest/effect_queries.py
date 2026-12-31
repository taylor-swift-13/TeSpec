"""Propose truth values for ground conjuncts requested during a QCP call.

The controller only supplies bits. The executor keeps the original terms
and emits a separate VC for every symbolic successor it excludes.
"""

import json
import re
import socket
from contextlib import contextmanager, suppress
from functools import lru_cache
from threading import Thread

from .auto_definitions import frozen_bytes, unparen
from .contract_folds import Folds
from .errors import JobError
from .predicate_imports import _normalized_commands


class GroundQueries(Folds):
    def __init__(self, commands):
        super().__init__(commands, {})
        self.answers = {}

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

    def evaluate(self, key):
        found = re.fullmatch(r"P:([A-Za-z_]\w{0,127})\(([0-9,\[\]-]{1,4096})\)", key)
        if not found or not self.has(found[1]):
            return None
        args = json.loads("[" + found[2] + "]")
        if not 1 <= len(args) <= 8 or any(
            type(v) is not int
            and not (
                type(v) is list and len(v) <= 128 and all(type(i) is int for i in v)
            )
            for v in args
        ):
            return None
        self.steps = 0
        result = self._call(found[1], args, 0)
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


def definitions(manifest):
    commands = {}
    for dep in manifest["coq_dependencies"]:
        raw = frozen_bytes(dep["staged"], dep["sha256"])
        for cmd in _normalized_commands(raw):
            m = re.match(r"(?:Definition|Fixpoint|Inductive) (\w+)\b", cmd)
            if m:
                commands[m[1]] = (
                    cmd.replace("[]", "nil") if m[1] not in commands else ""
                )
    return commands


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
    _, posts = callees(source, function)
    if not any(
        "||" in post and props.intersection(re.findall(r"\b(\w+)\s*\(", post))
        for post in posts
    ):
        return None
    commands = definitions(manifest)
    return GroundQueries(commands) if props.intersection(commands) else None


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
