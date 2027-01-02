"""A bounded, process-private cache for compiled dependencies, never proofs of goals."""

import hashlib
import os
import time
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Event, Lock

enabled = ContextVar("entry_dependencies", default=False)
_checked_objects = OrderedDict()
_objects_lock = Lock()
_building = {}
_MAX_BYTES = 32 * 1024**2


def _after_fork():
    # A parent thread holding a lock or building a dependency does not exist
    # in the child. Start a fresh process-private store and wait queue.
    global _objects_lock, _building, _checked_objects
    _objects_lock = Lock()
    _building = {}
    _checked_objects = OrderedDict()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_after_fork)


def runtime_prefix(prerequisites, runtime):
    """A proper closed subgraph with no immediately ready local module.

    All initially ready sources belong to the runtime. When cold, this
    barrier can defer local modules waiting on just part of the runtime.
    """
    names = frozenset(runtime)
    local = prerequisites.keys() - names
    return bool(names and local and names < prerequisites.keys()
                and all(prerequisites[n] <= names for n in names)
                and all(prerequisites[n] for n in local))


def dependency_key(qcip, prelude, compiler, pending, runtime_sources, runtime):
    """Use the logical load paths and contents, independent of staging order."""
    return (
        qcip,
        prelude,
        compiler["path"],
        compiler["sha256"],
        compiler.get("version"),
        compiler.get("environment_sha256"),
        tuple(
            sorted(
                (name, hashlib.sha256(data).digest()) for name, data in pending.items()
            )
        ),
        tuple(sorted(runtime_sources)),
        tuple(
            sorted((d["module"], d["sha256"], d["compiled_sha256"]) for d in runtime)
        ),
    )


def remember(key, root, paths):
    """Process-private byte cache. Never load objects from a previous report."""
    if sum((root / path).stat().st_size for path in paths) > _MAX_BYTES:
        return
    objects = {path: (root / path).read_bytes() for path in paths}
    with _objects_lock:
        # A prefix and several complete closures often contain the same .vo.
        # Intern bytes only *after* the caller's audit. A hit still requires
        # the full context key. No object can satisfy an unseen dependency.
        shared = {raw: raw for group in _checked_objects.values() for raw in group.values()}
        _checked_objects[key] = {
            path: shared.setdefault(raw, raw) for path, raw in objects.items()
        }
        _checked_objects.move_to_end(key)
        while len(_checked_objects) > 64 or sum(map(len, shared)) > _MAX_BYTES:
            _checked_objects.popitem(last=False)
            shared = {raw for group in _checked_objects.values() for raw in group.values()}


def restore(key, root):
    with _objects_lock:
        objects = _checked_objects.get(key)
        if objects is not None:
            _checked_objects.move_to_end(key)
    if objects is None:
        return False
    for path, data in objects.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(data)
    return True


@contextmanager
def checked_build(key, root, paths, deadline):
    """Linearize builds of one closure, with no lock held during compilation.

    The caller audits the build before leaving the block. Exceptions publish
    nothing. Waiters have their own deadlines and can retry failed builds.
    Empty path sets record only a successful, closed namespace probe.
    """
    if key is None:
        yield False
        return
    from .heap_encoding import Unsupported

    while True:
        with _objects_lock:
            event = _building.get(key)
            if event is None:
                _building[key] = event = Event()
                break
        if not event.wait(deadline - time.monotonic()):
            raise Unsupported("original_proof_timeout")
    try:
        if time.monotonic() >= deadline:
            raise Unsupported("original_proof_timeout")
        hit = restore(key, root)
        yield hit
        if not hit:
            remember(key, root, paths)
    finally:
        with _objects_lock:
            del _building[key]
            event.set()


@contextmanager
def entry_dependency_cache():
    """Permit reuse of audited, content-addressed dependencies, never goals."""
    token = enabled.set(True)
    try:
        yield
    finally:
        enabled.reset(token)
