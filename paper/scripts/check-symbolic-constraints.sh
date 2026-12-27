#!/bin/sh
# Replay the joint constraints and interval dependency proofs in isolation.
set -eu

here=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
work=$(mktemp -d "${TMPDIR:-/tmp}/tespec-symbolic-constraints.XXXXXXXX")
trap 'rm -rf "$work"' 0
trap 'exit 1' HUP INT TERM
for module in ContractBounds PredicateAnalysis InductiveRelations SymbolicConstraints; do
    cp "$here/../theory/$module.v" "$work/"
done

(
    cd "$work"
    coqc -q ContractBounds.v >bounds.log || { cat bounds.log >&2; exit 1; }
    coqc -q PredicateAnalysis.v
    coqc -q InductiveRelations.v
    coqc -q SymbolicConstraints.v
    coqchk -silent SymbolicConstraints
    cat >Audit.v <<'EOF'
Require Import SymbolicConstraints.
Print Assumptions SymbolicConstraints.split_middle.
Print Assumptions SymbolicConstraints.cancel_outside.
Print Assumptions SymbolicConstraints.interval_dependency.
Print Assumptions SymbolicConstraints.binary_dependency.
Print Assumptions SymbolicConstraints.lookup_sound.
Print Assumptions SymbolicConstraints.table_extension.
Print Assumptions SymbolicConstraints.table_check_spec.
Print Assumptions SymbolicConstraints.check_row_spec.
Print Assumptions SymbolicConstraints.check_spec.
Print Assumptions SymbolicConstraints.add_children.
Print Assumptions SymbolicConstraints.joint_closed.
Print Assumptions SymbolicConstraints.joint_projection.
Print Assumptions SymbolicConstraints.shared_model.
Print Assumptions SymbolicConstraints.pair_projection.
Print Assumptions SymbolicConstraints.exclude_pair.
Print Assumptions SymbolicConstraints.eliminate_functions.
Print Assumptions SymbolicConstraints.exact_symbolic.
Print Assumptions SymbolicConstraints.symbolic_decision.
Print Assumptions SymbolicConstraints.model_found.
Print Assumptions SymbolicConstraints.model_absent.
Print Assumptions SymbolicConstraints.finite_decision.
Print Assumptions SymbolicConstraints.axis_complete.
Print Assumptions SymbolicConstraints.box_complete.
Print Assumptions SymbolicConstraints.expand_spec.
Print Assumptions SymbolicConstraints.search_spec.
Print Assumptions SymbolicConstraints.replay_positive.
Print Assumptions SymbolicConstraints.filter_negative.
Print Assumptions SymbolicConstraints.bounded_decision.
Print Assumptions SymbolicConstraints.clipped_outside.
Print Assumptions SymbolicConstraints.pairwise_strong.
Print Assumptions SymbolicConstraints.clipped_order.
Print Assumptions SymbolicConstraints.signed_range_dependency.
Print Assumptions SymbolicConstraints.partition_order.
Print Assumptions SymbolicConstraints.guarded_dependency.
Print Assumptions SymbolicConstraints.dense_match.
EOF
    coqc -q Audit.v >audit.log || { cat audit.log >&2; exit 1; }
    count=35
    if ! awk -v expected="$count" '$0 != "Closed under the global context" {bad=1}
              END {exit (bad || NR != expected)}' audit.log; then
        cat audit.log >&2
        echo "Expected $count closed results in SymbolicConstraints." >&2
        exit 1
    fi
    echo "SymbolicConstraints passed coqchk. All $count results are closed."
)
