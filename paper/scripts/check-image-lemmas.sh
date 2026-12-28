#!/bin/sh
# Usage: check-image-lemmas.sh [compiled QCIP root [cardinality directory]]
# Use libraries built with the same Rocq toolchain as coqc and coqchk.
set -eu
here=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
ref="$here/../../runtime/qcip/SeparationLogic"
lib=$(CDPATH= cd "${1:-$here/../../runtime/qcip}/SeparationLogic" && pwd -P)
receipts="${2:-$here/../../regression/qcp-398/cardinality}"
cmp "$ref/_CoqProject" "$lib/_CoqProject"
work=$(mktemp -d "${TMPDIR:-/tmp}/tespec-image.XXXXXXXX")
trap 'rm -rf "$work"' 0
trap 'exit 1' HUP INT TERM
cp -RL "$lib" "$work/lib"

python3 - "$work/lib" "$receipts" <<'PY'
import hashlib
import json
import os
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

receipts = Path(sys.argv[2]).resolve()
os.chdir(sys.argv[1])
flags = Path("_CoqProject").read_text().split()
paths = {flags[i + 2]: Path(flags[i + 1]) for i in range(0, len(flags), 3)}
rules = {"abstract_transport", "sequence_image"}
seen, refs, providers = set(), set(), set()


@lru_cache(None)
def source(name, digest):
    prefix, = (p for p in paths if name.startswith(p + "."))
    path = paths[prefix].joinpath(*name[len(prefix)+1:].split(".")).with_suffix(".v")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        sys.exit(f"Receipt hash mismatch for {name}")
    return path, data.decode()


def declares(text, lemma):
    if not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", lemma):
        sys.exit(f"Invalid lemma name {lemma!r}")
    # A qualified law can be supplied through an instantiated module.
    head, sep, _ = lemma.partition(".")
    kind = "Module" if sep else "(?:Lemma|Theorem|Corollary|Proposition)"
    return re.search(rf"^\s*{kind}\s+{head}\b", text, re.M)


def visit(obj, scope=None):
    if isinstance(obj, list):
        for child in obj:
            visit(child, scope)
    if not isinstance(obj, dict):
        return
    scope = obj.get("definitions", scope)
    if obj.get("rule") in rules:
        names = obj["lemmas"]
        if not names or not scope:
            sys.exit("Image receipt missing laws or source hashes")
        matches = []
        for module, digest in scope.items():
            path, text = source(module, digest)
            if all(declares(text, name) for name in names):
                matches.append((module, path))
        if len(matches) != 1:
            sys.exit(f"Expected one provider for {names}, found {matches}")
        module, path = matches[0]
        providers.add(path)
        refs.update((module, name) for name in names)
        seen.add(obj["rule"])
    for child in obj.values():
        visit(child, scope)


for name in ("capacity.json", "covers.json"):
    visit(json.loads((receipts / name).read_bytes()))
if seen != rules:
    sys.exit(f"Missing evidence for {rules - seen}")


# Recompile each provider, resolving missing dependencies in the private copy.
@lru_cache(None)
def build(path):
    deps = subprocess.check_output(["coqdep", "-f", "_CoqProject", str(path)], text=True)
    for line in deps.splitlines():
        if line.startswith(str(path.with_suffix(".vo")) + " "):
            for word in line.partition(":")[2].split():
                dep = Path(word)
                if dep.suffix == ".vo" and (not dep.exists() or dep.with_suffix(".v") in providers):
                    build(dep.with_suffix(".v"))
    subprocess.run(["coqc", "-q", *flags, str(path)], check=True)


for path in sorted(providers):
    build(path)

# Trichotomy is an imported module parameter. Prove its type independently
# and still count each law using that parameter as conditional.
audit = Path("ImageRefs.v")
ordered = sorted(refs)
with audit.open("w") as f:
    print(r"""From Coq Require Import ZArith.
Lemma integer_total : forall x y : Z, (x < y)%Z \/ x = y \/ (y < x)%Z.
Proof. exact Z.lt_trichotomy. Qed.
Redirect "total" Print Assumptions integer_total.""", file=f)
    for module in sorted({m for m, _ in refs}):
        print(f"Require {module}.", file=f)
    for i, (module, name) in enumerate(ordered):
        print(f'Redirect "law{i}" Print Assumptions {module}.{name}.', file=f)

subprocess.run(["coqc", "-q", "-output-directory", ".", *flags, str(audit)], check=True)
closed = "Closed under the global context"
if Path("total.out").read_text().strip() != closed:
    sys.exit("Integer trichotomy was not closed")
count = 0
for i, (module, name) in enumerate(ordered):
    report = " ".join(Path(f"law{i}.out").read_text().split())
    print(f"{module}.{name}   {report}", flush=True)
    if report == closed:
        count += 1
        continue
    premise = module.split(".")[-1] + r".Key.lt_total : forall x y : Z, (x < y)%Z \/ x = y \/ (y < x)%Z"
    classic = r"Classical_Prop.classic : forall P : Prop, P \/ ~ P"
    if report not in ("Axioms: " + premise, "Axioms: " + premise + " " + classic):
        sys.exit("Unexpected assumption")
subprocess.run(["coqchk", "-silent", *flags, audit.stem], check=True)
print(f"Checked {len(refs)} imported laws, {count} closed and {len(refs)-count} conditional.")
PY
