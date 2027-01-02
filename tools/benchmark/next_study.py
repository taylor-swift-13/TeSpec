"""Compare two independent fixed-budget C-driver runs against the published panel.

Give --previous a published study's final directory and --current the new final
directory. Both require final.log. Only legacy runs store callback drivers
in a sibling directory. --verify re-extracts raw reports.
--audit checks portable evidence against the published
inputs, call outcomes and VC identities. Neither operation pools verdicts.
Starting with the successor to indices, both archives must also supply
frozen.sha256 alongside final.log. The integrated driver transition records
both launcher hashes and reconstructs the former control and job commitments.
The portable record contains no host paths.
"""
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from operator import itemgetter
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import credit_study as credit, paired_repeat as pair
from tools.benchmark.effect_study import check, digest, read, sha, unique

BASELINE = credit.EVIDENCE / "credits.json"
SNAPSHOT = credit.EVIDENCE / "snapshot.json"
UNIFIED = credit.EVIDENCE / "unified.json"
RESOURCES = credit.EVIDENCE / "resources.json"
# In publication order. Only fixed-budget runs can be parents. A continuation
# has a different selection policy even when its C entries are unchanged.
FOLDS = credit.EVIDENCE / "folds.json"
INDICES = credit.EVIDENCE / "indices.json"
FIBERS = credit.EVIDENCE / "fibers.json"
RECOVERY = credit.EVIDENCE / "recovery.json"
REFOLD = credit.EVIDENCE / "refold.json"
INTERFACES = credit.EVIDENCE / "interfaces.json"
GUARDED = credit.EVIDENCE / "guarded.json"
BOUNDARIES = credit.EVIDENCE / "boundaries.json"
PREMISES = credit.EVIDENCE / "premises.json"
REALIZATIONS = credit.EVIDENCE / "realizations.json"
SCOPES = credit.EVIDENCE / "scopes.json"
LINKS = credit.EVIDENCE / "links.json"
SCHEDULING = credit.EVIDENCE / "scheduling.json"
EVENTS = credit.EVIDENCE / "events.json"
SIGNATURES = credit.EVIDENCE / "signatures.json"
RESUMPTION = credit.EVIDENCE / "resumption.json"
DELTAS = (UNIFIED, RESOURCES, FOLDS, INDICES, FIBERS, RECOVERY, REFOLD, INTERFACES, GUARDED, BOUNDARIES, PREMISES, REALIZATIONS, SCOPES, LINKS, SCHEDULING, EVENTS, SIGNATURES, RESUMPTION)
SCHEMA = "tespec-paired-delta/v1"
vc_key = itemgetter(*pair.panel.KEY, "arm", "index")
MODULE = re.compile(r"spectest/[A-Za-z_]\w*\.(?:py|v)")
RUNNER = "tools/benchmark/main_study.py"
CALLBACKS = "tools/benchmark/callback_study.py"
# Last frozen launcher using a separate pool for callback drivers.
SEPARATE_RUNNER = "9baccd9f5ee88c6d4582c8818f2916deb28491553a6f8376702d91fdef743308"


def release(folder, *, live=False):
    """Verify the archived native pair. Source hashes come from that run, not HEAD."""
    frozen = {}
    for row in (folder.parent / "frozen.sha256").read_text().splitlines():
        fingerprint, name = row.split("  ", 1)
        check(name and name not in frozen and re.fullmatch("[0-9a-f]{64}", fingerprint),
              "frozen inventory")
        frozen[name] = fingerprint
    stamp, = (p for p in frozen if p.endswith(".build.json"))
    binary = stamp.removesuffix(".build.json")
    build = read(Path(stamp))
    stamp_hash = frozen.pop(stamp)
    check(binary in frozen and sha(Path(stamp)) == stamp_hash
          and sha(Path(binary)) == frozen.pop(binary) == build["binary_sha256"]
          and build["schema"] == "tespec-executor-build/v1"
          and build["build_type"] == "Release" and build["sac_branch"] == "tespec"
          and build["source_dirty"] is False and build["smt_source_dirty"] is False,
          "executor build")
    modules = {p: frozen.pop(p) for p in sorted(frozen) if MODULE.fullmatch(p)}
    check("tools/benchmark/main_study.py" in frozen and "spectest/__init__.py" in modules,
          "incomplete frozen inventory")
    if live:
        check(modules == {f"spectest/{p.name}": sha(p) for p in (ROOT / "spectest").iterdir()
                          if MODULE.fullmatch(f"spectest/{p.name}")},
              "changed continuation frontend")
        check(all(sha(ROOT / p) == h for p, h in frozen.items()), "changed experiment control")
    # Compare build settings independently of the machine, build time and revision.
    settings = {k: v for k, v in build.items()
                if k not in ("source_worktree", "built_utc", "sac_revision", "binary_sha256")}
    result = {
        "binary_sha256": build["binary_sha256"], "build_sha256": stamp_hash,
        "sac_revision": build["sac_revision"], "smt_revision": build["smt_revision"],
        "frontend_sha256": modules, "controls_sha256": digest([frozen, settings]),
    }
    if CALLBACKS in frozen:
        # Commit to the entire new inventory. Reconstruct the old commitment
        # separately so changing any other control still fails the comparison.
        legacy = dict(frozen)
        legacy.pop(CALLBACKS)
        legacy[RUNNER] = SEPARATE_RUNNER
        result["c_main_runner"] = dict(main=frozen[RUNNER], callbacks=frozen[CALLBACKS],
                                       previous_controls=digest([legacy, settings]))
    return result


def check_versions(versions, prior):
    """Pin the old endpoint to its publication, then check the allowed differences."""
    old, new = versions
    hashes = ("binary_sha256", "build_sha256", "controls_sha256")
    commits = ("sac_revision", "smt_revision")
    for r in versions:
        modules = r["frontend_sha256"]
        if "c_main_runner" in r:
            stamp = r["c_main_runner"]
            check(set(stamp) == {"main", "callbacks", "previous_controls"}
                  and all(re.fullmatch("[0-9a-f]{64}", h) for h in stamp.values()),
                  "invalid driver inventory")
        check(set(r) - {"c_main_runner"} == {*hashes, *commits, "frontend_sha256"}
              and all(re.fullmatch("[0-9a-f]{64}", r[k]) for k in hashes)
              and all(re.fullmatch("[0-9a-f]{40}", r[k]) for k in commits)
              and "spectest/__init__.py" in modules
              and all(MODULE.fullmatch(k) and re.fullmatch("[0-9a-f]{64}", v)
                      for k, v in modules.items()), "malformed release")
    if "versions" in prior:
        check(old == prior["versions"][1], "previous release")
    else:
        checkpoint = read(SNAPSHOT)["releases"][1]
        check(all(old[k] == checkpoint[k] for k in (*commits, "binary_sha256")), "checkpoint release")
    changed = old["binary_sha256"] != new["binary_sha256"]
    controls = new["controls_sha256"]
    if "c_main_runner" in new and "c_main_runner" not in old:
        controls = new["c_main_runner"]["previous_controls"]
        check(not changed and controls != new["controls_sha256"], "driver transition")
    else:
        check(old.get("c_main_runner") == new.get("c_main_runner"), "changed driver inventory")
    check(old["controls_sha256"] == controls
          and old["frontend_sha256"].keys() <= new["frontend_sha256"].keys()
          and old["smt_revision"] == new["smt_revision"]
          and changed == (old["sac_revision"] != new["sac_revision"])
          and changed == (old["build_sha256"] != new["build_sha256"]), "release pair")
    return old["binary_sha256"], new["binary_sha256"]


def executor_after(delta, previous):
    """Historical deltas inherit the executor. Later ones identify both endpoints."""
    if "versions" not in delta:
        return previous
    old, new = delta["versions"]
    check(old["binary_sha256"] == previous, "previous executor")
    return new["binary_sha256"]


def panel_after(panel, delta):
    panel = extend_layouts(panel, delta.get("first_layouts"))
    binary = executor_after(delta, panel["fixed"]["binary_sha256"])
    fixed = pair.transition_fixed(panel["fixed"], delta.get("c_main_transition"), delta["run"], panel["inputs"])
    result = dict(panel, repeat=delta["run"], fixed=dict(fixed, binary_sha256=binary),
                  inputs=credit.apply_changes(panel["inputs"], delta["changes"]))
    if "versions" in delta:
        result["release"] = delta["versions"][1]
    return result


PREFLIGHT = {"schema": "sac-spec-test-preflight/v1", "status": "PARSED",
             "execution": "NOT_RUN", "precondition": "NOT_CHECKED"}


def archived_preflight(previous, row, arm, binary):
    """Parse the old unspecialized C source, without invoking today's candidate search."""
    from spectest import core

    suite, task, uid = pair.key(row)
    base = previous if row["entry"] == "C" else pair.callback_folder(previous)
    folder = base / suite / task
    report = read(folder / "report.json")
    paired = read(folder / "job.json")
    path = Path(report["branches"][arm]["report"])
    check(path.resolve().is_relative_to(folder.resolve()), "foreign branch")
    branch = read(path)
    case = unique(branch["results"], itemgetter("id"))[uid]
    job_path = path.with_name("job.json")
    job = read(job_path)
    expected = dict(paired["qcp"], execution=arm, call_vc=True,
                    assertion_vc=arm == "modular", invariant_vc=True)
    check(paired["qcp"]["execution"] == "both"
          and {k: v for k, v in job.items() if k != "output_dir"} == dict(paired, qcp=expected),
          "changed branch job")
    bind = unique(job["binds"], itemgetter("id"))[uid]
    check(branch["layout"]["status"] == "not_required" and not case.get("vc")
          and case["reason"] == "no_concrete_candidate" and case["status"] == "UNKNOWN"
          and not job.get("spec_file") and not bind.get("externals")
          and job["function"] == row["function"] and job.get("spec") == row["spec"]
          and digest(bind) == row["bind_sha256"], "not a missing candidate layout")
    src = Path(job["source"])
    cfg = core._parse_qcp_config(job, job_path.parent, src.parent)
    text = core.read_source_text(src)
    includes = core.source_with_local_includes(src, cfg.include_dirs, primary_source=text)
    prov = core._report_provenance(src, job_path, cfg.binary, cfg.qcip_root, includes)
    check(prov == branch["provenance"] and cfg.execution_strategy == arm
          and prov["binary_sha256"] == binary and prov["source_sha256"] == row["source_sha256"]
          and prov["runtime_source_sha256"] == row["runtime_sha256"], "changed layout inputs")
    with TemporaryDirectory() as tmp:
        source = Path(tmp) / "input.c"
        source.write_text(core._relocate_strategy_includes(text, src))
        cmd = core._qcp_command(cfg, source, job["function"], bind.get("spec", job.get("spec")),
                                Path(tmp) / "vc")
        cmd.extend(["--concrete-entry" if arm == "modular" else "--concrete-instance",
                    "--spec-test-preflight"])
        run = subprocess.run(cmd, cwd=cfg.binary.parent.parent, timeout=cfg.timeout_seconds,
                             capture_output=True, check=True)
        raw = json.loads(run.stdout)
    check(sha(cfg.binary) == binary and sha(src) == prov["source_sha256"]
          and core.source_with_local_includes(src, cfg.include_dirs) == includes
          and raw["target_layout"]["schema"] == "sac-target-layout/v1"
          and raw["target_layout"]["architecture_bits"] == cfg.architecture_bits
          and all(raw.get(k) == v for k, v in PREFLIGHT.items()), "invalid preflight")
    return {**PREFLIGHT, "target_layout": raw["target_layout"], "provenance": prov}


def witnessed_layouts(panel, left, right, *, previous=None):
    """Record the first ABI digest printed on a replay.

    Use the old raw VC when present. Only an entry that never reached the
    executor can instead supply a separate, non-executing parser receipt.
    """
    _, _, old, before = left
    _, _, new, after = right
    records = []
    for row in panel["inputs"]:
        key = pair.key(row)
        for arm in pair.ARMS:
            field = arm + "_layout_sha256"
            if row[field] or not new[key][0][field]:
                continue
            target = new[key][0][field]
            record = dict(zip(pair.panel.KEY, key), arm=arm, after_target_layout_sha256=target)
            check(not old[key][0][field] and old[key][1][arm] == "UNKNOWN"
                  and after.get((key, arm)) == (target, "bound"),
                  (key, arm, "unconfirmed first layout"))
            if (key, arm) not in before and previous is not None:
                check(old[key][1][arm + "_reason"] == "no_concrete_candidate"
                      and left[0]["binary_sha256"] == right[0]["binary_sha256"]
                      == panel["fixed"]["binary_sha256"], "ineligible layout preflight")
                proof = archived_preflight(previous, row, arm, left[0]["binary_sha256"])
                prior = digest(proof["target_layout"])
                record["before_preflight"] = proof
            else:
                check(before.get((key, arm)) == (target, "not_required"),
                      (key, arm, "unconfirmed first layout"))
                prior = before[key, arm][0]
                record["before_target_layout_sha256"] = prior
            check(prior == target, "changed preflight layout")
            old[key][0][field] = prior
            records.append(record)
    return records


def extend_layouts(panel, records):
    """Complete the portable comparison metadata without altering the parent."""
    if not records:
        return panel
    inputs = [dict(r) for r in panel["inputs"]]
    rows = unique(inputs, pair.key)
    for record in records:
        key, arm = pair.key(record), record["arm"]
        check(key in rows and arm in pair.ARMS, "foreign layout")
        r, field = rows[key], arm + "_layout_sha256"
        if "before_preflight" in record:
            proof = record["before_preflight"]
            prov = proof["provenance"]
            check("before_target_layout_sha256" not in record
                  and r["repeat"][arm + "_reason"] == "no_concrete_candidate"
                  and all(proof.get(k) == v for k, v in PREFLIGHT.items())
                  and prov["binary_sha256"] == panel["fixed"]["binary_sha256"]
                  and prov["source_sha256"] == r["source_sha256"]
                  and prov["runtime_source_sha256"] == r["runtime_sha256"]
                  and all(re.fullmatch("[0-9a-f]{64}", prov[k])
                          for k in ("job_sha256", "included_source_sha256")), "invalid prior preflight")
            prior = digest(proof["target_layout"])
        else:
            check(r["repeat"].get(arm + "_reason") != "no_concrete_candidate",
                  "missing prior preflight")
            prior = record["before_target_layout_sha256"]
        check(not r[field] and r["repeat"][arm] == "UNKNOWN"
              and re.fullmatch("[0-9a-f]{64}", prior)
              and prior == record["after_target_layout_sha256"], "changed layout")
        r[field] = prior
    return dict(panel, inputs=inputs)


def _lineage(fingerprint):
    """Replay a finite prefix. Never follow a parent pointer supplied by a delta."""
    ref, prior = read(credit.REFERENCE), read(BASELINE)
    manifests = [ref[k]["manifest_sha256"] for k in pair.RUNS] + [prior["run"]["manifest_sha256"]]
    if fingerprint == sha(BASELINE):
        check(prior["summary"] == credit.summarize(prior), "previous study")
        panel = dict(ref, repeat=prior["run"], inputs=credit.apply_changes(ref["inputs"], prior["changes"]))
        return panel, prior, manifests

    from tools.benchmark import snapshot_study

    # This checkpoint also changed the executor. Its own verifier authenticates
    # the intervening run, both releases and the unchanged execution policy.
    prior = read(SNAPSHOT)
    actual = sha(SNAPSHOT)
    panel = snapshot_study.panel_after(prior)
    manifests.extend((read(snapshot_study.BASELINE)["run"]["manifest_sha256"],
                      prior["run"]["manifest_sha256"]))
    check(len(set(manifests)) == len(manifests), "archive reused")
    for path in DELTAS:
        if actual == fingerprint:
            break
        delta = read(path)
        check(delta["baseline_sha256"] == actual, "broken or cyclic study chain")
        check(delta["summary"] == _summarize(delta, panel, prior, manifests), "previous totals")
        panel = panel_after(panel, delta)
        manifests.append(delta["run"]["manifest_sha256"])
        prior, actual = delta, sha(path)
    check(fingerprint == actual, "unknown published baseline")
    return panel, prior, manifests


def published(fingerprint=None):
    """Keep the first run for the CN join and the latest for the comparison."""
    panel, prior, manifests = _lineage(sha(BASELINE) if fingerprint is None else fingerprint)
    return panel, prior, manifests[-2]


def build(previous, current):
    for a, b in ((previous, current), (pair.callback_folder(previous), pair.callback_folder(current)),
                 (previous.parent / "final.log", current.parent / "final.log")):
        check(not a.samefile(b), "need independent archives")
    manifest = sha(previous / "manifest.json")
    sources = [p for p in (BASELINE, SNAPSHOT, *DELTAS) if read(p)["run"]["manifest_sha256"] == manifest]
    check(len(sources) == 1, "expected one published reference archive")
    baseline, = sources
    panel, prior, _ = published(sha(baseline))
    versions, executors = None, None
    if baseline == INDICES or "versions" in prior:
        versions = [release(previous), release(current)]
        executors = check_versions(versions, prior)
        check(executors[0] == panel["fixed"]["binary_sha256"], "previous executor")
    external = {pair.key(r) for r in panel["inputs"] if r["external"]}
    left, right = credit.extract(previous), credit.extract(current)
    layouts = witnessed_layouts(panel, left, right, previous=previous)
    panel = extend_layouts(panel, layouts)
    runs = pair.compare(left, right, external, executor_pair=executors)
    check(runs["primary"] == prior["run"], "wrong previous archive")
    check(credit.accounts(previous, panel["inputs"], panel["fixed"]["binary_sha256"])
          == (prior["accounts"], prior["reuse"]), "previous proof receipts")
    if versions:
        panel = dict(panel, fixed=dict(panel["fixed"], binary_sha256=executors[1]))
    if transition := runs.get("c_main_transition"):
        panel = dict(panel, fixed=pair.transition_fixed(panel["fixed"], transition, runs["repeat"],
                                                        panel["inputs"]))
    data = credit.delta(previous, current, panel, runs, "repeat", SCHEMA, baseline)
    if transition:
        data["c_main_transition"] = transition
    if versions:
        data["versions"] = versions
    if layouts:
        data["first_layouts"] = layouts
    return data


def check_inventory(prior, data):
    """Recover every formerly open query, including newly opened old successes."""
    expected = {}
    for group, prefix in (("previous_open", "after"), ("current_only", "before")):
        for item in prior[group]:
            if prefix == "after" and item["result"] != "UNKNOWN":
                continue
            k = vc_key(item)
            check(k not in expected, "duplicate historical VC")
            expected[k] = (item[prefix + "_identity"], item[prefix + "_local"], item)
    forward = unique(data["previous_open"], vc_key)
    reverse = unique(data["current_only"], vc_key)
    check(forward.keys() == expected.keys(), "missing or extra historical VC")
    for k, r in forward.items():
        identity, local, old = expected[k]
        check(identity == r["before_identity"] and local == r["before_local"] and
              all(r[f] == old[f] for f in ("kind", "roots", "original_goal_sha256")),
              ("different historical VC", k))
        if k in reverse:
            other = reverse[k]
            check(r["result"] == other["result"] == "CHANGED"
                  and r["before_identity"] == other["after_identity"]
                  and r["after_identity"] == other["before_identity"], "inconsistent reverse VC")
    # Unresolved pairs may have different underlying VC inventories even
    # when every arm retains its verdict. Match kinds per input and arm.
    pending = defaultdict(Counter)
    for k, r in forward.items():
        if r["result"] == "UNKNOWN":
            pending[k[:4]][r["kind"]] += 1
    for k, r in reverse.items():
        check(r["result"] != "UNKNOWN", "duplicate current VC")
        pending[k[:4]][r["kind"]] += 1
    for r in data["pending"]:
        check(dict(pending[(*pair.key(r), r["arm"])]) == r["queries"], "per-arm open VCs")


def _summarize(data, panel, prior, manifests, *, table=None):
    check(data["schema"] == SCHEMA and isinstance(data["baseline_sha256"], str)
          and data["comparison_sha256"] == sha(credit.COMPARISON), "published baseline")
    # New evidence contains logical IDs and digests. Fail before publication if
    # a compiler diagnostic, a file name or a host-specific path slips through.
    check(not re.search(r'"/|[a-zA-Z]:\\\\|/Users/|/home/|/private/|/tmp/|/var/folders/',
                        json.dumps(data, ensure_ascii=False)), "nonportable evidence")
    check(data["run"]["manifest_sha256"] not in manifests, "archive reused")
    required = data["baseline_sha256"] == sha(INDICES) or "versions" in prior
    check(("versions" in data) == required, "release inventory")
    if required:
        check_versions(data["versions"], prior)
        executor_after(data, panel["fixed"]["binary_sha256"])
        check(("c_main_runner" in data["versions"][1]) == ("c_main" in data["run"]),
              "driver inventory does not match run")
    check_inventory(prior, data)
    panel = extend_layouts(panel, data.get("first_layouts"))
    panel = dict(panel, fixed=pair.transition_fixed(panel["fixed"], data.get("c_main_transition"),
                                                    data["run"], panel["inputs"]))
    summary = credit.summarize_runs(data, panel, table=table)
    if required:
        summary["versions_sha256"] = digest(data["versions"])
    if any("before_preflight" in rec for rec in data.get("first_layouts", ())):
        check(required and data["versions"][0]["binary_sha256"] == data["versions"][1]["binary_sha256"],
              "ineligible layout preflight")
        summary["first_layouts_sha256"] = digest(data["first_layouts"])
    return summary


def summarize(data, *, table=None):
    return _summarize(data, *_lineage(data["baseline_sha256"]), table=table)


def main():
    credit.run_cli(__doc__, ("previous", "current"), build, summarize)


if __name__ == "__main__":
    main()
