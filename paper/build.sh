#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
python3 -I -S ../tools/benchmark/comparison.py
python3 -I -S ../tools/benchmark/finite_study.py
python3 -I -S ../tools/benchmark/structured_study.py
python3 -I -S ../tools/benchmark/structured_study.py --outputs
python3 -I -S ../tools/benchmark/return_study.py
python3 -I -S ../tools/benchmark/domain_study.py
python3 -I -S ../tools/benchmark/intent_study.py
python3 -I -S ../tools/benchmark/finite_regression.py
python3 -I -S ../tools/benchmark/guided_study.py
python3 -I -S ../tools/benchmark/composition_study.py
python3 scripts/audit-measurements.py
python3 scripts/audit-review.py
python3 scripts/audit-cardinality.py
python3 scripts/audit-behavior.py
python3 scripts/audit-expectations.py
python3 scripts/audit-case-studies.py
python3 scripts/audit-strategy-correspondence.py
python3 scripts/audit-verified-specification-testing.py
python3 scripts/summarize-evidence.py
if ! command -v pdflatex >/dev/null && command -v tectonic >/dev/null; then
  for figure in overview observation result-flow; do
    (cd figures && tectonic -X compile "$figure-standalone.tex")
  done
  tectonic -X compile --keep-logs main.tex
  exit 0
fi
for figure in overview observation result-flow; do
  (cd figures && pdflatex -interaction=nonstopmode -halt-on-error "$figure-standalone.tex" > "build-$figure.log")
done
pdflatex -interaction=nonstopmode -halt-on-error main.tex > build-pass1.log
bibtex main > build-bibtex.log
pdflatex -interaction=nonstopmode -halt-on-error main.tex > build-pass2.log
pdflatex -interaction=nonstopmode -halt-on-error main.tex > build-pass3.log
printf '%s\n' 'Built paper/main.pdf; see main.log for layout diagnostics.'
