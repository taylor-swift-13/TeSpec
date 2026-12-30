"""Resource transfer and proof coverage for one fixed execution.

A transfer consumes one call requirement but can produce several continuations.
The inventory is provenance, never evidence of a logical implication. Only the
proof of the original assertion can justify using a candidate.
"""

from collections import Counter
from dataclasses import dataclass, field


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

    def discharge(self):
        if not self.pending:
            return
        from .auto_decide import prove_original_batch
        from .auto_decide_negative import refute_original_decide

        records = [r for r, _ in self.pending]
        diagnostics = [{} for _ in records]
        proofs = prove_original_batch(
            self.case, records, self.timeout_ms, diagnostics=diagnostics
        )
        if len(proofs) != len(records):
            raise ValueError("incomplete_original_proof_batch")
        for (record, prior), checked, positive in zip(
            self.pending, proofs, diagnostics, strict=True
        ):
            negative = {}
            expected = "VALID"
            if checked is None:
                expected = "INVALID"
                checked = refute_original_decide(
                    self.case, record, self.timeout_ms, diagnostics=negative
                )
            if checked is not None and (
                checked.get("status") != expected
                or checked.get("certificate") != "KERNEL_CHECKED"
                or checked.get("proof_roots") != record["vc"]["proof_roots"]
                or checked.get("goal_sha256") != self.case["vc"]["immutable_sha256"]["goal"]
            ):
                raise ValueError("foreign_resource_proof")
            if checked is None:
                prior["original_decision"] = {"proof": positive, "refutation": negative}
            else:
                reason = prior.get("reason")
                prior.clear()
                prior.update(checked, prior_reason=reason)
