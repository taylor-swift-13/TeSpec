"""Inspect sac's symbolic VC output directly, before TeSpec selects an entry."""

import json
import subprocess

from spectest import core


def symbolic_case(path, folder, job, *, query_only=False):
    """Exercise raw symbolic witnesses, including intentionally open C inputs."""
    folder.mkdir(parents=True, exist_ok=True)
    function = job["function"]
    config = core._parse_qcp_config(job, path.parent, path.parent)
    (case,) = core._job_bind_cases(job)
    source = path.read_text()
    signatures = core.source_with_local_includes(
        path, config.include_dirs, primary_source=source
    )
    selected = case.spec
    if case.values or case.arguments:
        source, selected = core.specialize_entry_source(
            source,
            function,
            case.values,
            case.spec,
            argument_bindings=case.arguments,
            type_bindings=case.types,
            signature_source=signatures,
        )
    annotation, guards = core.prepared_guard_activation(
        job, core._sha256(config.binary)
    )
    generated = folder / "specialized.c"
    generated.write_text(core._relocate_strategy_includes(source, path) + annotation)
    vc = folder / "vc"
    command = core._qcp_command(config, generated, function, selected, vc) + guards
    if query_only:
        # Inspect the original open branch queries and scheduling counters
        # without exporting the symbolic heap as a Rocq proof project.
        command.append("--no-coq-gen")
    proc = subprocess.run(
        command, capture_output=True, text=True, timeout=config.timeout_seconds
    )
    stdout = folder / "executor.json"
    stdout.write_text(proc.stdout)
    if query_only:
        # Count unresolved JSON obligations directly. This test receives no
        # proof files and its report cannot be used as a TeSpec proof input.
        raw = json.loads(proc.stdout)["spec_test"]
        manifest = {
            "status": "native_queries_only",
            "residual_goals": sum(
                vc["status"] == "UNKNOWN" for vc in raw["vc_results"]
            ),
        }
    else:
        manifest = core._write_vc_manifest(
            vc,
            generated,
            path,
            config.qcip_root,
            function,
            case.case_id,
            signatures,
            executor_output=proc.stdout,
            include_dirs=config.include_dirs,
            opaque_imports=job.get("field_layout_context", {}).get("opaque_imports"),
        )
    result = core._executor_result(
        proc.stdout,
        proc.returncode,
        manifest,
        expected_strategy=config.execution_strategy,
        expected_vcs=(config.call_vc, config.assertion_vc, config.invariant_vc),
    )
    return dict(
        result,
        id=case.case_id,
        arguments=case.arguments,
        bindings=case.values,
        type_bindings=case.types,
        spec=case.spec,
        vc=manifest,
        command=command,
        generated_source=str(generated),
        generated_source_sha256=core._sha256(generated),
        stdout=str(stdout),
        returncode=proc.returncode,
    )
