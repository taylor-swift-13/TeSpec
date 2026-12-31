"""Compile identical Rocq requests once within a pair of executions.

A request denotes a complete Rocq compilation after staging and auditing the
inputs. No verdict, unsuccessful attempt, or proof from another job is used.
"""

import os
import time
from concurrent.futures import Future, TimeoutError
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from threading import Lock

_branch = ContextVar("paired_branch", default=None)
_entry = ContextVar("checking_precondition", default=False)


@contextmanager
def admission():
    token = _entry.set(True)
    try:
        yield
    finally:
        _entry.reset(token)


@dataclass(frozen=True)
class Original:
    roots: tuple
    sizes: tuple


@dataclass(frozen=True)
class Projection:
    """Only the quoted source is shared. Each consumer decodes fresh terms."""

    groups: tuple


def current(request=None):
    if (_entry.get() or isinstance(request, (Original, Projection))) and (
        (branch := _branch.get()) and branch[0].pid == os.getpid()
    ):
        return branch
    return None


class Admissions:
    """The two arms may arrive in either order, with independent deadlines."""

    def __init__(self):
        self.pid = os.getpid()
        self.lock = Lock()
        self.requests = {}

    @contextmanager
    def arm(self, name):
        token = _branch.set((self, name))
        try:
            yield
        finally:
            _branch.reset(token)

    def prove(self, arm, key, deadline, compile_checked):
        from .heap_encoding import Unsupported

        while True:
            if time.monotonic() >= deadline:
                raise Unsupported("original_proof_timeout")
            with self.lock:
                prior = self.requests.get(key)
                if prior is None:
                    job = Future()
                    self.requests[key] = arm, job
                    break
            owner, job = prior
            if owner == arm:
                # Independent retries and repeated binds in one arm do not
                # consume a previous answer.
                return compile_checked(), arm
            try:
                result = job.result(timeout=deadline - time.monotonic())
            except TimeoutError as error:
                raise Unsupported("original_proof_timeout") from error
            if result is not None and time.monotonic() < deadline:
                return result, owner
        try:
            result = compile_checked()
            if time.monotonic() >= deadline:
                raise Unsupported("original_proof_timeout")
        except BaseException:
            with self.lock:
                del self.requests[key]
            job.set_result(None)
            raise
        job.set_result(result)
        return result, arm
