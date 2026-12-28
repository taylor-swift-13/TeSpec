#!/bin/sh
# Usage: check-domain-review.sh [compiled QCIP root]
# Audit the published input constraints and the corresponding annotation.
set -eu
here=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
ref="$here/../../runtime/qcip"
lib=$(CDPATH= cd "${1:-$ref}/SeparationLogic" && pwd -P)
case_dir=LLM_bench/Algorithms/split_array_largest_sum
units="MaxMinLib/MaxMin MaxMinLib/Interface examples/$case_dir/split_array_largest_sum_lib"
cmp "$ref/SeparationLogic/_CoqProject" "$lib/_CoqProject"
for unit in auxlibs/ListLib $units; do
    cmp "$ref/SeparationLogic/$unit.v" "$lib/$unit.v"
done

python3 - "$ref/QCP_examples/$case_dir" <<'PY'
from pathlib import Path
import re
import sys

folder = Path(sys.argv[1])
problem = (folder / "problem.txt").read_text().split()
statement = """
Given an integer array nums and an integer k, split nums into k non-empty
subarrays such that the largest subarray sum is minimized.
Return the minimized largest sum of the split.
Constraints:
- 1 <= nums.length <= 100000
- 1 <= k <= nums.length
- 0 <= nums[i] < 100000000
""".split()
if problem[-len(statement):] != statement:
    raise SystemExit("Split Array Largest Sum input domain changed")

source = (folder / "split_array_largest_sum.c").read_text()
blocks = re.findall(r"int\s+splitArrayLargestSum\s*\([^)]*\)\s*/\*@.*?\*/", source, re.S)
expected = """
int splitArrayLargestSum(int *arr, int n, int m)
/*@ With (l : list Z)
    Require
      exists ans,
      1 <= n && n <= 100000 &&
      1 <= m && m <= n &&
      Zlength(l) == n &&
      IntArray::full(arr, n, l) &&
      (forall (i : Z), (0 <= i && i < n) => (0 <= l[i] && l[i] < 100000000)) &&
      MinimizedMaxSegmentSum(l, m, ans) &&
      0 <= ans &&
      ans <= 1000000000
    Ensure
      MinimizedMaxSegmentSum(l, m, __return) &&
      IntArray::full(arr, n, l)
 */
"""
if len(blocks) != 1 or blocks[0].split() != expected.split():
    raise SystemExit("Split Array Largest Sum annotation changed")
PY

work=$(mktemp -d "${TMPDIR:-/tmp}/tespec-domain.XXXXXXXX")
trap 'rm -rf "$work"' 0
trap 'exit 1' HUP INT TERM
cp -RL "$lib" "$work/lib"
cd "$work/lib"
cp "$here/../theory/DomainReview.v" .
# In the source-only invocation rebuild the transitive dependencies with
# the local compiler. A supplied compatible tree already has those objects.
if [ "$#" -eq 0 ]; then
    sources=$(coqdep -sort $(cat _CoqProject) DomainReview.v)
else
    sources=""
    for unit in $units DomainReview; do
        sources="$sources $unit.v"
    done
fi
set -- $(cat _CoqProject)
for source in $sources; do
    coqc -q "$@" "$source"
done
echo 'Require DomainReview.' > Audit.v
awk '$1 ~ /^(Theorem|Lemma|Corollary)$/ {
    print "Print Assumptions DomainReview." $2 "."
}' DomainReview.v >> Audit.v
coqc -q "$@" Audit.v > audit.log
awk '$0 != "Closed under the global context" {print; bad=1}
     END {exit (bad || NR != 10)}' audit.log
coqchk -silent "$@" -norec DomainReview
echo 'Checked 10 closed results on the minimum length of an excluded input.'
