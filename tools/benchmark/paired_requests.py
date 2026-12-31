"""Count retained, successful compiler requests within each paired C-main job.

Extraction checks each arm against its own execution, manifest and compiler
input. The key also contains temporary objects and an environment fingerprint.
Compare that key and the recorded output digest alongside independently rebuilt
inputs. No compiler transcript, solver decision or verdict is replayed here.
Unrecorded failures and retries are outside these counts.
"""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from functools import cache
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from spectest.auto_finite_roots import _QUOTE, _ROOT
from spectest.auto_original_arm import (
    _RUNTIME_PRELUDE,
    _check_runtime_prelude,
    _ground_support,
)
from spectest.auto_post_views import checked_sizes
from spectest.auto_route import scoped_prelude
from spectest.auto_support import _direct, map_obligations
from spectest.auto_vc import path_record
from spectest.certificates import ASSUMPTION_IDENTITIES, strip_comments
from spectest.itp_schedule import bind_proof_roots
from spectest.native_obligations import _obligation_artifacts
from spectest.verdict import _executor_result
from tools.benchmark import effect_study, paired_admissions
from tools.benchmark.effect_study import check, digest, read, sha, unique

SCHEMA = "tespec-paired-requests/v1"
ARMS = ("inline", "modular")
KINDS = ("original", "projection")


def hashes(*values):
    check(
        all(isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v) for v in values),
        "invalid digest",
    )


def context(case, directory, file_hash):
    """Reconstruct the native roots before any Auto decisions."""
    vc = dict(case["vc"])
    manifest = Path(vc.pop("manifest"))
    stdout = Path(case["stdout"])
    for path in (manifest, stdout, Path(vc["source"]), Path(vc["files"]["goal"])):
        check(path.resolve().is_relative_to(directory.resolve()), "foreign arm")
    check(read(manifest) == vc, "changed manifest")
    raw = stdout.read_bytes()
    output = sha256(raw).hexdigest()
    route = case["auto_route"]
    if route["results"] or "executor_sha256" in route:
        check(route.get("executor_sha256") == output, "executor")
    binding = _obligation_artifacts(case, json.loads(raw), allow_automatic=True)
    native = _executor_result(
        raw.decode(), case["returncode"], case["vc"], expected_strategy=directory.name
    )["vc_results"]
    for original, current in zip(native, case["vc_results"], strict=True):
        restored = dict(current)
        if restored.pop("auto_decision", None) is not None:
            restored["status"] = restored.pop("original_status")
        check(original == restored, "changed native VC")
    owners = bind_proof_roots(vc["function"], native, binding)
    deps, sources = {}, {}
    for field in (
        "coq_dependencies",
        "generated_coq_dependencies",
        "runtime_dependencies",
    ):
        for dep in vc[field]:
            name = dep["module"]
            source = Path(dep.get("staged") or dep["source"])
            check(name not in deps and file_hash(source) == dep["sha256"], "dependency")
            if dep.get("compiled"):
                check(
                    file_hash(Path(dep["compiled"])) == dep["compiled_sha256"], "object"
                )
            elif field == "runtime_dependencies":
                sources[name] = dep["sha256"]
            deps[name] = (field, dep["sha256"], dep.get("compiled_sha256"))
    goal = Path(vc["files"]["goal"])
    prelude = _check_runtime_prelude(Path(vc["qcip_root"]))
    identity = digest(
        [
            goal.name,
            vc["immutable_sha256"]["goal"],
            vc["target_layout"],
            vc["qcip_root"],
            prelude,
            deps,
            vc.get("opaque_imports"),
            case.get("auto_guard_recheck"),
        ]
    )
    data = goal.read_bytes()
    check(sha256(data).hexdigest() == vc["immutable_sha256"]["goal"], "goal bytes")
    return data, identity, native, owners, prelude, sources


def original(case, proof, index, ctx, file_hash):
    _, _, native, owners, prelude, sources = ctx
    compiler = proof["compiler"]
    vc = case["vc"]
    roots = proof["proof_roots"]
    check(
        proof["status"] == "VALID"
        and proof["certificate"] == "KERNEL_CHECKED"
        and proof["decision_backend"] == "auto-decide"
        and proof["supported"] is True
        and proof["reason"] == "original_decide_kernel_checked"
        and proof["manifest_sha256"] == file_hash(Path(vc["manifest"]))
        and proof["goal_sha256"] == vc["immutable_sha256"]["goal"]
        and proof["input"] == path_record(vc["target_layout"], native[index])
        and roots
        and roots == native[index]["proof_roots"]
        and all(owners.get("proof_of_" + r) == index for r in roots),
        "unbound original proof",
    )
    program = proof["proof_program"]
    check(
        sha256(program.encode()).hexdigest() == proof["proof_program_sha256"]
        and re.findall(r"(?m)^Lemma checked_(\d+) : (\w+)\.$", program)
        == [(str(i), name) for i, name in enumerate(roots)]
        and re.findall(r"(?m)^Print Assumptions checked_(\d+)\.$", program)
        == list(map(str, range(len(roots)))),
        "proof source",
    )
    sizes = checked_sizes(case)
    assumptions = proof["assumptions"]
    check(
        set(assumptions)
        <= set(ASSUMPTION_IDENTITIES.values()) | {s[0] for s in sizes.values()}
        and proof.get("checked_layout_sizes", [])
        == [
            {"identity": ident, "alias": tag, "bytes": width}
            for ident, tag, width in sizes.values()
            if ident in assumptions
        ],
        "unverified assumption",
    )
    libraries = {k: sha256(v).hexdigest() for k, v in _ground_support(program).items()}
    check(
        compiler["version"]
        and file_hash(Path(compiler["path"]))
        == compiler["sha256"]
        == compiler["paired_original"]["compiler_sha256"]
        and compiler["qcp_prelude_object_sha256"] == prelude
        and compiler.get("compiled_runtime_sources", {}) == sources
        and compiler.get("proof_dependencies", {}) == libraries,
        "compiler context",
    )
    tool = {
        k: v
        for k, v in compiler.items()
        if k not in {"paired_original", "dependency_cache_hit"}
    }
    return program, [roots], digest([tool, sizes, assumptions])


def projection(case, raw):
    """Rebuild the quotation in source order, including any auxiliary spatial roots."""
    s = case["support"]
    mapping = map_obligations(case, strip_comments(raw.decode()))
    check(s["mapping"] == mapping, "projection mapping")
    paths = [v["proof_roots"] for v in case["vc_results"]]
    spatial = [[r["target"]] for r in mapping["spatial"]]
    groups = (paths if s.get("direct_reason") else []) + spatial
    roots = [n for g in groups for n in g]
    check(
        groups
        and all(groups)
        and len(set(roots)) == len(roots) <= 64
        and len(raw) <= 131072,
        "projection groups",
    )
    program = [_QUOTE, _ROOT]
    for i, name in enumerate(roots):
        program.append(
            f'Goal {name}. Proof. unfold {name}. idtac "ROOT_{i}". '
            f'tsp_root. idtac "END_{i}". Abort.\n'
        )
    # Support is a separate diagnostic. Different solver outcomes on equal
    # quotations are permitted. Each arm must account for its own queries.
    if s["stage"] in ("complete", "solver"):
        answers = s["decisions"]
        check(
            s["path_queries"] == len(paths)
            and s["spatial_queries"] == len(spatial)
            and len(answers) == len(paths) + len(spatial)
            and set(answers) <= {"sat", "unsat", "unknown"}
            and s["replay"] == Counter(answers),
            "projection decisions",
        )
        unknown = [i for i, result in enumerate(answers) if result == "unknown"]
        check(
            (
                s["stage"] == "complete"
                and s["status"] == "SUPPORTED"
                and s["reason"] == "finite_linear"
                and not unknown
            )
            or (
                s["stage"] == "solver"
                and s["reason"] == "solver_unknown"
                and unknown
                and s["status"] in {"INCOMPLETE", "RESOURCE_LIMIT"}
                and [x["query"] for x in s["unresolved"]] == unknown
            ),
            "projection status",
        )
    else:
        check(
            s["stage"] == "projection"
            and not s["replay"]
            and s["status"] in {"INCOMPLETE", "RESOURCE_LIMIT", "UNSUPPORTED"},
            "projection rejection",
        )
    return "".join(program), groups, None


def receipt(marker, ctx, rebuilt, index, status):
    raw, identity = ctx[:2]
    suffix, groups, extra = rebuilt
    program = raw + (suffix + f"\nRequire {_RUNTIME_PRELUDE}.\n").encode()
    check(marker["program_sha256"] == sha256(program).hexdigest(), "compiler input")
    evidence = digest([identity, len(raw), marker["program_sha256"], groups, extra])
    return {
        "index": index,
        "status": status,
        "owner": marker["owner"],
        "shared": marker["shared"],
        "request": marker["request_sha256"],
        "log": marker["log_sha256"],
        "compiler": marker["compiler_sha256"],
        "evidence": evidence,
        "groups": len(groups),
        "roots": sum(map(len, groups)),
    }


def requests(case, directory, file_hash):
    @cache
    def ctx():
        return context(case, directory, file_hash)

    records = case.get("vc_results", [])
    decisions = unique(case["auto_route"]["results"], lambda d: d["vc_index"])
    folder = directory / "auto" / case["id"]
    check(
        decisions
        == {
            i: r["auto_decision"] for i, r in enumerate(records) if "auto_decision" in r
        }
        and set(folder.glob("vc-*.json"))
        == {folder / f"vc-{i:04d}.json" for i in decisions},
        "decision inventory",
    )
    for i, dec in decisions.items():
        path = folder / f"vc-{i:04d}.json"
        check(
            path == Path(dec["artifact"])
            and path.resolve().is_relative_to(directory.resolve())
            and file_hash(path) == dec["sha256"],
            "artifact",
        )
        proof = read(path)
        check(
            all(
                proof[k] == dec[k]
                for k in ("vc_index", "status", "reason", "certificate")
            ),
            "decision identity",
        )
        tool = proof.get("compiler", {})
        eligible = (
            dec["reason"] == "original_decide_kernel_checked"
            and "batch_roots" not in proof
            and "declarations" not in tool
        )
        check(("paired_original" in tool) == eligible, "original marker")
        if eligible:
            check(
                records[i]["status"] == "VALID"
                and records[i]["original_status"] == "UNKNOWN",
                "original verdict",
            )
            rebuilt = original(case, proof, i, ctx(), file_hash)
            yield (
                "original",
                receipt(tool["paired_original"], ctx(), rebuilt, i, proof["status"]),
            )

    s = case["support"]
    if s["stage"] in ("complete", "solver"):
        source = strip_comments(ctx()[0].decode())
        with scoped_prelude(case, set(), records):
            reason = _direct(case, source, [])
        check(s.get("direct_reason", "finite_linear") == reason, "projection path")
        quoted = reason != "finite_linear" or bool(s["mapping"]["spatial"])
        check(("paired_projection" in s) == quoted, "projection marker")
    if "paired_projection" in s:
        rebuilt = projection(case, ctx()[0])
        yield (
            "projection",
            receipt(s["paired_projection"], ctx(), rebuilt, None, s["status"]),
        )


def summarize(inputs, receipts):
    points = unique(inputs, lambda row: (row["task"], row["id"]))
    check(points, "empty run")
    for (task, name), row in points.items():
        check(
            re.fullmatch(r"(?:fe|qcp)/[\w.-]+", task)
            and re.fullmatch(r"[\w.-]+", name),
            "unexpected identifier",
        )
        a, b = row["inline"], row["modular"]
        if a == b == "INVALID":
            check(row["paired"] == "INVALID", "paired input exclusion")
            continue
        check(
            {a, b} <= {"PASS", "FAIL", "UNKNOWN"}
            and row["paired"]
            == (
                "FAIL"
                if "FAIL" in (a, b)
                else "PASS"
                if a == b == "PASS"
                else "UNKNOWN"
            ),
            "paired verdict",
        )
    unique(
        receipts, lambda x: tuple(x[k] for k in ("task", "id", "arm", "kind", "index"))
    )
    by_request = defaultdict(list)
    for r in receipts:
        hashes(r["request"], r["compiler"], r["log"], r["evidence"])
        check(
            (r["task"], r["id"]) in points
            and points[r["task"], r["id"]]["paired"] != "INVALID"
            and r["arm"] in ARMS
            and r["owner"] in ARMS
            and r["shared"] is (r["owner"] != r["arm"])
            and type(r["groups"]) is type(r["roots"]) is int
            and 0 < r["groups"] <= r["roots"],
            "unbound request",
        )
        if r["kind"] == "original":
            check(
                type(r["index"]) is int
                and r["index"] >= 0
                and r["status"] == "VALID"
                and r["groups"] == 1,
                "original status",
            )
        else:
            check(
                r["kind"] == "projection"
                and r["index"] is None
                and r["status"]
                in {"SUPPORTED", "INCOMPLETE", "RESOURCE_LIMIT", "UNSUPPORTED"},
                "projection status",
            )
        by_request[r["task"], r["request"]].append(r)

    counts = {
        k: Counter(
            requests=0,
            compilations=0,
            reused=0,
            same_input_reuses=0,
            other_input_reuses=0,
            ambiguous_input_reuses=0,
        )
        for k in KINDS
    }
    reused = set()
    for group in by_request.values():
        owners = [x for x in group if not x["shared"]]
        common = ("kind", "owner", "compiler", "log", "evidence", "groups", "roots")
        check(
            owners and len({tuple(x[k] for k in common) for x in group}) == 1,
            "missing owner or different compilation",
        )
        tally = counts[group[0]["kind"]]
        tally["requests"] += len(group)
        tally["compilations"] += len(owners)
        for x in group:
            if x["shared"]:
                reused.add((x["task"], x["id"]))
                tally["reused"] += 1
                relation = (
                    "ambiguous"
                    if len(owners) > 1
                    else "same"
                    if owners[0]["id"] == x["id"]
                    else "other"
                )
                tally[relation + "_input_reuses"] += 1
    return dict(
        inputs=len(points),
        tasks=len({k[0] for k in points}),
        reused_inputs=len(reused),
        reused_tasks=len({k[0] for k in reused}),
        **counts,
    )


def audit(data):
    """Recompute totals and reconcile every consumer with its in-job owner."""
    check(
        data["schema"] == SCHEMA
        and type(data["excluded_callbacks"]) is int
        and data["excluded_callbacks"] >= 0,
        "metadata",
    )
    hashes(data["binary_sha256"], data["manifest_sha256"])
    result = summarize(data["inputs"], data["receipts"])
    check(data["summary"] == result, "request summary")
    return result


def collect(folder):
    folder = folder.resolve()
    # Validate manifest completeness, captured memory, branch provenance,
    # source identities and joint decisions before extracting any requests.
    base = paired_admissions.audit(folder)
    policies = {}
    _, inventory = effect_study.collect(folder, policies=policies)
    effect_study.check_policies(policies, policies)
    inputs, receipts = [], []
    file_hash = cache(sha)
    for group in read(folder / "manifest.json"):
        if "fallback" in group:
            continue
        task = group["task"]
        report = read(folder / task / "report.json")
        for pair in report["results"]:
            name = pair["id"]
            facts, values = inventory[(*task.split("/"), name)]
            check(
                facts["entry"] == "C" and pair["status"] == values["paired"], "C pair"
            )
            inputs.append(
                dict(task=task, id=name, **{k: values[k] for k in (*ARMS, "paired")})
            )
        for arm in ARMS:
            path = Path(report["branches"][arm]["report"])
            for case in read(path)["results"]:
                if case.get("vc"):
                    check(case["vc"]["function"] == report["function"], "wrong target")
                for kind, item in requests(case, path.parent, file_hash):
                    receipts.append(
                        dict(task=task, id=case["id"], arm=arm, kind=kind, **item)
                    )
    check(len(inputs) == base["total"]["inputs"], "C denominator")
    data = {
        k: base[k] for k in ("binary_sha256", "manifest_sha256", "excluded_callbacks")
    }
    data.update(
        schema=SCHEMA,
        inputs=inputs,
        receipts=receipts,
        summary=summarize(inputs, receipts),
    )
    audit(data)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    data = collect(args.raw)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n")
    print(json.dumps(data["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
