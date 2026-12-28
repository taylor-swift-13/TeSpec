#!/bin/sh
# Usage: check-slice-review.sh [compiled QCIP root]
# Use a precompiled tree compatible with the current coqc and coqchk.
set -eu
here=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
ref="$here/../../runtime/qcip/SeparationLogic"
lib=$(CDPATH= cd "${1:-$here/../../runtime/qcip}/SeparationLogic" && pwd -P)
units="MaxMinLib/MaxMin MaxMinLib/Interface stdlib/string_lib
       examples/LLM_bench/Engineering/string/string_lib
       examples/LLM_bench/Algorithms/manacher/manacher_lib"
cmp "$ref/_CoqProject" "$lib/_CoqProject"
for unit in auxlibs/ListLib $units; do
    cmp "$ref/$unit.v" "$lib/$unit.v"
done
work=$(mktemp -d "${TMPDIR:-/tmp}/tespec-slice.XXXXXXXX")
trap 'rm -rf "$work"' 0
trap 'exit 1' HUP INT TERM
cp -RL "$lib" "$work/lib"
cd "$work/lib"
cp "$here/../theory/SliceReview.v" .
set -- $(cat _CoqProject)
for unit in $units SliceReview; do
    coqc -q "$@" "$unit.v"
done
echo 'Require SliceReview.' > Audit.v
awk '$1 ~ /^(Theorem|Lemma|Corollary)$/ {
    print "Print Assumptions SliceReview." $2 "."
}' SliceReview.v >> Audit.v
coqc -q "$@" Audit.v > audit.log
awk '$0 != "Closed under the global context" {print; bad=1}
     END {exit (bad || NR != 8)}' audit.log
coqchk -silent "$@" -norec SliceReview
echo 'Checked 8 closed results on the two published substring examples.'
