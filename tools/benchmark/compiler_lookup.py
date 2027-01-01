"""Isolate QCP compiler discovery using retained original and quotation requests.

No goal or C program is executed. Timing includes the switch lookup, version
probe, and executor-file digest performed by _decision_compiler. Each task
uses its own Admissions and both arms see the same scrubbed environment.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

sys.dont_write_bytecode = True
OLD = "7bf9a49436c89014279c35ce339c1db9d7c3c722"
FILES = ("paired_entry.py", "auto_original_arm.py")
ORDERS = (("inline", "AB"), ("modular", "BA"))
SCHEMA = "tespec-compiler-lookup/v1"


def check(ok, context):
    if not ok:
        raise ValueError(context)


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return sha256(data).hexdigest()


def sources(repo, version):
    if version == "B":
        return {f: (repo / "spectest" / f).read_bytes() for f in FILES}
    return {f: subprocess.check_output(["git", "-C", repo, "cat-file", "blob",
                                       f"{OLD}:spectest/{f}"]) for f in FILES}


def source_ids(repo):
    return {k: {f: digest(raw) for f, raw in sources(repo, k).items()} for k in "AB"}


def workload(repo, archive=None):
    from tools.benchmark import paired_requests

    folder = repo / "paper/evidence"
    path = folder / "conditions-requests.json"
    cost = folder / "conditions-cost.json"
    ledger = read(path)
    paired_requests.audit(ledger)
    if archive is not None:
        check(ledger == paired_requests.collect(archive), "different archived requests")
    jobs = defaultdict(list)
    for row in ledger["receipts"]:
        jobs[row["task"]].append(row)
    sample = read(cost)
    check(set(sample["tasks"]) <= jobs.keys(), "missing original cost sample")
    check({r["compiler"] for r in ledger["receipts"]} == {sample["compiler"]["sha256"]},
          "inconsistent compiler")
    data = dict(jobs=len(jobs), requests=len(ledger["receipts"]),
                kinds=dict(Counter(r["kind"] for r in ledger["receipts"])),
                inputs=len({(r["task"], r["id"]) for r in ledger["receipts"]}),
                archive=ledger["manifest_sha256"], compiler=sample["compiler"],
                requests_sha256=digest(path.read_bytes()), cost_sha256=digest(cost.read_bytes()))
    return data, dict(jobs), set(sample["tasks"])


def order(jobs, first):
    keys = sorted(jobs, key=lambda k: digest(k.encode()), reverse=first == "modular")
    for k in keys:
        yield k, sorted(jobs[k], key=lambda r: r["arm"] != first)


def implementation(repo, name, temp):
    # Load only these two pinned modules. All their supporting imports are
    # identical between arms. The version-A bytes come from a fixed Git object.
    modules = []
    for filename, data in sources(repo, name).items():
        label = f"spectest._lookup_{name}_{Path(filename).stem}"
        path = temp / (label + ".py")
        path.write_bytes(data)
        spec = importlib.util.spec_from_file_location(label, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[label] = module
        spec.loader.exec_module(module)
        modules.append(module)
    pair, arm = modules
    arm.paired_entry = pair
    return arm


class Meter:
    def __init__(self, arm):
        self.commands = Counter()
        self._digest = arm.digest
        self.hashes = []

    def run(self, argv, **options):
        # The only allowed subprocesses are genuine discovery operations.
        if Path(argv[0]).name == "opam" and argv[1:] == ["var", "--switch=qcp-8.20", "bin"]:
            self.commands["opam"] += 1
        elif Path(argv[0]).name == "coqc" and argv[1:] == ["--version"]:
            self.commands["version"] += 1
        else:
            raise ValueError("unexpected command")
        return subprocess.run(argv, **options)

    def hashed(self, path):
        value = self._digest(path)
        self.hashes.append((str(path), value))
        return value


def clock():
    import resource
    cpu = sum(r.ru_utime + r.ru_stime for r in
              (resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)))
    return time.monotonic(), cpu


def bench(arm, rows, env, expected):
    pair = arm.paired_entry.Admissions()
    meter = Meter(arm)
    elapsed = cpu = 0.
    with patch.object(arm, "subprocess", meter), patch.object(arm, "digest", meter.hashed):
        for r in rows:
            with TemporaryDirectory(prefix="tespec-auto-original-") as tmp, pair.arm(r["arm"]):
                wd = Path(tmp)
                due = time.monotonic() + 20
                t, c = clock()
                identity = arm._decision_compiler(due, wd, env)
                u, d = clock()
                elapsed += u - t
                cpu += d - c
            check(identity == expected and identity["sha256"] == r["compiler"], "wrong compiler")
    check(meter.hashes == [(expected["path"], expected["sha256"])] * len(rows), "per-request hash")
    return dict(requests=len(rows), **meter.commands, hashes=len(meter.hashes),
                wall=round(elapsed, 6), cpu=round(cpu, 6))


def measure(repo, jobs, info):
    env = {k: v for k, v in os.environ.items()
           if k not in {"COQPATH", "ROCQPATH", "COQLIB", "COQCORELIB", "ROCQCORELIB"}}
    check(shutil.which("opam"), "needs the recorded QCP opam switch")
    from spectest import auto_original_arm

    with TemporaryDirectory() as tmp:
        temp = Path(tmp)
        modules = {k: implementation(repo, k, temp) for k in "AB"}
        # One untimed validation. The per-job cache is always empty on entry.
        expected = auto_original_arm._decision_compiler(time.monotonic() + 20, temp, env)
        check({k: expected[k] for k in ("version", "sha256")} == info["compiler"], "archive compiler")
        observations = []
        for first, versions in ORDERS:
            for idx, (task, rows) in enumerate(order(jobs, first)):
                for version in versions:
                    record = bench(modules[version], rows, env, expected)
                    observations.append(dict(first=first, task=task, version_id=version, **record))
                if idx % 50 == 0:
                    print(first, idx + 1, "of", len(jobs), flush=True)
    return observations


def totals(observations, jobs, sample):
    expected = [(first, task, k, len(rows)) for first, versions in ORDERS
                for task, rows in order(jobs, first) for k in versions]
    check(len(observations) == len(expected), "trial count")
    sums = defaultdict(Counter)
    sets = dict(all=set(jobs), cost=sample, both={
        k for k, rs in jobs.items() if len({r["arm"] for r in rs}) == 2
    })
    for r, (first, task, k, n) in zip(observations, expected, strict=True):
        check((r["first"], r["task"], r["version_id"]) == (first, task, k), "order")
        check(r["requests"] == r["hashes"] == n and r["opam"] == r["version"] ==
              (n if k == "A" else 1), ("discovery accounting", task))
        check(all(math.isfinite(r[x]) and r[x] > 0 for x in ("wall", "cpu")), ("timing", task))
        for name, subset in sets.items():
            if task in subset:
                count = sums[f"{name}-{first}-{k}"]
                count["jobs"] += 1
                count.update({field: r[field] for field in
                              ("requests", "opam", "version", "hashes", "wall", "cpu")})
    return {key: {k: round(v, 6) for k, v in counts.items()} for key, counts in sums.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="new file when measuring, existing file to audit")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--measure", type=Path, help="retained conditions main-study directory")
    args = parser.parse_args()
    repo = args.repo.resolve()
    sys.path.insert(0, str(repo))
    if args.measure:
        check(not args.file.exists(), "use a fresh output file")
        os.nice(15)
    info, jobs, sample = workload(repo, args.measure)
    source = source_ids(repo)
    if args.measure:
        trials = measure(repo, jobs, info)
        check(source == source_ids(repo), "changed implementation")
        data = dict(schema=SCHEMA, baseline=OLD, source=source, cohort=info,
                    trials=trials, summary=totals(trials, jobs, sample))
        with args.file.open("x") as f:
            json.dump(data, f, separators=(",", ":"))
            f.write("\n")
    result = read(args.file)
    check(result["schema"] == SCHEMA and result["baseline"] == OLD and result["source"] == source,
          "wrong implementation")
    check(result["cohort"] == info, "wrong requests")
    check(result["summary"] == totals(result["trials"], jobs, sample), "wrong totals")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
