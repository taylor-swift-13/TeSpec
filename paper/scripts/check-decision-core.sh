#!/bin/sh
# Build dependencies once, then audit every named result by qualified name.
set -eu
here=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
work=$(mktemp -d "${TMPDIR:-/tmp}/tespec-decision-core.XXXXXXXX")
trap 'rm -rf "$work"' 0
trap 'exit 1' HUP INT TERM
if [ "$#" -eq 1 ]; then
    python3 "$here/review-source.py" "$1" "$work"
    cmp "$work/scalar.csv" "$here/../../regression/qcp-398/review/scalar.csv"
fi
cd "$work"
modules="ContractBounds PredicateAnalysis InductiveRelations SymbolicConstraints AffineDecision DecisionCore QCPTranslation QCPSpatial QCPInstantiation QCPNames OutcomeCardinality QCPDomain ExitSynthesis EntrySynthesis Realizability AbstractImages SymbolicIntervals BehavioralTests ExpectationSources GroundIntervals GroundRelations OutputWitnesses ReturnImage DomainImage LoopImages ExecutionInstance ResourceComposition"
for m in $modules DecisionExamples; do
    cp "$here/../theory/$m.v" .
    coqc -q "$m.v" >"$m.log" || { cat "$m.log" >&2; exit 1; }
done
if [ -f SourceExamples.v ]; then
    coqc -q SourceExamples.v
    coqchk -silent $modules SourceExamples
else
    coqchk -silent $modules
fi
echo "Require $modules." > Audit.v
for m in $modules; do
    awk -v module="$m" '
        /^Module [[:alnum:]_]+\./ {prefix=$2}
        /^End / && $2==prefix {prefix=""}
        $1 ~ /^(Theorem|Lemma|Corollary|Proposition)$/ {
            print "Print Assumptions " module "." prefix $2 "."
        }
    ' "$m.v" >> Audit.v
done
count=$(grep -c '^Print Assumptions ' Audit.v)
test "$count" -eq 889 || { echo "Expected 889 theorem names, got $count" >&2; exit 1; }
if [ -f SourceExamples.v ]; then
    echo 'Require SourceExamples.' >> Audit.v
    awk '$1 == "Example" {print "Print Assumptions SourceExamples." $2 "."}' SourceExamples.v >> Audit.v
    count=$(grep -c '^Print Assumptions ' Audit.v)
    test "$count" -eq 1006 || exit 1
fi
coqc -q Audit.v > audit.log || { cat audit.log >&2; exit 1; }
awk -v count="$count" '
    $0 != "Closed under the global context" {print; bad=1}
    END {exit (bad || NR != count)}
' audit.log
echo "Declaration proofs passed coqchk. All $count results are closed. Decision examples passed."
