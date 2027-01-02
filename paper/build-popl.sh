#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
if [[ "${1:-}" != "--pdf-only" ]]; then
    dependencies=(AffineDecision DecisionCore QCPSpatial)
    modules=(JoinedColumns FramedAccess ByteTransfer CallEffects MixedTransfer ResourceCuts ObservationFrames LocalImplication BodyWitness CallObservations ObservationBasis MatchFamilies GuardedChoices ObservedCells SegmentFolding ObservedPartition ObservedWords EntryObservations ResourceDomain RecordReadback
             LocalWitnesses FootprintReplay BranchProjection GroundIntervals GuardReflection DependencySlice AdaptiveCalls
             ExactImages ContextReuse WordSpecialization OpaqueResource PatternRollback ProofCredits IntervalTransport EntrySpecialization ResourceAssignment IndexedObservations WitnessFibers AttainedBounds Refolding GuardedProjection PremiseSearch ArmCover CallImages ContinuationLinks AccessOrigin InterpretationSupport)
    for module in "${dependencies[@]}" "${modules[@]}"; do
        cp "theory/$module.v" "$tmp/"
    done
    cp ../spectest/FirstEvent.v "$tmp/"
    modules+=(FirstEvent)
    (
        cd "$tmp"
        for module in "${dependencies[@]}" "${modules[@]}"; do coqc -q "$module.v"; done
        coqchk -silent "${modules[@]}"
        {
            echo "Require Import ${modules[*]}."
            echo "Import PrefixOrder Grants PatternDFS WordVC JoinedRows SpatialCuts Checks TraceChecks GuardChecks LocalInversion Replay NullObservation IntervalVC EntryVC SharedViews Attained FoldedEntry PureGuards SliceSearch ArmSharing."
            for module in "${modules[@]}"; do
                awk '$1 ~ /^(Lemma|Theorem|Corollary|Example)$/ {print "Print Assumptions " $2 "."}' "$module.v"
            done
        } > Audit.v
        coqc -q Audit.v > audit.log
        n="$(grep -c '^Print Assumptions' Audit.v)"
        test "$n" -gt 0 && test "$(grep -c '^Closed under the global context' audit.log)" -eq "$n" || {
            cat audit.log
            exit 1
        }
        echo "Checked $n results, all closed under the global context"
    )
fi
if [[ "${1:-}" != "--proof-only" ]]; then
    tectonic -X compile --keep-logs --outdir "$tmp" popl.tex 2>&1 | tee "$tmp/engine.log"
    if grep -Ei 'undefined (references|citations)|Citation .* undefined|Reference .* undefined|Overfull .[hv]box' "$tmp/engine.log"; then
        exit 1
    fi
    cp "$tmp/popl.pdf" popl.pdf
fi
