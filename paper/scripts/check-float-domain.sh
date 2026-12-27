#!/bin/sh
# FloatLib and Flocq need .vo files built by the active Rocq toolchain.
set -eu
here=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
ref="$here/../../runtime/qcip/SeparationLogic"
lib=$(CDPATH= cd "${1:-$here/../../runtime/qcip}/SeparationLogic" && pwd -P)
cmp "$lib/SeparationLogic/FloatLib.v" "$ref/SeparationLogic/FloatLib.v"
work=$(mktemp -d "${TMPDIR:-/tmp}/tespec-domain.XXXXXXXX")
trap 'rm -rf "$work"' 0
trap 'exit 1' HUP INT TERM
cp "$here/../theory/QCPFloatDomain.v" "$work"
cd "$work"
set -- -R "$lib/flocq/src" Flocq -R "$lib/SeparationLogic" SimpleC.SL \
    -R "$lib/compcert_lib" compcert.lib -R "$lib/auxlibs" AUXLib \
    -R "$lib/sets" SetsClass
coqc -q "$@" QCPFloatDomain.v
coqchk -silent "$@" QCPFloatDomain
echo 'Require QCPFloatDomain.' > Audit.v
awk '$1 ~ /^(Theorem|Lemma|Corollary)$/ {print "Print Assumptions QCPFloatDomain." $2 "."}' QCPFloatDomain.v >> Audit.v
coqc -q "$@" Audit.v > audit.log
awk '$0 != "Closed under the global context" {print; bad=1}
     END {exit (bad || NR != 5)}' audit.log
echo 'Checked five closed FloatLib results.'
