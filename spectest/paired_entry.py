"""Compile identical Rocq requests once within a pair of executions.

A request denotes a complete Rocq compilation after staging and auditing the
inputs. Only a complete result or a located refusal of a read-only quotation
can be shared. A failed build, audit or proof always remains retryable.
"""

import os
import re
import time
from concurrent.futures import Future, TimeoutError
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from threading import Lock

_branch = ContextVar("paired_branch", default=None)
_entry = ContextVar("checking_precondition", default=False)
_loop_retry = ContextVar("loop_retry", default=False)


@contextmanager
def loop_retry():
    """Share the reduced retry timeout across native attempts for one input."""
    token = _loop_retry.set(True)
    try:
        yield
    finally:
        _loop_retry.reset(token)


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
    """Share an audited transcript or a located diagnostic, never a solver term."""

    groups: tuple

    @staticmethod
    def command(i, name):
        return (f'Goal {name}. Proof. unfold {name}. idtac "ROOT_{i}". '
                f'tsp_root. idtac "END_{i}". Abort.\n')

    def refusal(self, failure, path, program, boundary):
        """Recognize a located refusal from the generated Abort-only probe.

        No partial projection is returned. All other compiler errors, missing
        markers, resource failures and unsupported diagnostics stay private.
        """
        if (failure.returncode != 1 or not isinstance(failure.stdout, bytes)
                or not isinstance(failure.stderr, bytes)):
            return
        where = re.fullmatch(
            rb'File "' + re.escape(os.fsencode(path))
            + rb'", line (\d{1,7}), characters (\d{1,5})-(\d{1,5}):\nError: '
              rb'(No applicable tactic\.|'
              # A quotation can introduce guards and integer witnesses before
              # reaching a non-integer binder. Accept only the projector's
              # generated context lines, never arbitrary compiler diagnostics.
              rb'(?:In environment\n(?:tespecH\d* : (?:[\w ()+*/=<>-]|::)+\n|'
              rb'tespecE\d* := \?tespecE\d* : Z\n){1,24})?'
              rb'Unable to unify "[^"\n]+" with "Z"\.)\n+',
            failure.stderr,
        )
        if not where:
            return
        line, start, end = map(int, where.groups()[:3])
        tags = re.findall(rb"(?m)^(ROOT|END)_(\d+)$", failure.stdout)
        names = [n for g in self.groups for n in g]
        i = len(tags) // 2
        if i >= len(names) or tags != [
            (tag, str(j).encode()) for j in range(i) for tag in (b"ROOT", b"END")
        ] + [(b"ROOT", str(i).encode())]:
            return
        cmd = self.command(i, names[i]).encode()
        pos = program.find(cmd, boundary)
        detail = " ".join(where[4].decode(errors="replace").split())
        if (pos > 0 and program[pos - 1] == 10
                and line == 1 + program.count(b"\n", 0, pos)
                and cmd[start:end] == b"tsp_root" and len(detail) <= 300):
            return Refusal(i, detail)


@dataclass(frozen=True)
class Refusal:
    index: int
    detail: str


class Unquotable(Exception):
    """Diagnostic only. No quotation transcript is available."""


def active_pair():
    branch = _branch.get()
    if branch and branch[0].pid == os.getpid():
        return branch
    return None


def native_ledger():
    """Accumulate execution time across all admission and import retries."""
    branch = active_pair()
    if not branch:
        return {}, False
    pair, arm = branch
    with pair.lock:
        return pair.native_charges.setdefault(arm, {}), pair.share_native_timeout


def current(request=None):
    if _entry.get() or isinstance(request, (Original, Projection)):
        return active_pair()
    return None


class Admissions:
    """The two arms may arrive in either order, with independent deadlines."""

    def __init__(self):
        self.pid = os.getpid()
        self.lock = Lock()
        self.requests = {}
        self.compiler_lock = Lock()
        self.compiler = None
        # Capture in the caller before handing off the arms to worker threads.
        self.share_native_timeout = _loop_retry.get()
        self.native_charges = {}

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
