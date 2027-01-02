"""Resource transfer and proof coverage for one fixed execution.

A transfer consumes one call requirement but can produce several continuations.
The inventory is provenance, never evidence of a logical implication. Only the
proof of the original assertion can justify using a candidate.
"""

from collections import Counter
from contextlib import nullcontext
from dataclasses import dataclass, field
from time import monotonic, monotonic_ns


def valid_transfers(calls, states, transfers):
    """Check the partition of symbolic successors by invocation and callee."""
    if not isinstance(transfers, list):
        return False
    used = Counter()
    total = 0
    counts = {"line", "opened", "surviving", "required", "frame", "observed", "inferred"}
    fields = counts | {"function", "cell_view"}
    for t in transfers:
        if not isinstance(t, dict) or t.keys() != fields:
            return False
        if type(t["cell_view"]) is not bool or not isinstance(t["function"], str):
            return False
        if any(type(t[k]) is not int or t[k] < 0 for k in counts):
            return False
        if not 0 < t["surviving"] <= t["opened"]:
            return False
        used[t["function"]] += 1
        total += t["surviving"]
    return used == calls and total == states


def valid_accounting(events, transfers):
    """Check the executor's two independent views of symbolic calls."""
    if not isinstance(events, list):
        return False
    calls, states = Counter(), 0
    for event in events:
        if not isinstance(event, dict):
            return False
        kind = event.get("kind")
        if kind not in ("contract-use", "contract_state_symbolic"):
            continue
        name, count = event.get("function"), event.get("count")
        if not isinstance(name, str) or not name or type(count) is not int or count <= 0:
            return False
        if kind == "contract-use":
            if name in calls:
                return False
            calls[name] = count
        elif name != "contract" or states:
            return False
        else:
            states = count
    return valid_transfers(calls, states, transfers)


def _prove_with_slack(case, records, timeout_ms, diagnostics):
    """Reinvest unspent group time once, only after a productive checkpoint."""
    from .auto_decide import last_attempt, proof_group, prove_original_batch

    groups = [proof_group(r) for r in records]
    deadline = monotonic() + len(set(groups) - {None}) * timeout_ms / 1000
    proofs = prove_original_batch(case, records, timeout_ms, diagnostics=diagnostics)
    if len(proofs) != len(records):
        raise ValueError("incomplete_original_proof_batch")
    gaps = [i for i, proof in enumerate(proofs) if proof is None]
    if not gaps or any(diagnostics[i].get("reason") != "batch_open_root" for i in gaps):
        return proofs
    # Each productive group gets one equal share of the unused wall
    # budget. A second unfinished group must not suppress the first, or
    # give every group a fresh allowance. Preserve the order of roots.
    unfinished = {groups[i] for i in gaps}
    productive = {groups[i] for i, proof in enumerate(proofs) if proof is not None}
    if None in unfinished or not unfinished <= productive:
        return proofs
    available = int((deadline - monotonic()) * 1000)
    remaining = min(timeout_ms, available // len(unfinished))
    if remaining < 1000:
        return proofs
    notes = [{} for _ in gaps]
    with last_attempt():
        extra = prove_original_batch(case, [records[i] for i in gaps], remaining,
                                     diagnostics=notes, declarations=records)
    for i, proof, note in zip(gaps, extra, notes, strict=True):
        if proof is not None:
            proofs[i] = dict(proof, recovered_with_slack_ms=remaining)
        else:
            diagnostics[i]["slack_attempt"] = dict(note, budget_ms=remaining)
    return proofs


def retry_groups(records, balance_ms, limit_ms):
    """Bisect expensive groups while each new checkpoint is fully funded.

    The unit is one original VC, including all its roots. Preserve the order
    within a kind. Splitting a single VC or pooling budgets across arms would
    make the proof and its charge refer to different obligations.
    """
    from .auto_decide import checkpoint_width, proof_group

    groups = {}
    for i, record in enumerate(records):
        key = proof_group(record)
        if key is None:
            raise ValueError("unbound_retry_roots")
        groups.setdefault(key, []).append(i)
    width = max(1, (checkpoint_width(limit_ms) or 1) // 2)
    packets = [[ids] for ids in groups.values()]
    # One split makes a previously interrupted batch smaller even when the
    # original root count already fit the ordinary checkpoint width.
    for _ in range(min(len(records), balance_ms // limit_ms) - len(groups)):
        choices = ((parts, j, len(ids)) for parts in packets for j, ids in enumerate(parts)
                   if len(ids) > 1 and (len(parts) == 1 or len(ids) > width))
        largest = max(choices, key=lambda item: item[2], default=None)
        if largest is None:
            break
        parts, j, size = largest
        ids = parts[j]
        parts[j:j + 1] = [ids[:size // 2], ids[size // 2:]]
    return packets


@dataclass
class Residuals:
    """Keep candidates local to their VC. Share the compiler, never its verdict."""

    case: dict
    timeout_ms: int
    pending: list = field(default_factory=list)

    def defer(self, record, decision):
        # Do not mutate a solver/cache result shared by distinct occurrences.
        proposal = dict(decision)
        self.pending.append((record, proposal))
        return proposal

    def _check(self, record, checked, expected):
        if (checked.get("status") != expected
                or checked.get("certificate") != "KERNEL_CHECKED"
                or checked.get("proof_roots") != record["vc"]["proof_roots"]
                or checked.get("goal_sha256") != self.case["vc"]["immutable_sha256"]["goal"]):
            raise ValueError("foreign_resource_proof")

    def discharge(self, *, proving=nullcontext, credits=None):
        if not self.pending:
            return
        from .auto_decide import proof_group
        from .auto_decide_negative import refute_original_decide

        records = [r for r, _ in self.pending]
        diagnostics = [{} for _ in records]
        with proving():
            start = monotonic_ns()
            proofs = _prove_with_slack(self.case, records, self.timeout_ms, diagnostics)
            for record, proof in zip(records, proofs, strict=True):
                if proof is not None:
                    self._check(record, proof, "VALID")
            if credits is not None:
                groups = {proof_group(r) for r in records} - {None}
                credits.charge(self.case["id"], "positive", len(groups), start,
                               earned=all(p is not None for p in proofs))
        for (record, prior), checked, positive in zip(
            self.pending, proofs, diagnostics, strict=True
        ):
            negative = {}
            if checked is None:
                checked = refute_original_decide(
                    self.case, record, self.timeout_ms, diagnostics=negative
                )
                if checked is not None:
                    self._check(record, checked, "INVALID")
            if checked is None:
                prior["original_decision"] = {"proof": positive, "refutation": negative}
            else:
                reason = prior.get("reason")
                prior.clear()
                prior.update(checked, prior_reason=reason)

    def interrupted(self, records):
        """Return the price of a whole remaining call, or no eligible retry."""
        from .auto_decide import proof_group

        pending = {id(d) for _, d in self.pending}
        if any(d.get("status") != "VALID" and
               (d.get("status") != "UNKNOWN" or id(d) not in pending)
               for _, _, d in records):
            return None
        interrupted, open_roots, completed, progressed = set(), set(), set(), set()
        roots = set()
        for r, d in self.pending:
            group = proof_group(r)
            if d["status"] == "VALID":
                completed.add(group)
                if d.get("recovered_with_slack_ms"):
                    progressed.add(group)
                continue
            attempt = d.get("original_decision", {}).get("proof", {})
            latest = attempt.get("slack_attempt", attempt)
            reason = latest.get("reason")
            if group is None or any(a.get("abstract_context") or a.get("outside")
                                    for a in (attempt, latest)):
                return None
            if reason in {"timeout", "group_budget_exhausted_before_start"}:
                interrupted.add(group)
            elif reason == "batch_open_root":
                open_roots.add(group)
            else:
                return None
            roots.update(r["vc"]["proof_roots"])
        if (interrupted or open_roots & progressed) and open_roots <= completed:
            return len(interrupted | open_roots), len(roots)

    def resume(self, credits, groups, *, proving=nullcontext):
        """Recheck only interrupted obligations on their original frozen inputs."""
        from .auto_decide import last_attempt, prove_original_batch
        from .retry_policy import retry_budget

        gaps = [(r, d) for r, d in self.pending if d["status"] == "UNKNOWN"]
        records = [r for r, _ in gaps]
        packets = retry_groups(records, credits.balance_ms, credits.limit_ms)
        if len(packets) != groups:
            raise ValueError("changed retry group count")
        counts = [len(parts) for parts in packets]
        with proving(), credits.reserve(self.case["id"], groups, partitions=counts) as limit:
            if not limit:
                return
            notes = [{} for _ in gaps]
            remaining = retry_budget(self.case, gaps, limit, notes)
            proofs = [None] * len(gaps)
            if remaining:
                scope = [r for r, _ in self.pending]
                with last_attempt():
                    for parts in packets:
                        for ids in parts:
                            new = prove_original_batch(
                                self.case, [records[i] for i in ids], remaining,
                                diagnostics=[notes[i] for i in ids],
                                **({"declarations": scope} if len(ids) < len(scope) else {}),
                            )
                            for i, result in zip(ids, new, strict=True):
                                proofs[i] = result
        for (record, prior), checked, note in zip(gaps, proofs, notes, strict=True):
            first = prior["original_decision"]["proof"]
            if checked is None:
                first["credit_attempt"] = dict(note, budget_ms=limit)
                continue
            self._check(record, checked, "VALID")
            reason = prior.get("reason")
            prior.clear()
            prior.update(checked, prior_reason=reason, first_proof=first,
                         recovered_with_credit_ms=limit)
