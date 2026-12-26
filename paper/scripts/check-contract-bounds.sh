#!/bin/sh
# Replay the declaration theorems in a clean directory with Coq 8.20.
set -eu

here=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
work=$(mktemp -d "${TMPDIR:-/tmp}/tespec-contract-bounds.XXXXXXXX")
trap 'rm -rf "$work"' 0
trap 'exit 1' HUP INT TERM
cp "$here/../theory/ContractBounds.v" "$work/"

(
    cd "$work"
    coqc -q ContractBounds.v >compile.log || { cat compile.log >&2; exit 1; }
    coqchk -silent ContractBounds

    # Query the compiled module by name, independently of its own diagnostics.
    cat >Audit.v <<'EOF'
Require Import ContractBounds.
Print Assumptions ContractBounds.gap_append.
Print Assumptions ContractBounds.cover_union.
Print Assumptions ContractBounds.failed_guard.
Print Assumptions ContractBounds.guard_partition.
Print Assumptions ContractBounds.cover_slices.
Print Assumptions ContractBounds.residual_append.
Print Assumptions ContractBounds.compare_projection.
Print Assumptions ContractBounds.fixed_key.
Print Assumptions ContractBounds.observe_or_gap.
Print Assumptions ContractBounds.guarded_upper.
Print Assumptions ContractBounds.pointwise_bounds.
Print Assumptions ContractBounds.monotone.
Print Assumptions ContractBounds.restrict_input.
Print Assumptions ContractBounds.lower_sat.
Print Assumptions ContractBounds.upper_unsat.
Print Assumptions ContractBounds.needs_entry.
Print Assumptions ContractBounds.invalid_input.
Print Assumptions ContractBounds.nonvacuous_rejection.
Print Assumptions ContractBounds.single_observation.
Print Assumptions ContractBounds.refinement.
Print Assumptions ContractBounds.exact_query.
Print Assumptions ContractBounds.exact_bounds.
Print Assumptions ContractBounds.forget_conjunct.
Print Assumptions ContractBounds.partial_branches.
Print Assumptions ContractBounds.grow_shapes.
Print Assumptions ContractBounds.complete_shapes.
Print Assumptions ContractBounds.two_shapes.
Print Assumptions ContractBounds.outside_footprint.
Print Assumptions ContractBounds.finite_difference.
Print Assumptions ContractBounds.finite_agreement.
EOF
    coqc -q Audit.v >audit.log || { cat audit.log >&2; exit 1; }
    count=30
    if ! awk -v expected="$count" '$0 != "Closed under the global context" {bad=1}
              END {exit (bad || NR != expected)}' audit.log; then
        cat audit.log >&2
        echo "Expected $count closed results in ContractBounds." >&2
        exit 1
    fi
    echo "ContractBounds passed coqchk. All $count results are closed."
)
