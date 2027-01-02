"""Avoid searching a statement whose own assumptions fail the proof policy."""

import json
import re
import subprocess
from hashlib import sha256
from pathlib import Path
from time import monotonic_ns

from . import auto_decide as ad, goal_module
from .auto_definitions import frozen_bytes
from .auto_post_views import checked_sizes
from .certificates import assumption_audit_from_output, goal_interface
from .core import JobError
from .heap_encoding import Unsupported


class StatementOutsidePolicy(Unsupported):
    """A checked dependency diagnostic, never a decision about the root."""

    def __init__(self, evidence):
        super().__init__(evidence["reason"])
        self.evidence = evidence


def _at_risk(manifest, raw, root):
    """Only a scheduling hint. Imports alone say nothing about a particular VC."""
    from .auto_imported_facts import _module_index, _outer_declarations
    from .auto_root_witnesses import root_bodies

    deps = manifest.get("coq_dependencies", ())
    if not deps and b"%R" not in raw:
        return False
    body = root_bodies(raw, [root]).get(root, "")
    if "%R" in body:
        return True
    # Follow references through transparent definitions. Abstract declarations
    # and real literals may introduce obligations absent from the printed goal.
    sources = [frozen_bytes(d["staged"], d["sha256"]) for d in deps]
    markers = (b"Parameter", b"Axiom", b"%R")
    if not any(m in source for source in sources for m in markers):
        return False
    graph, suspects = {}, set()
    for source in sources:
        for name, references in _module_index(source)[0].items():
            graph.setdefault(name, set()).update(references)
        for command in _outer_declarations(source):
            decl = re.match(r"(?:Parameter|Axiom)\s+(\w+)", command)
            if decl or ("%R" in command and
                        (decl := re.match(r"(?:Definition|Fixpoint)\s+(\w+)", command))):
                suspects.add(decl[1])
    seen, todo = set(), set(re.findall(r"\b\w+\b", body))
    while todo:
        if todo & suspects:
            return True
        seen.update(todo)
        todo = set().union(*(graph[n] for n in todo if n in graph)) - seen
    return False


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


def _probe(case, record, deadline, *, receipt=None):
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
        if receipt is not None:
            receipt.update(program_sha256=sha256(suffix.encode()).hexdigest(),
                           audit_sha256=sha256(log.encode()).hexdigest())
        return dict(reason="original_statement_outside_policy", outside=outside,
                    root=root, goal_sha256=sha, compiler_sha256=compiler["sha256"])


def preflight(case, record, deadline, *, raw=None):
    """Spend part of the original deadline. Only a complete negative audit stops search."""
    start = monotonic_ns()
    remaining = int((deadline - start / 1e9) * 1000)
    if remaining < 8000 or case.get("entry_scope") or case.get("auto_guard_recheck"):
        return
    limit = min(3000, remaining // 4)
    end = start + limit * 1_000_000
    try:
        manifest = case["vc"]
        roots = record["vc"]["proof_roots"]
        if (manifest.get("generated_coq_dependencies") or manifest.get("opaque_imports")
                or not ad._valid_roots(roots) or len(roots) != 1):
            return
        if raw is None:
            raw = frozen_bytes(manifest["files"]["goal"], manifest["immutable_sha256"]["goal"])
        if goal_module.worth_sharing(len(raw), 1) or not _at_risk(manifest, raw, roots[0]):
            return
        receipt = {}
        blocked = _probe(case, record, end / 1e9, receipt=receipt)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, JobError,
            subprocess.SubprocessError):
        return
    stop = monotonic_ns()
    if blocked and stop <= end:
        receipt.update(limit_ms=limit, cost_ms=(stop - start + 999_999) // 1_000_000)
        raise StatementOutsidePolicy(dict(blocked, preflight=receipt))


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
