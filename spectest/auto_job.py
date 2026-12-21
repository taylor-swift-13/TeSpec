"""Run one complete Auto job and retain the unmodified native report."""

import json
from pathlib import Path
import tempfile
import time

from . import auto_route
from .core import JobError, _run_job
from .auto_bound_entry import admit_entries
from .auto_original_arm import entry_dependency_cache
from .layout_job import prepare_auto_layout


def _unguarded_job(job, output):
    """Re-execute against the same bound libraries without projected rules."""
    plain = json.loads(job.read_bytes())
    for key in ("guard_projection", "auto_final_guard_check"):
        plain["field_layout_context"].pop(key, None)
    for key in ("source", "spec_file"):
        if plain.get(key):
            plain[key] = str((job.parent / plain[key]).resolve())
    output.mkdir(parents=True, exist_ok=True)
    fallback = output / "job.json"
    fallback.write_text(json.dumps(plain, indent=2) + "\n")
    return fallback


def execute_native(job, output, execute, *, guards):
    """Use one guard validation and retry policy, including measured route runs."""
    context = json.loads(job.read_bytes()).get("field_layout_context", {})
    guarded = guards and isinstance(context, dict) and context.get("auto_final_guard_check") is True
    directory = output / ("guarded/native" if guarded else "native")
    report, costs = execute(job, directory, "native")
    if not guarded:
        return report, costs
    failed = [c["id"] for c in report["results"] if c.get("reason") == "field_layout_context_mismatch"]
    if not failed:
        return report, costs
    fallback = _unguarded_job(job, output / "unguarded")
    retry, new_costs = execute(fallback, fallback.parent / "native", "unguarded-native")
    new_costs["guard_fallback"] = {"cases": failed, "previous": costs, "unguarded": dict(new_costs)}
    if costs:
        new_costs["wall_seconds"] += costs["wall_seconds"]
        new_costs["max_process_rss_kib"] = max(costs["max_process_rss_kib"], new_costs["max_process_rss_kib"])
    return retry, new_costs


def run_auto_job(job, output, smt_timeout_ms, rocq_timeout_ms):
    started = time.monotonic()
    if smt_timeout_ms is None:
        smt_timeout_ms = auto_route.DEFAULT_SMT_TIMEOUT_MS
    if rocq_timeout_ms is None:
        rocq_timeout_ms = auto_route.DEFAULT_ROCQ_TIMEOUT_MS
    auto_route.validate_timeouts(smt_timeout_ms, rocq_timeout_ms)
    output.mkdir(parents=True, exist_ok=True)
    try:
        layout = prepare_auto_layout(job, output / "layout")
    except JobError as error:
        # A missing compiler or an incompatible library must never be used to
        # interpret a field address. Keep native observations, skip refinement.
        layout = {"status": "unavailable", "error": str(error)}
    active = Path(layout.get("job", job))

    pending = {}

    def execute(path, folder, stage):
        pending.clear()
        attempts = pending if layout["status"] != "unavailable" else None
        return _run_job(path, folder, backend="native", entry_attempts=attempts), {}

    native, costs = execute_native(active, output, execute, guards=True)
    if "guard_fallback" in costs:
        layout["guard_fallback"] = costs["guard_fallback"]["cases"]

    evidence = output / "auto"
    if evidence.exists():
        evidence = Path(tempfile.mkdtemp(dir=output, prefix="auto-"))
    match_started = time.monotonic()
    with entry_dependency_cache():
        checked = admit_entries(native, pending, rocq_timeout_ms, output)
        match_seconds = time.monotonic() - match_started
        report = auto_route.run_auto(
            checked, evidence, timeout_ms=smt_timeout_ms, rocq_timeout_ms=rocq_timeout_ms,
            only_case_ids=set() if layout["status"] == "unavailable" else None,
        )
    report["native_report"] = native["report"]
    report["layout"] = layout
    summary = report["summary"]
    summary["native_seconds"] = native["summary"]["duration_seconds"]
    summary["entry_match_seconds"] = round(match_seconds, 6)
    summary["auto_seconds"] = summary["duration_seconds"] + match_seconds
    summary["duration_seconds"] = round(time.monotonic() - started, 6)
    path = output / "report.json"
    report["report"] = str(path)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report
