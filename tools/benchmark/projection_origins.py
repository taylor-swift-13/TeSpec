"""Check the complete modules behind archived proof projections offline.

Use the original source names, staged dependencies and strict Auto compiler.
Compile both declarations without proof scripts and compare every retained
Rocq .glob event in original byte coordinates, including lexical binders.
This check does not change any VC status or contribute to timed proof runs.
Cases with deferred obligations but no projection receipt are reported
separately if the archived requests admit a nontrivial reconstruction.
"""

import argparse
import json
import os
import shutil
import sys
from bisect import bisect_right
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
from itertools import zip_longest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest import auto_original_arm as arm
from spectest import coq_objects, goal_module
from spectest.auto_decide import _valid_roots
from spectest.certificates import goal_interface
from tools.benchmark.effect_study import check, digest, read, sha
from tools.benchmark.projection_study import compact, write
from tools.benchmark.vc_transitions import cases, context, parent_status


def study_cases(folder):
    ledger = compact(folder)
    archive = Path(read(folder / "plan.json")["folder"])
    check(read(archive / "run.json")["binary_sha256"] == ledger["binary_sha256"], "binary")
    wanted = {tuple(row["arm"]): i for i, row in enumerate(ledger["arms"])}
    for key, prov, case in cases(archive):
        if key not in wanted:
            continue
        i = wanted.pop(key)
        row = ledger["arms"][i]
        check(context(prov, case)[0] == row["goal"]
              and sha(Path(case["vc"]["manifest"])) == row["manifest"], key)
        proofs = [
            event["receipt"] for j, on in enumerate(ledger["order"]) if on
            for event in read(folder / f"run-{i}-{j}.json")["events"] if "receipt" in event
        ]
        check(proofs and all(p["compiler"]["declarations"]["projection"] == row["projection"]
                             for p in proofs), key)
        yield key, case, proofs
    check(not wanted, "missing study arms")


def published_cases(folder):
    """Scan only published reports during collection, including callback jobs."""
    binary = read(folder / "run.json")["binary_sha256"]
    reports = [*folder.glob("*/*/report.json"), *folder.glob("fallback/*/*/report.json")]
    for report in sorted(reports):
        job = read(report)
        check(job["provenance"]["binary_sha256"] == binary
              and job["provenance"]["job_sha256"] == sha(report.with_name("job.json")), report)
        for strategy, branch in job["branches"].items():
            data = read(Path(branch["report"]))
            check(data["provenance"]["binary_sha256"] == binary and not branch["itp"].get("model_calls"),
                  report)
            for case in data["results"]:
                yield (*report.parent.parts[-2:], case["id"], strategy), data["provenance"], case


def _projection(vc, raw, names):
    deps = (Path(d["staged"]).read_bytes()
            for f in ("coq_dependencies", "generated_coq_dependencies") for d in vc[f])
    return goal_module.project(raw, names, deps)


def _candidate(case, records):
    """A failed proof may lack a compiler receipt. Reconstruct eligibility
    from all deferred inputs, without claiming compilation or proof success.
    """
    if not records or case.get("auto_guard_recheck"):
        return None
    vc = case["vc"]
    path = Path(vc["files"]["goal"])
    groups = {(r["check_mode"], r["vc"]["kind"]) for r in records}
    if not goal_module.worth_sharing(path.stat().st_size, len(groups)):
        return None
    raw = path.read_bytes()
    names = tuple(dict.fromkeys(r for record in records for r in record["vc"]["proof_roots"]))
    if goal_module.eligible(raw, path.stem, names):
        return _projection(vc, raw, names)
    return None


def projected_cases(folder, partial):
    if not partial:
        manifest = read(folder / "manifest.json")
        expected = set()
        for group in manifest:
            captured = all(p["capture"] == "ok" for p in group["inputs"])
            job = (folder if captured else folder / "fallback") / group["task"]
            check(sha(job / "job.json") == group["paired" if captured else "fallback"]["job_sha256"], job)
            expected.add(job / "report.json")
        actual = set(folder.glob("*/*/report.json")) | set(folder.glob("fallback/*/*/report.json"))
        check(len(manifest) == len(expected) and actual == expected, "incomplete run inventory")
    for key, prov, case in published_cases(folder):
        proofs, deferred = [], []
        for d in case.get("auto_route", {}).get("results", []):
            path = Path(d["artifact"])
            check(sha(path) == d["sha256"], path)
            p = read(path)
            if ("original_decision" in p or p["reason"] in
                    ("original_decide_kernel_checked", "original_refutation_kernel_checked")):
                query = p["input"]
                source = case["vc_results"][p["vc_index"]]
                check(source["auto_decision"] == d and d["vc_index"] == p["vc_index"]
                      and source["proof_roots"] == query["vc"]["proof_roots"], path)
                if _valid_roots(query["vc"]["proof_roots"]):
                    deferred.append(query)
            if not p.get("compiler", {}).get("declarations", {}).get("projection"):
                continue
            i = p["vc_index"]
            vc = case["vc_results"][i]
            check(i == d["vc_index"] and parent_status(case, vc, d) == p["status"] == "VALID"
                  and d["certificate"] == p["certificate"] == "KERNEL_CHECKED"
                  and p["proof_roots"] == vc["proof_roots"] == p["input"]["vc"]["proof_roots"]
                  and sha256(p["proof_program"].encode()).hexdigest() == p["proof_program_sha256"],
                  path)
            proofs.append(p)
        if proofs:
            context(prov, case)
            yield key, case, proofs
        elif candidate := _candidate(case, deferred):
            context(prov, case)
            yield key, dict(case, reconstruction=candidate.evidence()), []


def prepare(case, proofs):
    vc = case["vc"]
    manifest = Path(vc["manifest"])
    check(read(manifest) == {k: v for k, v in vc.items() if k != "manifest"}, manifest)
    goal = Path(vc["files"]["goal"])
    raw = goal.read_bytes()
    h = sha256(raw).hexdigest()
    original = sha(manifest)
    check(h == vc["immutable_sha256"]["goal"], goal)
    if proofs:
        comp = proofs[0]["compiler"]
        obj = comp["declarations"]
        evidence = obj["projection"]
        check(goal.stem == obj["module"], goal)
    else:
        evidence = case["reconstruction"]
        comp = arm._decision_compiler(monotonic() + 20, Path.cwd(), os.environ)
        comp["qcp_prelude_object_sha256"] = arm._check_runtime_prelude(Path(vc["qcip_root"]))
    selected = b"".join(raw[a:b] for a, b in evidence["source_ranges"])
    names = tuple(r for _, r in goal_interface(selected.decode()))
    for p in proofs:
        c = p["compiler"]
        check(p["certificate"] == "KERNEL_CHECKED" and p["goal_sha256"] == h
              and p["manifest_sha256"] == original and set(p["proof_roots"]) <= set(names)
              and all(c[k] == comp[k] for k in ("path", "sha256", "version", "qcp_prelude_object_sha256"))
              and all(c["declarations"][k] == obj[k] for k in ("module", "projection")),
              "inconsistent projection receipts")
    module = goal_module.eligible(raw, goal.stem, names)
    check(module is not None and set(names) <= {r for _, r in goal_interface(raw.decode())}, goal)
    projection = _projection(vc, raw, names)
    check(projection and projection.data == selected and projection.evidence() == evidence, goal)
    env = digest([vc["qcip_root"], *(vc[f] for f in (
        "coq_dependencies", "generated_coq_dependencies", "runtime_dependencies")),
        comp["path"], comp["sha256"], comp["version"], comp["qcp_prelude_object_sha256"]])
    return raw, module, projection, env, comp


def compile_module(folder, vc, raw, module, projection, expected, seconds):
    """Capture checked files before the existing compiler removes its working directory."""
    selected = projection is not None
    source = projection.data if selected else raw
    receipt = folder / "build.json"
    folder.mkdir(exist_ok=True, parents=True)

    @contextmanager
    def capture(prefix):
        with TemporaryDirectory(prefix=prefix, dir=folder) as tmp:
            yield tmp
            for suffix in (".v", ".vo", ".glob"):
                shutil.copyfile(Path(tmp, module.name + suffix), folder / ("goal" + suffix))

    if not receipt.exists():
        info = {}
        program = "".join(f"Check @{module.name}.{r}.\n" for r in module.roots)
        start = monotonic()
        # Force fresh declarations and serialize even independent source imports.
        check(not coq_objects.enabled.get(), "unexpected object store")
        with patch.object(arm, "TemporaryDirectory", capture), patch.object(
            arm, "ThreadPoolExecutor", lambda **_: ThreadPoolExecutor(max_workers=1)
        ):
            log = arm._compile_original(
                vc, None, raw, program, start + seconds,
                goal_module=module, compiler_evidence=info,
                budget=goal_module.GroupBudget(1, roots=module.roots) if selected else None,
            )
        elapsed = monotonic() - start
        (folder / "check.log").write_text(log)
        write(receipt, {"compiler": info, "seconds": round(elapsed, 6),
                        "glob_sha256": sha(folder / "goal.glob")})
    result = read(receipt)
    info = result["compiler"]
    obj = info["declarations"]
    check((folder / "goal.v").read_bytes() == source and obj["module"] == module.name
          and sha(Path(info["path"])) == info["sha256"]
          and not obj["reused"] and obj["object_sha256"] == sha(folder / "goal.vo")
          and result["glob_sha256"] == sha(folder / "goal.glob")
          and obj.get("projection") == (projection.evidence() if selected else None)
          and all(info[k] == expected[k] for k in ("path", "sha256", "version", "qcp_prelude_object_sha256")),
          folder)
    return result


def build(folder, case, proofs, seconds):
    raw, module, projection, env, compiler = prepare(case, proofs)
    stamp = digest([module.name, env, case["vc"]["immutable_sha256"]["goal"], projection.evidence()])
    work = folder / stamp
    for side, view in (("full", None), ("projected", projection)):
        result = compile_module(work / side, case["vc"], raw, module, view, compiler, seconds)
        print(stamp[:10], side, result["seconds"], flush=True)
    return work, raw, module, projection


def events(path, raw, module, spans, projected):
    """Map inclusive .glob locations back to half-open original byte ranges.

    Rocq numbers binders afresh after deletions. Resolve each local use to its
    binder's declaration site; removing the number alone would confuse shadows.
    All other payloads, including notation identities, must agree literally.
    """
    starts, stops, delta = [], [], []
    previous = size = 0
    for a, b in spans:
        check(previous <= a < b <= len(raw), "spans")
        previous = b
        start = size if projected else a
        starts.append(start)
        stops.append(start + b - a)
        delta.append(a - start)
        size += b - a
    bounds = size if projected else len(raw)
    bindings = {}
    with path.open("rb") as stream:
        check(stream.readline().startswith(b"DIGEST ")
              and stream.readline().rstrip() == b"F" + module, "wrong .glob unit")
        for line in stream:
            if line.startswith(b"R"):
                tag, rest = b"R", line[1:]
            else:
                tag, rest = line.split(b" ", 1)
                check(tag in {b"def", b"binder", b"ax", b"modtype"}, line)
            loc, value = rest.rstrip(b"\n").split(b" ", 1)
            a, b = map(int, loc.split(b":"))
            i = bisect_right(starts, a) - 1
            check(0 <= a <= b < bounds, line)
            if i < 0 or a >= stops[i]:
                check(not projected and (i + 1 == len(starts) or b < starts[i + 1]), line)
                continue
            check(b < stops[i], "reference crosses a retained range")
            begin, end = a + delta[i], b + delta[i] + 1
            if tag == b"binder":
                scope, ident = value.split()
                name, _, serial = ident.rpartition(b":")
                check(scope == b"<>" and serial.isdigit() and ident not in bindings
                      and raw[begin:end] == name, line)
                bindings[ident] = str(begin).encode() + b":" + name
                value = name
            elif tag == b"R" and value.endswith(b" var"):
                unit, scope, ident, _ = value.split()
                check(unit == module and scope == b"<>" and ident in bindings, line)
                value = bindings[ident] + b" var"
            yield begin, end, tag, value


def compare(full, sliced, raw, module, projection):
    ordered = zip_longest(
        events(full, raw, module.encode(), projection.spans, False),
        events(sliced, raw, module.encode(), projection.spans, True),
    )
    stats = Counter()
    fingerprint = sha256()
    declared = set()
    for left, right in ordered:
        if left != right:
            raise ValueError(f"resolution mismatch {left!r} != {right!r}")
        begin, end, tag, value = left
        fingerprint.update(b"%d:%d %s %s\n" % (begin, end, tag, value))
        if tag == b"def":
            scope, name = value.split()
            check(scope == b"<>" and raw[begin:end] == name, "declaration")
            declared.add(name.decode())
        if tag == b"R":
            stats["references"] += 1
            if value.endswith(b" var"):
                stats["local_uses"] += 1
            if value.endswith(b" not"):
                stats["notations"] += 1
        else:
            stats[tag.decode()] += 1
    check(declared == projection.names and stats["def"] == len(declared)
          and stats["ax"] > 0 and stats["modtype"] == 1, "incomplete declarations")
    return {"resolution_sha256": fingerprint.hexdigest(), **stats}


def verify_case(folder, key, case, proofs, seconds):
    work, raw, module, projection = build(folder, case, proofs, seconds)
    stats = compare(work / "full/goal.glob", work / "projected/goal.glob",
                    raw, module.name, projection)
    check((work / "full/check.log").read_bytes() == (work / "projected/check.log").read_bytes(),
          "different printer output for the selected goals")
    row = {
        "arm": list(key), "context_sha256": work.name, "module": module.name,
        "goal_sha256": case["vc"]["immutable_sha256"]["goal"],
        "manifest_sha256": sha(Path(case["vc"]["manifest"])),
        "compiler_sha256": read(work / "full/build.json")["compiler"]["sha256"],
        "checks_sha256": sha(work / "full/check.log"),
        "full_bytes": len(raw), "projected_bytes": len(projection.data),
        "projected_sha256": projection.evidence()["source_sha256"],
        "original_definitions": raw.count(b"\nDefinition "),
        "recorded_objects": sorted({p["compiler"]["declarations"]["object_sha256"] for p in proofs}),
        "proof_programs": sorted({p["proof_program_sha256"] for p in proofs}),
        "proved_roots": len({r for p in proofs for r in p["proof_roots"]}),
        **stats,
    }
    for side in ("full", "projected"):
        result = read(work / side / "build.json")
        obj = result["compiler"]["declarations"]
        row[side] = {"glob_sha256": result["glob_sha256"], "object_sha256": obj["object_sha256"],
                     "wrapper_sha256": obj["wrapper_sha256"], "seconds": result["seconds"]}
    # An object digest can vary even across the two archived measurements.
    # Report this separately. Repeat once on any difference and require an
    # identical .glob and identical types printed by the checked wrapper.
    if proofs and row["recorded_objects"] != [row["projected"]["object_sha256"]]:
        again = compile_module(work / "repeat", case["vc"], raw, module, projection,
                               proofs[0]["compiler"], seconds)
        check(again["glob_sha256"] == row["projected"]["glob_sha256"]
              and sha(work / "repeat/check.log") == row["checks_sha256"], "unstable resolution")
        row["repeat_object_sha256"] = again["compiler"]["declarations"]["object_sha256"]
    print(key, stats["references"], "reference events matched", flush=True)
    return row


def summarize(rows):
    seen, totals = set(), Counter()
    for row in rows:
        key = tuple(row["arm"])
        recorded = bool(row["recorded_objects"])
        check(key not in seen and len(key) == 4
              and recorded == bool(row["proof_programs"]) == (row["proved_roots"] > 0)
              and 0 <= row["proved_roots"] <= row["ax"] <= row["def"]
              and row["def"] < row["original_definitions"]
              and 0 < row["projected_bytes"] < row["full_bytes"], key)
        seen.add(key)
        check(row["full"]["wrapper_sha256"] == row["projected"]["wrapper_sha256"]
              and row["modtype"] == 1 and row["references"] >= row.get("local_uses", 0)
              + row.get("notations", 0) + row["ax"], key)
        for field in ("full_bytes", "projected_bytes", "original_definitions", "def", "ax",
                      "references", "local_uses", "notations", "binder", "proved_roots"):
            totals[field] += row.get(field, 0)
        totals["arms"] += 1
        needs_repeat = recorded and row["recorded_objects"] != [row["projected"]["object_sha256"]]
        check(needs_repeat == ("repeat_object_sha256" in row), "repeat inventory")
        totals["repeat_checks"] += int(needs_repeat)
        totals["rebuilt_object_seen"] += int(
            row["projected"]["object_sha256"] in row["recorded_objects"])
    totals["unique_goals"] = len({r["goal_sha256"] for r in rows})
    return dict(totals)


def audit(data):
    """Check the portable inventory and totals. The raw comparison needs both .glob files."""
    check(data["payload_sha256"] == digest({k: v for k, v in data.items() if k != "payload_sha256"})
          and not data["partial"] and data["timeout_seconds"] > 0, "identity or unfinished audit")
    reported = data["final"]
    extra = data["reconstructed"]
    check(reported["binary_sha256"] == extra["binary_sha256"]
          and {tuple(r["arm"]) for r in reported["rows"]}.isdisjoint(
              tuple(r["arm"]) for r in extra["rows"]), "overlapping cohorts")
    totals = {}
    for name in ("study", "final", "reconstructed"):
        group = data[name]
        totals[name] = summarize(group["rows"])
        check((group["rows"] or name == "reconstructed") and group["summary"] == totals[name]
              and all(bool(row["recorded_objects"]) == (name != "reconstructed")
                      for row in group["rows"]), name)
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("final", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--timeout", type=int, default=360)
    parser.add_argument("--partial", action="store_true", help="Provisional scan during collection")
    args = parser.parse_args()
    output = args.output.resolve()
    data = {"partial": args.partial, "timeout_seconds": args.timeout}
    for name, inputs, source in (
        ("study", study_cases(args.study), args.study / "plan.json"),
        ("final", projected_cases(args.final, args.partial), args.final / "run.json"),
    ):
        rows = [verify_case(output / "build", k, c, p, args.timeout) for k, c, p in inputs]
        binary = read(source)["binary_sha256"]
        if name == "final":
            extra = [r for r in rows if not r["recorded_objects"]]
            data["reconstructed"] = {"binary_sha256": binary, "rows": extra, "summary": summarize(extra)}
            rows = [r for r in rows if r["recorded_objects"]]
        data[name] = {"binary_sha256": binary,
                      "rows": rows, "summary": summarize(rows)}
        print(name, data[name]["summary"], flush=True)
    data["payload_sha256"] = digest(data)
    if not args.partial:
        audit(data)
    path = output / ("provisional.json" if args.partial else "origins.json")
    path.write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
