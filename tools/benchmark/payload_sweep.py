"""Change initialized int cells in every applicable open C driver.

Select from an earlier panel, before examining any new verdict. Re-capture the
driver and check that the entry changed exactly as specified. No assumption
about the preservation of the precondition or the answer is made.
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.benchmark import main_study as mains
from tools.benchmark.effects_comparison import check, read, sha

OPS = {
    "translate": lambda x: x + 11,
    "negate": lambda x: -x,
    "parity": lambda x: x % 2,
    "quadratic": lambda x: x * (x + 1),
}
CELL = re.compile(r'^\s*TESPEC_CELL\((\d+), (.+?), 1, "int"\);$', re.M)
ASSIGN = re.compile(r"^([ \t]*)(\S+) = (-?\d+);$", re.M)


def change(source, entry, op):
    """Only replace direct decimal assignments to registered integer lvalues."""
    cells = CELL.findall(source)
    names = {name: int(a) for a, name in cells}
    if not cells:
        return None
    check(len(cells) == len(names) == len(set(names.values())), "duplicate registration")
    memory = {c["address"]: c["value"] for c in entry["memory"]
              if c["type"] == "int" and c["value"] is not None}
    check(set(memory) == set(names.values()), "unaccounted initializer")
    seen, after = set(), {}

    def replace(match):
        space, name, val = match.groups()
        if name not in names:
            return match[0]
        address = names[name]
        check(address not in seen and int(val) == memory[address], "inconsistent int assignment")
        seen.add(address)
        new = after[address] = OPS[op](int(val))
        check(-(2**31) < new < 2**31, "outside literal range")
        return f"{space}{name} = {new};"

    driver = ASSIGN.sub(replace, source)
    check(seen == set(memory), "expected one decimal initializer per int")
    expected = [dict(c, value=after[c["address"]]) if c["address"] in after else c
                for c in entry["memory"]]
    return driver, dict(entry, memory=expected), len(cells)


def cases(panel, previous, groups):
    with panel.open() as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        if (row["suite"] != "qcp" or row["driver"] != "main"
                or row["joint_paired"] != "UNKNOWN" or row["joint_complete"] != "1"):
            continue
        key = "qcp/" + mains.component(row["task"])
        name = mains.component(row["input"])
        job, points = groups[key]
        point, hints = points[name]
        origin = previous / key / "inputs" / name
        driver, entry = origin / "main.c", origin / "entry.json"
        check(sha(driver) == point["main_sha256"] == row["main_sha256"]
              and sha(entry) == row["entry_sha256"]
              and point["source_sha256"] == row["source_sha256"], key)
        for op in OPS:
            variant = change(driver.read_text(), read(entry), op)
            if variant is not None:
                yield key, job, name, point, hints, row, op, variant


def study(panel, previous, qcp, binary, runtime, out, run):
    groups = dict(mains.tasks(qcp, None, binary, runtime, without_hints=True))
    results = []
    for key, job, name, point, hints, before, op, variant in cases(panel, previous, groups):
        text, expected, count = variant
        base = out / op / key / name
        main = base / "variant.c"
        if run:
            base.mkdir(parents=True)
            main.write_text(text)
            new = dict(point, main=str(main), main_sha256=sha(main))
            mains.trial((key, (job, {name: (new, hints)})), out=base)
        folder = base / key
        capture = folder / "inputs" / name
        check(main.read_text() == text and sha(capture / "main.c") == sha(main), key)
        check(read(capture / "entry.json") == expected, (key, op, "unexpected capture"))
        check(read(folder / "job.json") == dict(job, binds=[dict(hints, **expected)]), "modified job")
        report = read(folder / "report.json")
        case, = report["results"]
        check(case["id"] == name, "changed input")
        row = dict(task=key, input=name, operation=op, cells=count, original=before["main_sha256"],
                   main=sha(main), entry=sha(capture / "entry.json"), source=point["source_sha256"],
                   paired=case["status"], reason=case["reason"])
        for arm in ("inline", "modular"):
            row[arm] = case[arm]["status"]
        results.append(row)
        print(key, op, row["inline"], row["modular"], row["paired"], flush=True)
    return dict(panel=sha(panel), executor=sha(binary), protocol=sha(Path(__file__)),
                counts=dict(Counter(r["paired"] for r in results)), rows=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("panel", "previous", "qcp", "binary", "runtime", "out", "evidence"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    result = study(args.panel, args.previous, args.qcp, args.binary, args.runtime, args.out, args.run)
    if args.run:
        mains.save(args.evidence, result)
    else:
        check(result == read(args.evidence), "different sweep")
