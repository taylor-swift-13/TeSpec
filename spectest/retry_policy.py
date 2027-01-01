"""Avoid repeating a timed-out search when the statement itself fails policy."""

import json
import subprocess
from pathlib import Path
from time import monotonic_ns

from . import auto_decide as ad, goal_module
from .auto_definitions import frozen_bytes
from .auto_post_views import checked_sizes
from .certificates import assumption_audit_from_output, goal_interface
from .core import JobError
from .heap_encoding import Unsupported


def _outside(log):
    """Only an explicit foreign name counts. Ambiguous audits still get a retry."""
    try:
        ad._verified_assumptions(log, 1)
    except Unsupported as error:
        if str(error) == "original_decide_assumptions":
            _, report = log.split("TESPEC_DECIDE_ASSUMPTIONS\nTESPEC_DECIDE_ROOT 0\n")
            audit = report.split("TESPEC_LOCATE ")
            if [s.split("\n", 1)[0] for s in audit[1:]] != sorted(ad._ASSUMPTIONS):
                return []
            body = audit[0].strip()
            names, flags = assumption_audit_from_output(body)
            if body.startswith("Axioms:\n") and body.count("Axioms:") == 1 and not flags:
                # A different import might shorten a permitted name.
                return sorted(n for n in names if n.rsplit(".", 1)[-1] not in ad._ASSUMPTIONS)
    return []


def _probe(case, record, deadline):
    manifest = case["vc"]
    root, = record["vc"]["proof_roots"]
    frozen = json.loads(Path(manifest["manifest"]).read_bytes())
    if ({"manifest": manifest["manifest"], **frozen} != manifest
            or record["layout"] != manifest["target_layout"] or checked_sizes(case)):
        return
    sha = manifest["immutable_sha256"]["goal"]
    raw = frozen_bytes(manifest["files"]["goal"], sha)
    if (goal_module.worth_sharing(len(raw), 1)
            or dict(goal_interface(raw.decode())).get("proof_of_" + root) != root):
        return
    # Print Assumptions traverses the declared type as well as the body.
    # This identity mentions the original P and requires no proof of P.
    suffix = ad._audited_program("\nModule TeSpecAutoDecide.\n", [
        f"Definition checked_0 : ({root} -> {root}) := fun h => h.\n"
    ], 1)
    compiler = {}
    log = ad._compile_original(manifest, None, raw, suffix, deadline, compiler_evidence=compiler)
    if outside := _outside(log):
        return dict(reason="original_statement_outside_policy", outside=outside,
                    root=root, goal_sha256=sha, compiler_sha256=compiler["sha256"])


def retry_budget(case, gaps, limit_ms, notes):
    """Charge a bounded probe against an existing single-root reservation only."""
    if limit_ms < 8000 or len(gaps) != 1:
        return limit_ms
    record, prior = gaps[0]
    manifest = case["vc"]
    roots = record["vc"].get("proof_roots")
    # Preserve parametric contexts, generated declarations and guarded rechecks.
    if (prior["original_decision"]["proof"]["reason"] != "timeout"
            or record.get("check_mode") not in {"exact", "frame"}
            or not ad._valid_roots(roots) or len(roots) != 1
            or not manifest.get("coq_dependencies") or manifest.get("generated_coq_dependencies")
            or manifest.get("opaque_imports") or case.get("auto_guard_recheck")):
        return limit_ms
    start = monotonic_ns()
    try:
        # Use at most a quarter of the reservation, capped at three seconds.
        probe_ms = min(3000, limit_ms // 4)
        blocked = _probe(case, record, start / 1e9 + probe_ms / 1000)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, JobError,
            subprocess.SubprocessError):
        blocked = None
    remaining = limit_ms - (monotonic_ns() - start + 999_999) // 1_000_000
    if blocked or remaining <= 0:
        notes[0].update(blocked or dict(reason="group_budget_exhausted_before_start"))
        return 0
    return remaining
