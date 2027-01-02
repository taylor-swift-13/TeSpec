"""Wall time saved by actual proof work within one arm of one job.

There is no credit for a hypothetical proof, an SMT result or a proof
from a previous run. Each compiler group has its usual limit on the
first pass. A second pass may spend only the unspent part of that sum.
"""

from contextlib import contextmanager
from time import monotonic_ns


def _elapsed_ms(start):
    # Always charge a fractional millisecond. Never round a balance up.
    return (monotonic_ns() - start + 999_999) // 1_000_000


class ProofCredits:
    def __init__(self, limit_ms):
        self.limit_ms = limit_ms
        self.balance_ms = 0
        self.events = []
        self._seen = set()

    def _start(self, name, phase):
        key = name, phase
        if key in self._seen:
            raise ValueError("duplicate proof charge")
        self._seen.add(key)

    def charge(self, name, phase, groups, start, *, earned=True):
        if not groups:
            return
        self._start(name, phase)
        cost = _elapsed_ms(start)
        cap = self.limit_ms * groups
        # Even if no time is transferable, keep any overrun as a debit.
        saved = cap - cost if earned else min(0, cap - cost)
        self.balance_ms += saved
        self.events.append(dict(id=name, phase=phase, groups=groups, cost_ms=cost,
                                saved_ms=saved, balance_ms=self.balance_ms))

    @contextmanager
    def reserve(self, name, groups, *, partitions=()):
        """Reserve all remaining groups together, settle once even on error."""
        if groups <= 0 or (partitions and (len(partitions) != groups
                                          or any(type(n) is not int or n < 1 for n in partitions))):
            raise ValueError("empty proof request")
        units = sum(partitions) if partitions else groups
        if units > groups and units * self.limit_ms > self.balance_ms:
            raise ValueError("unfunded proof subdivision")
        self._start(name, "retry")
        share = min(self.limit_ms, max(0, self.balance_ms) // units)
        if share < 1000:  # Ltac has integral-second timeouts.
            share = 0
        hold = share * units
        self.balance_ms -= hold
        event = dict(id=name, phase="retry", groups=groups, per_group_ms=share)
        if partitions:
            event["partitions"] = list(partitions)
        start = monotonic_ns()
        try:
            yield share
        finally:
            cost = _elapsed_ms(start) if hold else 0
            self.balance_ms += hold - cost
            self.events.append(dict(event, cost_ms=cost, balance_ms=self.balance_ms))

    def receipt(self):
        return dict(limit_ms=self.limit_ms, events=self.events, balance_ms=self.balance_ms)
