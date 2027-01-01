"""Isolate family applications in trusted, staged Auto proof batches.

With no arguments, check the published inventory. With an original
main-study archive, check its contents and the specialization program
against the pinned digests. --compile also runs Rocq without fallbacks.
"""
import argparse
import re
import sys
import time
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide as ad
from spectest.auto_original_arm import _compile_original
from spectest.auto_post_views import checked_sizes
from tools.benchmark.effect_study import check, read, sha
from tools.benchmark.vc_transitions import cases


def inventory(rows):
    seen = set()
    check(rows, "empty family inventory")
    for row in rows:
        roots = {(tuple(row["key"]), name) for name in row["roots"]}
        check(len(roots) == row["count"] and not roots & seen, "duplicate proposal")
        seen.update(roots)
        check(0 <= row["verified"] <= len(roots) and 0 < row["families"] <= len(roots), "counts")
        for field in ("goal", "compiler", "program", "check"):
            check(re.fullmatch("[0-9a-f]{64}", row[field]), field)
    print(len(rows), "batches,", len(seen), "proposals,",
          sum(r["verified"] for r in rows), "checked by specialization alone")


def isolate(code, sizes):
    # Retain only the typed instance from each generated alternative.
    matches = re.findall(
        r"Definition checked_\d+ := .*?unfold ([\w.]+); .*?timeout 1 "
        r"\(((?:left; )?exact \(tespec_family_\d+ .*?eq_refl\)\))\)", code,
    )
    names = [root for root, _ in matches]
    proofs = [
        f"Lemma checked_{i} : {root}.\nProof. unfold {root}. {exact}. Qed.\n"
        for i, (root, exact) in enumerate(matches)
    ]
    prefix = code.split("Definition checked_0 :=")[0]
    program = ad._audited_program(prefix, proofs, len(names), extra_names=sizes)
    # The standalone compiler places propositions in the local module.
    local = [r.removeprefix("input_goal.") for r in names]
    standalone = ad._batch_program(program.replace("input_goal.", ""), local)
    return names, local, standalone


def replay(directory, rows, compile_proofs):
    pending = {(tuple(row["key"]), row["program"]): row for row in rows}
    for key, _, case in cases(directory):
        visited = set()
        for item in (case.get("auto_route") or {}).get("results", []):
            if item.get("certificate") != "KERNEL_CHECKED":
                continue
            path = Path(item["artifact"])
            check(sha(path) == item["sha256"], path)
            obj = read(path)
            code = obj.get("proof_program") or ""
            if "Definition tespec_family_" not in code:
                continue
            digest = sha256(code.encode()).hexdigest()
            if digest in visited:
                continue
            visited.add(digest)
            row = pending.pop((key, digest))
            raw = Path(case["vc"]["files"]["goal"]).read_bytes()
            check(digest == obj["proof_program_sha256"] and
                  sha256(raw).hexdigest() == row["goal"] == case["vc"]["immutable_sha256"]["goal"], key)
            sizes = checked_sizes(case)
            names, roots, script = isolate(code, sizes)
            check(code.split("Definition checked_0 :=")[0].count("Definition tespec_family_")
                  == row["families"], key)
            check(names == row["roots"] and sha256(script.encode()).hexdigest() == row["check"], key)
            if compile_proofs:
                compiler = {}
                log = _compile_original(case["vc"], case.get("auto_guard_recheck"), raw, script,
                                        time.monotonic() + 90, compiler_evidence=compiler)
                verified = ad._batch_roots(log, roots)
                assumptions = ad._verified_assumptions(log, len(roots), sizes=sizes)
                check(compiler["sha256"] == row["compiler"], key)
                print(key, "archive", row["verified"], "rerun", len(verified), flush=True)
                check(len(verified) == row["verified"] and assumptions == row["assumptions"], key)
    check(not pending, "missing batches")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?")
    parser.add_argument("--compile", action="store_true")
    args = parser.parse_args()
    if args.compile and not args.directory:
        parser.error("--compile needs the staged main-study directory")
    rows = read(ROOT / "paper/evidence/conditions-families.json")
    inventory(rows)
    if args.directory:
        replay(args.directory, rows, args.compile)
