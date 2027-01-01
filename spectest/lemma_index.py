"""Rank visible Rocq declarations for a QCP goal, before any search cutoff.

Only the order changes. Qualification, proof construction and the kernel
check all use the original declarations. The cache contains syntax alone.
"""

import re
from collections import Counter
from functools import lru_cache

from .auto_definitions import split_operator, unparen
from .core import JobError
from .heap_encoding import Unsupported
from .rocq_predicates import _application_parts

_ID = r"[A-Za-z_]\w*'*"
_CALL = re.compile(rf"\b({_ID})\s*\(")
_HEAD = re.compile(rf"@?(?:{_ID}\.)*({_ID})(?=\s|\(|$)")
_NAMES = re.compile(rf"\b{_ID}")
_STRING = re.compile(r'"(?:[^"]|"")*"')
_TYPE = re.compile(r"\{[^{}]*\}")


def applied_symbols(terms):
    """Read both f(x) and f{type,...}(x), ignoring calls inside type arguments."""
    text = _STRING.sub(" ", terms)
    for _ in range(16):
        if "{" not in text:
            break
        text, removed = _TYPE.subn(" ", text)
        if not removed:
            break
    return set(_CALL.findall(text))


def _head(term):
    """An infix equality mentions a function but does not prove its graph."""
    parts = _application_parts(term)
    if not parts or any(x in {"=", "<>", "<", ">", "<=", ">=", "<->", "/\\", "\\/", "**"}
                        for x in parts[1:]):
        return None
    head = _HEAD.match(unparen(parts[0]))
    return head[1] if head else None


@lru_cache(maxsize=4096)
def _signature(statement):
    """Conservatively peel the common outer quantified implication syntax."""
    if len(statement) > 8192:
        return None
    try:
        body = _STRING.sub(" ", statement.strip().lstrip(":").strip())
        premises = set()
        inputs = set()
        for _ in range(32):
            body = unparen(body)
            if body.startswith("forall "):
                binder = split_operator(body, ",")
                if not binder:
                    return None
                body = binder[1]
                continue
            pair = split_operator(body, "->") or split_operator(body, "|--")
            if not pair:
                return _head(body), frozenset(_NAMES.findall(body)), frozenset(premises), frozenset(inputs)
            premise, body = pair
            if premise.endswith("<"):  # A biconditional is not an implication.
                return None
            if name := _head(unparen(premise)):
                premises.add(name)
            inputs.update(_NAMES.findall(premise))
    except (JobError, Unsupported):
        return None


@lru_cache(maxsize=4096)
def _mentions(statement):
    return frozenset(_NAMES.findall(_STRING.sub(" ", statement)))


def ranked(steps, goal, path):
    """Prefer a rule producing the requested head from available premises.

    For higher-order rules the outer relation can be the same on many
    declarations. Compare operation symbols in its arguments separately,
    using inverse document frequency to discount common vocabulary.
    """
    steps = list(steps)
    wanted = applied_symbols(goal)
    if len(steps) < 2 or not wanted:
        return steps
    present = applied_symbols(path)
    signatures = [_signature(s) for _, s in steps]
    frequency = Counter(name for sig in signatures if sig for name in sig[1] | sig[3])

    def weight(names):
        return sum(1 / frequency[n] for n in sorted(names))

    def key(sig):
        if sig is None:
            return (False, False, 0, 0)
        head, outputs, premises, inputs = sig
        return (head in wanted, bool(premises & present),
                weight(outputs & wanted), weight(inputs & present))

    priority = sorted(range(len(steps)), key=lambda i: key(signatures[i]), reverse=True)
    # For large libraries, leave room for lemmas about side conditions.
    # Alternate direct producers with declarations mentioning the same
    # explicit operations or type constructors in visibility order.
    mentions = set(_CALL.findall(_STRING.sub(" ", goal + " " + path)))
    if not mentions or len(steps) <= 28:
        return [steps[i] for i in priority]
    auxiliary = (i for i, (_, statement) in enumerate(steps)
                 if signatures[i] and not mentions.isdisjoint(_mentions(statement)))
    order = {}
    for i in priority:
        if i in order:
            continue
        order[i] = None
        for j in auxiliary:
            if j not in order:
                order[j] = None
                break
    return [steps[i] for i in order]
