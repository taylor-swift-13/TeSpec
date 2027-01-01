#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project_root="$(cd "$script_dir/.." && pwd)"
qcp_source=${QCP_SOURCE_DIR:-"$project_root/../sac_c_parser"}
build_dir=${QCP_BUILD_DIR:-"$qcp_source/build-spectest-tool"}
install_path=${QCP_SPECTEST_BINARY:-"$project_root/bin/tespec-symexec"}
if [[ ! -f "$qcp_source/CMakeLists.txt" || ! -f "$qcp_source/smt_solver/CMakeLists.txt" ]]; then
  echo "A sac checkout with its current SMT submodule is required: $qcp_source" >&2
  exit 2
fi

# Build the supplied checkout. Do not patch or switch its SMT submodule.
cmake -S "$qcp_source" -B "$build_dir" -DCMAKE_BUILD_TYPE="${QCP_BUILD_TYPE:-Release}"
cmake --build "$build_dir" --target symexec -j"${QCP_BUILD_JOBS:-2}"
# Refuse a plain upstream executor that lacks the teSpec binary interface.
python3 - "$build_dir/symexec" <<'PYCHECK'
from pathlib import Path
import sys
payload = Path(sys.argv[1]).read_bytes()
required = (b"--spec-test-contract", b"sac-contract/v1", b"--spec-test", b"--execution-strategy", b"copy-only/v1",
            b"post-execution-witness-smt/v1", b"modular-symbolic/v1",
            b"inline-with-symbolic-contracts", b"contract-symbolic/v1",
            b"missing_read_permission", b"missing_write_permission",
            b"uninitialized_read", b"missing_call_permission",
            b"unresolved_call_permission", b"--concrete-instance",
            b"sac-concrete-instance/v1", b"--concrete-entry",
            b"checked-effects/v2", b"inline-with-concrete-models",
            b"--entry-cells", b"--effect-values", b"TESPEC_WORD", b"layout_id", b"post_guard_vc",
            b"--call-vc", b"--assertion-vc", b"--invariant-vc", b"predicate_view", b"modular-loop-frontier", b"resource_transfers")
missing = [item.decode() for item in required if item not in payload]
if missing:
    raise SystemExit("Executor lacks required teSpec capabilities: " + ", ".join(missing))
PYCHECK
mkdir -p "$(dirname "$install_path")"
install -m 0755 "$build_dir/symexec" "$install_path"

python3 - "$qcp_source" "$install_path" "$build_dir" <<'PYMETA'
import hashlib
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

source = Path(sys.argv[1]).resolve()
binary = Path(sys.argv[2]).resolve()
cache = (Path(sys.argv[3]) / "CMakeCache.txt").read_text()
build_type = next((line.split("=", 1)[1] for line in cache.splitlines()
                   if line.startswith("CMAKE_BUILD_TYPE:STRING=")), None)
zig_target = next((line.split("=", 1)[1] for line in cache.splitlines()
                   if line.startswith("ZIG_TARGET:STRING=")), None)
def git(root, *args):
    run = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return run.stdout.strip() if run.returncode == 0 else None
metadata = {
    "schema": "tespec-executor-build/v1",
    "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
    "build_type": build_type,
    "source_worktree": str(source),
    "built_utc": datetime.now(timezone.utc).isoformat(),
    "sac_revision": git(source, "rev-parse", "HEAD"),
    "sac_branch": git(source, "branch", "--show-current"),
    "sac_master_base": git(source, "merge-base", "HEAD", "origin/master"),
    "smt_revision": git(source / "smt_solver", "rev-parse", "HEAD"),
    "source_dirty": bool(git(source, "status", "--porcelain", "--untracked-files=no")),
    "smt_source_dirty": bool(git(source / "smt_solver", "status", "--porcelain")),
    "source_diff_sha256": hashlib.sha256(subprocess.check_output(["git", "-C", str(source), "diff", "HEAD", "--binary"])).hexdigest(),
    "execution_strategy_default": "inline",
    "execution_strategies": ["inline", "modular"],
    "execution_semantics": "inline-preserve/v1",
    "query_semantics": ("copy-only/v1" if b"copy-only/v1" in binary.read_bytes() else None),
    "result_semantics": "three-valued-conjunction/v1",
    "concrete_instance_semantics": "sac-concrete-instance/v1",
    "vc_semantics": "path-vc/v1",
    "architecture_bits": 32,
    "binary_ground_truth": False,
    "certificate": "NOT_CHECKED",
}
if zig_target:
    metadata["zig_target"] = zig_target
    metadata["zig_version"] = subprocess.check_output(["zig", "version"], text=True).strip()
previous_path = binary.with_name(binary.name + ".build.json")
previous = json.loads(previous_path.read_text()) if previous_path.exists() else {}
# Preserve tested semantic declarations, never stale source or build provenance.
for key in ("execution_semantics_by_strategy", "declaration_call_policy",
            "declaration_call_policy_by_strategy", "sampling_policy",
            "vc_storage_semantics", "vc_storage_note", "branch_query_semantics",
            "branch_query_note", "vc_schedule_semantics", "vc_schedule_note",
            "modular_boundary_transfer", "boundary_instance_normalization",
            "modular_boundary_policy", "removed_options"):
    if key in previous:
        metadata[key] = previous[key]
# Required binary markers above identify the unified symbolic-call interface.
# Do not carry the removed inline sampler's semantic claims into a new build.
metadata.update({
    "call_resource_accounting": "resource_transfers/v1",
    "declaration_call_policy": "contract-symbolic/v1",
    "declaration_call_policy_by_strategy": {
        "inline": "contract-symbolic/v1", "modular": "contract-symbolic/v1"
    },
    "inline_vc_flags": ["--call-vc", "--assertion-vc", "--invariant-vc"],
    "modular_vcs": ["call", "assertion", "invariant"],
    "modular_boundary_policy": (
        "Check contracts, assertions and explicit invariants symbolically. "
        "Compute finite symbolic frontiers for unannotated loops. "
        "A live back edge beyond the bound leaves the test incomplete."
    ),
    "concrete_entry_strategies": ["inline", "modular"],
    "inline_concrete_declaration_policy": "checked-effects/v2",
    "entry_cell_hints": "address-type-value/v1",
    "effect_value_hints": "guarded-integer-words/v1",
    "mixed_call_hints": ("guarded-columns/v1" if b"guarded-columns/v1" in binary.read_bytes() else None),
    "concrete_return_kinds": ["void", "scalar", "struct"],
    "independent_effect_guards": ["guard_vc", "post_guard_vc"],
    "sampling_policy": "none",
    "boundary_instance_normalization": (
        "Modular calls retain symbolic contract states. Inline "
        "concrete tests record checked external effects separately. "
        "Unresolved effects cannot establish a concrete exit."
    ),
})
binary.with_name(binary.name + ".build.json").write_text(json.dumps(metadata, indent=2) + "\n")
PYMETA

echo "Installed $install_path"
