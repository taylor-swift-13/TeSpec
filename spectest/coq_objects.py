"""A bounded, process-private cache for compiled dependencies, never proofs of goals."""

import hashlib
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock

enabled = ContextVar("entry_dependencies", default=False)
_checked_objects = OrderedDict()
_objects_lock = Lock()
_MAX_BYTES = 32 * 1024**2


def dependency_key(qcip, prelude, compiler, pending, runtime_sources, runtime):
    """Use the logical load paths and contents, independent of staging order."""
    return (
        qcip,
        prelude,
        compiler["path"],
        compiler["sha256"],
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
        _checked_objects[key] = objects
        while (
            len(_checked_objects) > 8
            or sum(
                len(raw)
                for group in _checked_objects.values()
                for raw in group.values()
            )
            > _MAX_BYTES
        ):
            _checked_objects.popitem(last=False)


def restore(key, root):
    with _objects_lock:
        objects = _checked_objects.get(key)
        if objects:
            _checked_objects.move_to_end(key)
    if not objects:
        return False
    for path, data in objects.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(data)
    return True


@contextmanager
def entry_dependency_cache():
    """Permit reuse of audited, content-addressed dependencies, never goals."""
    token = enabled.set(True)
    try:
        yield
    finally:
        enabled.reset(token)
