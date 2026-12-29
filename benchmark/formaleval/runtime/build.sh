#!/usr/bin/env bash
# Bootstrap CN outside the repository. Requires OCaml 4.14.1, opam, GMP,
# pkg-config, git, make, clang and Python 3 with pip.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
if [[ $# -ne 1 || -e $1 || $1 =~ [[:space:]] ]]; then
    echo 'Usage: build.sh NEW_DIRECTORY_WITHOUT_SPACES' >&2
    exit 2
fi
for tool in git ocamlc opam pkg-config clang make python3; do command -v "$tool" >/dev/null; done
pkg-config --exists gmp
value() {
    python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$here/toolchain.json" "$1"
}
if [[ $(ocamlc -version) != "$(value compiler)" ]]; then
    echo "Expected OCaml $(value compiler) on PATH" >&2
    exit 2
fi
mkdir -p "$1"
cd "$1"
export CN_LAB="$PWD" OPAMROOT="$PWD/opam-root" TMPDIR="$PWD/tmp/"
export OPAMJOBS="${JOBS:-$(value jobs)}" OPAMDOWNLOADJOBS=8
mkdir tmp bin
python3 -m pip install --no-cache-dir --target "$PWD/z3cli" "z3-solver==$(value z3_solver)"
ln -s "$PWD/z3cli/bin/z3" bin/z3
export PATH="$PWD/bin:$PATH"
opam init --bare --no-setup -y
opam switch create lab ocaml-system -y
eval "$(opam env --switch=lab --set-switch)"
python3 - "$here/toolchain.json" <<'PY'
import json, subprocess, sys
lock = json.load(open(sys.argv[1]))
skip = {"ocaml", "ocaml-system", "ocaml-config", "base-unix", "base-bigarray", "base-threads"}
packages = [p for p in lock["packages"] if p.split(".",1)[0] not in skip]
subprocess.run(["opam","install","-y","--no-depexts",*packages], check=True)
for name, repo in lock["sources"].items():
    subprocess.run(["git","init","-q",name],check=True)
    def git(*args):
        subprocess.run(["git","-C",name,*args],check=True)
    git("fetch","--depth","1",f"https://github.com/rems-project/{name}.git",repo["commit"])
    git("checkout","--detach",repo["commit"])
PY
build_package() {
    dune build -p "$1" --profile=release -j "$OPAMJOBS" @install
    dune install --prefix "$OPAM_SWITCH_PREFIX" "$1"
}
(cd cerberus && make prelude-src && build_package cerberus-lib)
(cd cn && build_package cn)
python3 "$here/receipt.py"
printf 'export CN_LAB=%q\n' "$PWD" >activate
cat >>activate <<'ACTIVATE'
export OPAMROOT="$CN_LAB/opam-root" OPAMSWITCH=lab
export OPAM_SWITCH_PREFIX="$OPAMROOT/$OPAMSWITCH"
export PATH="$OPAM_SWITCH_PREFIX/bin:$CN_LAB/bin:$PATH"
export TMPDIR="$CN_LAB/tmp/" CLANG_MODULE_CACHE_PATH="$CN_LAB/tmp/module-cache"
ACTIVATE
cn --version
printf 'Activate with source %s/activate\n' "$PWD"
