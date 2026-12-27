#!/bin/sh
# Build dependencies once, then audit every named result by qualified name.
set -eu
here=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
work=$(mktemp -d "${TMPDIR:-/tmp}/tespec-decision-core.XXXXXXXX")
trap 'rm -rf "$work"' 0
trap 'exit 1' HUP INT TERM
cd "$work"
modules="ContractBounds PredicateAnalysis InductiveRelations SymbolicConstraints AffineDecision DecisionCore"
for m in $modules DecisionExamples; do
    cp "$here/../theory/$m.v" .
    coqc -q "$m.v" >"$m.log" || { cat "$m.log" >&2; exit 1; }
done
coqchk -silent $modules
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
test "$count" -eq 214 || { echo "Expected 214 theorem names, got $count" >&2; exit 1; }
coqc -q Audit.v > audit.log || { cat audit.log >&2; exit 1; }
awk -v count="$count" '
    $0 != "Closed under the global context" {print; bad=1}
    END {exit (bad || NR != count)}
' audit.log
echo "Declaration proofs passed coqchk. All $count results are closed. Decision examples passed."
