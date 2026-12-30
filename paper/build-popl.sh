#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
if [[ "${1:-}" != "--pdf-only" ]]; then
    cp theory/{CallEffects,ObservationBasis}.v "$tmp/"
    (
        cd "$tmp"
        coqc -q CallEffects.v
        coqc -q ObservationBasis.v
        coqchk -silent ObservationBasis CallEffects
        {
            echo "Require Import CallEffects ObservationBasis."
            echo "Import Checks TraceChecks."
            awk '$1 ~ /^(Lemma|Theorem|Corollary|Example)$/ {print "Print Assumptions " $2 "."}' CallEffects.v ObservationBasis.v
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
