#!/bin/sh
# Usage: check-reviews.sh [compiled QCIP root [declaration run]]
set -eu
here=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
ref="$here/../../runtime/qcip/SeparationLogic"
lib=$(CDPATH= cd "${1:-$here/../../runtime/qcip}/SeparationLogic" && pwd -P)
geo=examples/Applications_human/convex_hull
for unit in convex_hull_lib Maximality Convexity Geo_Point Geo_Point_Primitives \
            Geo_Vec Point_Order Graham_Scan Andrew_Monotone_Chain; do
    cmp "$lib/$geo/$unit.v" "$ref/$geo/$unit.v"
done

if [ "$#" -ge 2 ]; then
    python3 - "$2" <<'PY'
import json
import sys
from pathlib import Path

# Each expected field occupies a distinct four-byte word. These are
# computational layouts, checked separately from the abstract Rocq results.
groups = {
    (458, 460, 465, 470, 475, 481): {"Point": "x y"},
    (39, 40): {"tree": "key value father left right"},
    (42, 43, 45, 46): {"tree": "key value left right"},
    (125, 735, 895): {"queue": "head tail", "list": "data next prev"},
    (229, 231): {"queue": "l1 l2", "list": "data next"},
    (369,): {"queue": "head tail", "list": "data next"},
}
for ids, records in groups.items():
    for i in ids:
        src = Path(sys.argv[1]) / str(i) / "contracts/unbound/frontend.json"
        front = json.loads(src.read_bytes())
        if front["execution"] != "NOT_RUN" or front["contract"]["heap_mode"] != "exact":
            raise SystemExit(f"{src}: expected an exact declaration query")
        layout = front["target_layout"]
        if (layout["architecture_bits"], layout["pointer_size"],
            layout["field_address_semantics"]) != (32, 4, "base-plus-byte-offset/v1"):
            raise SystemExit(f"{src}: different target model")
        for name, fields in records.items():
            (record,) = (x for x in layout["aggregates"] if x["name"] == name)
            expected = [(k, j * 4, 4) for j, k in enumerate(fields.split())]
            actual = [(f["name"], f["offset"], f["size"]) for f in record["fields"]]
            for field in record["fields"]:
                ty = field["type"]
                if field["name"] in {"x", "y", "key", "value", "data"}:
                    valid = ty == {"kind": "basic", "name": "int"}
                else:
                    valid = ty["kind"] == "pointer"
                if not valid or field["alignment"] != 4:
                    raise SystemExit(f"{src}: different field type in {name}")
            if (actual != expected or record["size"] != 4 * len(expected)
                    or record["alignment"] != 4):
                raise SystemExit(f"{src}: layout mismatch for {name}")
print("Checked target layouts for 18 declarations.")
PY
fi

work=$(mktemp -d "${TMPDIR:-/tmp}/tespec-reviews.XXXXXXXX")
trap 'rm -rf "$work"' 0
trap 'exit 1' HUP INT TERM
cd "$work"
set -- -R "$lib/flocq/src" Flocq -R "$lib/SeparationLogic" SimpleC.SL \
    -R "$lib/compcert_lib" compcert.lib -R "$lib/auxlibs" AUXLib \
    -R "$lib/sets" SetsClass -R "$lib/unifysl" Logic \
    -R "$lib/examples" SimpleC.EE -R "$lib/listlib" ListLib \
    -R "$lib/fixedpoints" FP -R "$lib/MonadLib" MonadLib \
    -R "$lib/coq-record-update/src" RecordUpdate -R "$lib/Common" SimpleC.Common \
    -R "$lib/stdlib" SimpleC.StdLib -R "$lib/StrategyLib" SimpleC.StrategyLib \
    -R "$lib/MaxMinLib" MaxMinLib -R "$lib/GraphLib" GraphLib \
    -R "$lib/SumLib" SumLib -R "$lib/tracelib" TraceLib \
    -Q "$lib/algorithms" Algorithms -Q "$lib/Verification" SimpleC.Verification
echo 'Require HullReview CapacityReview.' > Audit.v
for module in HullReview CapacityReview; do
    cp "$here/../theory/$module.v" .
    coqc -q "$@" "$module.v"
    awk -v m="$module" '$1 ~ /^(Theorem|Lemma|Corollary)$/ {
        print "Print Assumptions " m "." $2 "."
    }' "$module.v" >> Audit.v
done
coqc -q "$@" Audit.v > audit.log
awk '$0 != "Closed under the global context" {print; bad=1}
     END {exit (bad || NR != 15)}' audit.log
coqchk -silent "$@" HullReview CapacityReview
echo 'Checked 15 closed results on hulls and finite storage.'
