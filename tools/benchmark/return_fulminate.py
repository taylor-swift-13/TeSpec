"""Replay the two integers and a truth flip using the matched CN contracts."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.benchmark.comparison import FE, check, read
from tools.benchmark.finite_study import sha

DEST = FE / "uniqueness"


def harness(root, row, args, result):
    cn = row["cn"]
    path = root / cn["path"]
    check(sha(path) == cn["sha256"] and cn["same_signature"], row["task"])
    src = path.read_text()
    # The only dependencies in scope are CN function annotations.
    prefix = re.findall(r"/\*@\s*function\b.*?@\*/", src[: cn["start"]], re.S)
    header = src[cn["start"] : cn["body_start"]].strip()
    name = cn["function"]
    params = cn["signature"].split("(")[1].split(")")[0].split(",")
    names = [p.strip().split()[-1] for p in params]
    check(
        set(names) == set(args)
        and all(re.fullmatch(r"int\s+\w+", p.strip()) for p in params),
        name,
    )
    check(
        header.endswith("@*/")
        and all(type(v) is int for v in [result, *args.values()]),
        name,
    )
    values = ",".join(str(args[k]) for k in names)
    return "\n".join(
        [
            *prefix,
            header,
            f"{{ return {result}; }}",
            "int main(void)",
            "/*@ trusted; @*/",
            f"{{ {name}({values}); return 0; }}",
            "",
        ]
    )


def conditional(source):
    """Diagnostic control for a guarded Boolean call, applied to every harness."""
    # A || (B && call(...)) with simple non-nested arithmetic guards.
    return re.sub(
        r"\{\s*([\w =<>!]+?)\s*\|\|\s*\(([\w =<>!&]+?)\s*&&\s*(\w+\([\w, *]+\))\)\s*\}",
        r"{ (\1) ? true : ((\2) ? \3 : false) }",
        source,
    )


def replay(root, items, cc, *, control=False):
    sources = {r["task"]: r for r in read(FE / "sources.jsonl")}
    for it in items:
        left, right = it["anchor"], it["alternative"]
        for key, value in (
            ("anchor", left["return_value"]),
            ("alternative", right["return_value"]),
            ("flip", int(not left["return_value"])),
        ):
            row = sources[it["task"]]
            src = harness(root, row, left["args"], value)
            if control:
                revised = conditional(src)
                if src == revised:
                    continue
                src = revised
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                (folder / "probe.c").write_text(src)
                (folder / "out").mkdir()
                p = subprocess.run(
                    [
                        "cn",
                        "instrument",
                        "--run",
                        "--cc=" + cc,
                        "--output-dir=out",
                        "probe.c",
                    ],
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                log = p.stdout + p.stderr
                if (
                    "Failed at" in log
                    and "function " + row["cn"]["function"] + "," in log
                ):
                    verdict = "REJECTED"
                elif (
                    p.returncode == 0
                    and "Failed at" not in log
                    and list((folder / "out").glob("*.exec.c"))
                ):
                    verdict = "ADMITTED"
                else:
                    verdict = "ERROR"
            yield dict(
                task=it["task"],
                id=it["id"],
                probe=key,
                value=value,
                status=verdict,
                exit_code=p.returncode,
                sha256=hashlib.sha256(src.encode()).hexdigest(),
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--cc", default="cc")
    p.add_argument("--control", action="store_true")
    a = p.parse_args()
    for result in replay(
        a.root, read(DEST / "counterexamples.jsonl"), a.cc, control=a.control
    ):
        print(json.dumps(result, separators=(",", ":")), flush=True)
