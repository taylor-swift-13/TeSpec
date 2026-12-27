#!/bin/sh
# Replay the mutual induction and finite propagation proofs in isolation.
set -eu

here=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
work=$(mktemp -d "${TMPDIR:-/tmp}/tespec-inductive-relations.XXXXXXXX")
trap 'rm -rf "$work"' 0
trap 'exit 1' HUP INT TERM
for module in ContractBounds PredicateAnalysis InductiveRelations; do
    cp "$here/../theory/$module.v" "$work/"
done

(
    cd "$work"
    coqc -q ContractBounds.v >bounds.log || { cat bounds.log >&2; exit 1; }
    coqc -q PredicateAnalysis.v
    coqc -q InductiveRelations.v
    coqchk -silent InductiveRelations
    cat >Audit.v <<'EOF'
Require Import InductiveRelations.
Print Assumptions InductiveRelations.round_spec.
Print Assumptions InductiveRelations.filter_equal_length.
Print Assumptions InductiveRelations.elimination_stable.
Print Assumptions InductiveRelations.elimination_bounds.
Print Assumptions InductiveRelations.greatest_consistent.
Print Assumptions InductiveRelations.solve_spec.
Print Assumptions InductiveRelations.total_map.
Print Assumptions InductiveRelations.weight_map.
Print Assumptions InductiveRelations.rank_descends.
Print Assumptions InductiveRelations.minimum_bound.
Print Assumptions InductiveRelations.minimum_mono.
Print Assumptions InductiveRelations.all_calls_typed.
Print Assumptions InductiveRelations.structural_descent.
Print Assumptions InductiveRelations.structural_cutoff.
Print Assumptions InductiveRelations.size_sum.
Print Assumptions InductiveRelations.erase_derivation.
Print Assumptions InductiveRelations.lift_derivation.
Print Assumptions InductiveRelations.ground_equivalence.
Print Assumptions InductiveRelations.retained_arm.
Print Assumptions InductiveRelations.simultaneous.
Print Assumptions InductiveRelations.retained_weaken.
Print Assumptions InductiveRelations.retained_product.
Print Assumptions InductiveRelations.balance_spec.
Print Assumptions InductiveRelations.predictions_sum.
Print Assumptions InductiveRelations.metrics_combine.
Print Assumptions InductiveRelations.checked_affine.
Print Assumptions InductiveRelations.branch_bound.
Print Assumptions InductiveRelations.bounds_increase.
Print Assumptions InductiveRelations.branch_lower.
Print Assumptions InductiveRelations.bounds_sound.
Print Assumptions InductiveRelations.supported_derives.
Print Assumptions InductiveRelations.checked_pairs_closed.
Print Assumptions InductiveRelations.checked_dependency.
Print Assumptions InductiveRelations.visited_children.
Print Assumptions InductiveRelations.search_exact.
Print Assumptions InductiveRelations.failed_visit.
Print Assumptions InductiveRelations.search_or_residual.
Print Assumptions InductiveRelations.pair_residual.
EOF
    coqc -q Audit.v >audit.log || { cat audit.log >&2; exit 1; }
    count=38
    if ! awk -v expected="$count" '$0 != "Closed under the global context" {bad=1}
              END {exit (bad || NR != expected)}' audit.log; then
        cat audit.log >&2
        echo "Expected $count closed results in InductiveRelations." >&2
        exit 1
    fi
    echo "InductiveRelations passed coqchk. All $count results are closed."
)
