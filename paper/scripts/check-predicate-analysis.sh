#!/bin/sh
# Recheck the abstract recursive rules with a fresh ContractBounds object.
set -eu

here=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
work=$(mktemp -d "${TMPDIR:-/tmp}/tespec-predicate-analysis.XXXXXXXX")
trap 'rm -rf "$work"' 0
trap 'exit 1' HUP INT TERM
cp "$here/../theory/ContractBounds.v" "$here/../theory/PredicateAnalysis.v" "$work/"

(
    cd "$work"
    coqc -q ContractBounds.v >bounds.log || { cat bounds.log >&2; exit 1; }
    coqc -q PredicateAnalysis.v
    coqchk -silent PredicateAnalysis
    cat >Audit.v <<'EOF'
Require Import PredicateAnalysis.
Print Assumptions PredicateAnalysis.step_monotone.
Print Assumptions PredicateAnalysis.unfolding.
Print Assumptions PredicateAnalysis.least_fixed_point.
Print Assumptions PredicateAnalysis.product_closed.
Print Assumptions PredicateAnalysis.within_increases.
Print Assumptions PredicateAnalysis.finite_complete.
Print Assumptions PredicateAnalysis.shape_split.
Print Assumptions PredicateAnalysis.complete_depth.
Print Assumptions PredicateAnalysis.total_permutation.
Print Assumptions PredicateAnalysis.total_append.
Print Assumptions PredicateAnalysis.total_parts.
Print Assumptions PredicateAnalysis.byte_sum.
Print Assumptions PredicateAnalysis.valid_byte_counts.
Print Assumptions PredicateAnalysis.resource_transfer.
Print Assumptions PredicateAnalysis.combine_children.
Print Assumptions PredicateAnalysis.transfer.
Print Assumptions PredicateAnalysis.total_affine.
Print Assumptions PredicateAnalysis.affine_summary.
Print Assumptions PredicateAnalysis.footprint_cutoff.
Print Assumptions PredicateAnalysis.functional.
Print Assumptions PredicateAnalysis.aligned_children.
Print Assumptions PredicateAnalysis.constructor_certificate.
Print Assumptions PredicateAnalysis.no_second_observation.
Print Assumptions PredicateAnalysis.first_is_least.
Print Assumptions PredicateAnalysis.ordered_permutation.
Print Assumptions PredicateAnalysis.adjacent_sorted.
Print Assumptions PredicateAnalysis.ordered_fold_dependency.
Print Assumptions PredicateAnalysis.extremum_unique.
Print Assumptions PredicateAnalysis.integer_ordered_counts.
Print Assumptions PredicateAnalysis.pointwise_dependency.
Print Assumptions PredicateAnalysis.child_contributes.
Print Assumptions PredicateAnalysis.suffix_lower.
Print Assumptions PredicateAnalysis.suffix_exact.
Print Assumptions PredicateAnalysis.all_initialized.
Print Assumptions PredicateAnalysis.shared_rank_sum.
Print Assumptions PredicateAnalysis.inverse_footprint.
Print Assumptions PredicateAnalysis.select_observation.
EOF
    coqc -q Audit.v >audit.log || { cat audit.log >&2; exit 1; }
    count=37
    if ! awk -v expected="$count" '$0 != "Closed under the global context" {bad=1}
              END {exit (bad || NR != expected)}' audit.log; then
        cat audit.log >&2
        echo "Expected $count closed results in PredicateAnalysis." >&2
        exit 1
    fi
    echo "PredicateAnalysis passed coqchk. All $count results are closed."
)
