"""Check the archived paired CN trials locally. No compiler is needed."""

import argparse
import csv
import json
import os
import re
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import fulminate_replay as replay

CATALOG = ROOT / "benchmark/cn-qcp"
ARCHIVE = CATALOG / "replay"
PROFILES = ("original", "compat")
STAGES = ("instrument", "compile", "link", "execute")
OUTCOMES = ("PASS", "FAIL", "UNKNOWN", "RUNTIME_FAILURE")


def require(valid, message):
    if not valid:
        raise ValueError(message)


def digest(text):
    return sha256(text.encode()).hexdigest()


def table(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def identities(folder):
    files = ["comparison.csv", "logs.json", "toolchain.json", "verification.json"]
    checksums = "".join(f"{replay._hash(folder / name)}  {name}\n" for name in files)
    require(
        checksums.encode() == (folder / "SHA256SUMS").read_bytes(),
        "Archive checksum mismatch",
    )
    meta = json.loads((folder / "toolchain.json").read_bytes())
    build = json.loads(
        (ROOT / "benchmark/formaleval/runtime/toolchain.json").read_bytes()
    )
    for key in ("sources", "receipt_sha256", "runtimes", "platform", "packages"):
        require(meta[key] == build[key], f"Different {key} in shared CN build")
    for key in ("cn", "clang", "z3"):
        require(
            meta["tools"][key]["sha256"] == build["tools"][key]["sha256"],
            f"Changed {key}",
        )
    for package, commit in (("cn", replay.CN_COMMIT), ("cerberus", replay.CERB_COMMIT)):
        source = meta["sources"][package]
        require(
            source["commit"] == commit and not source["tracked_changes"],
            f"Unexpected {package} revision",
        )
    for file in ("cases.csv", "pairs.csv"):
        require(
            meta["source_tables"][file] == replay._hash(CATALOG / file),
            f"Changed {file}",
        )
    support = {
        file.relative_to(ROOT).as_posix(): replay._hash(file)
        for file in sorted(
            (ROOT / "benchmark/programs").glob("*/compat/**/*-runtime.c")
        )
    }
    require(support == meta["link_support"]["sources"], "Changed allocator sources")
    return {
        "cn_commit": replay.CN_COMMIT,
        "cerberus_commit": replay.CERB_COMMIT,
        "receipt_sha256": meta["receipt_sha256"],
        "runtime_sha256": meta["runtimes"]["cn"]["libcn_exec.a"],
        "instrumenter_sha256": meta["tools"]["cn"]["sha256"],
        "clang_sha256": meta["tools"]["clang"]["sha256"],
        "z3_sha256": meta["tools"]["z3"]["sha256"],
        "compat_support_sha256": meta["link_support"]["archive_sha256"],
    }


def classify(entry, log, stage, rc):
    report = {
        "instrumented": entry["instrumented"] == "True",
        "direct_call": entry["direct_call"] == "True",
        "stages": [{"stage": stage, "returncode": rc, "timed_out": False}],
    }
    return replay._classify(report, log)


def check_trial(entry, logs, used, subject):
    stage = entry["stage"]
    require(stage in STAGES, subject)
    for name in STAGES:
        key = entry[name + "_log_sha256"]
        if STAGES.index(name) <= STAGES.index(stage):
            require(key in logs, f"{subject}: missing {name} log")
            used.add(key)
        else:
            require(not key, f"{subject}: extra {name} log")
    log = logs[entry[stage + "_log_sha256"]]
    rc = int(entry["returncode"])
    require(stage == "execute" or rc != 0, f"{subject}: incomplete pipeline")
    require(
        classify(entry, log, stage, rc) == (entry["status"], entry["reason"]),
        f"{subject}: status mismatch",
    )
    require(
        " ".join(replay._diagnosis(log).split()) == entry["diagnostic"],
        f"{subject}: diagnostic mismatch",
    )
    site = (
        re.search(r"^function (\w+), file [^\n]+, line (\d+)", log, re.MULTILINE)
        if stage == "execute"
        else None
    )
    require(
        (site.groups() if site else ("", ""))
        == (entry["failed_function"], entry["failed_line"]),
        f"{subject}: wrong failure site",
    )
    for key, expected in (
        ("unit_sha256", stage != "instrument"),
        ("binary_sha256", stage == "execute"),
    ):
        require(
            bool(re.fullmatch("[0-9a-f]{64}", entry[key]))
            if expected
            else not entry[key],
            f"{subject}: inconsistent {key}",
        )
    modes = json.loads(entry["check_modes"])
    require(
        isinstance(modes, dict)
        and all(
            mode in {"PRE", "POST", "STATEMENT", "LOOP", "C_ACCESS"}
            and type(count) is int
            and count > 0
            for mode, count in modes.items()
        ),
        f"{subject}: unsupported mode",
    )
    # This archive has an instrumented target and a direct call in every generated unit.
    require(
        entry["instrumented"] == entry["direct_call"] == str(stage != "instrument")
        and (stage != "instrument" or not modes),
        f"{subject}: inconsistent target flags",
    )


def arm(row, profile):
    return {
        k.removeprefix(profile + "_"): v
        for k, v in row.items()
        if k.startswith(profile + "_")
    }


def selected(rows):
    """Explicit verdicts at odds with the plan, plus all changes from history."""
    for index, row in enumerate(rows):
        raw = row["original_status"]
        if raw in ("PASS", "FAIL") and raw != row["expected_fulminate"]:
            yield "original", index
        if row["compat_status"] != row["historical_fulminate"]:
            yield "compat", index


def check_repeats(rows, logs, used, checks):
    pending = set(selected(rows))
    for item in checks:
        profile, index = item["profile"], item["index"]
        require((profile, index) in pending, "Unexpected or duplicated control")
        pending.remove((profile, index))
        row = rows[index]
        entry = arm(row, profile)
        log = logs[item["log_sha256"]]
        used.add(item["log_sha256"])
        expected = {
            "group": row["group"],
            "pair_id": row["pair_id"],
            "case_id": row["case_id"],
            "target": row["cn_function"],
            "expected": row["expected_fulminate"],
            "history": row["historical_fulminate"],
            "new": entry["status"],
            "repeat": entry["status"],
            "reason": entry["reason"],
            "returncode": int(entry["returncode"]),
            "harness_sha256": entry["harness_sha256"],
            "unit_sha256": entry["unit_sha256"],
            "same_unit": True,
            "diagnostic": log[-200:],
        }
        require(
            all(item[k] == v for k, v in expected.items()),
            f"Control mismatch at {profile} {index}",
        )
        require(
            classify(entry, log, "execute", item["returncode"])
            == (item["repeat"], item["reason"]),
            f"Control status mismatch at {profile} {index}",
        )
    require(not pending, "Missing controls")


def audit(folder=ARCHIVE):
    """Check the archive against both indexes, source variants, plans and logs."""
    common = identities(folder)
    rows = table(folder / "comparison.csv")
    logs = json.loads((folder / "logs.json").read_bytes())
    require(all(k == digest(text) for k, text in logs.items()), "Changed stage log")
    cases = table(CATALOG / "cases.csv")
    pairs = {p["pair_id"]: p for p in table(CATALOG / "pairs.csv")}
    used = set()
    # inputs() also verifies the upstream source lock, reviews, fixtures, plan
    # body and input digest through the repository's checked catalog.
    for row, case, (meta, source) in zip(rows, cases, replay.inputs(), strict=True):
        identity = row["pair_id"], row["case_id"]
        pair = pairs[row["pair_id"]]
        require(
            identity == (case["pair_id"], case["case_id"]),
            f"Changed identity {identity}",
        )
        expected = {k: str(v) for k, v in meta.items() if k != "include_dirs"}
        expected.update(common, historical_fulminate=case["actual_fulminate"])
        adapted, edits = replay.compatibility(
            source, [ROOT / d for d in meta["include_dirs"]]
        )
        expected.update(
            original_harness_sha256=digest(source),
            compat_harness_sha256=digest(adapted),
            compat_annotations_changed=str(edits["annotations_changed"]),
            compat_expanded_harness_sha256=edits["expanded_harness_sha256"],
            compat_c_tokens_sha256=edits["c_tokens_sha256"],
        )
        for key, value in expected.items():
            require(row[key] == value, f"{identity}: changed {key}")
        for profile in PROFILES:
            check_trial(arm(row, profile), logs, used, f"{identity} {profile}")
        row.update(
            cn_origin_kind=pair["cn_origin_kind"], qcp_input_id=case["qcp_input_id"]
        )
    require(
        Counter(r["pair_id"] for r in rows)
        == {k: int(v["cases"]) for k, v in pairs.items()},
        "Pair counts differ",
    )
    checks = json.loads((folder / "verification.json").read_bytes())
    check_repeats(rows, logs, used, checks)
    require(used == set(logs), "Unreferenced logs")
    return rows


def summarize(rows):
    counts = {
        key: len({r[key] for r in rows})
        for key in ("group", "pair_id", "qcp_input_id", "original_harness_sha256")
    }
    counts["rows"] = len(rows)
    for profile in PROFILES:
        key = profile + "_status"
        outcomes = Counter(r[key] for r in rows)
        counts[profile] = {
            **{k: outcomes[k] for k in OUTCOMES},
            "match": sum(r[key] == r["expected_fulminate"] for r in rows),
            "missed_fail": sum(
                r[key] == "PASS" and r["expected_fulminate"] == "FAIL" for r in rows
            ),
            "unexpected_fail": sum(
                r[key] == "FAIL" and r["expected_fulminate"] == "PASS" for r in rows
            ),
        }
    return counts


def breakdown(rows):
    yield "all", summarize(rows)
    for scope in sorted({r["scope"] for r in rows}):
        yield scope, summarize([r for r in rows if r["scope"] == scope])
    for kind in sorted({r["cn_origin_kind"] for r in rows}):
        subset = [r for r in rows if r["cn_origin_kind"] == kind]
        yield kind, summarize(subset)
        yield (
            "source_reviewed/" + kind,
            summarize([r for r in subset if r["scope"] == "source_reviewed"]),
        )


def repeat(rows, destination, receipt):
    """Use the upstream single-command path for the archived discrepancy set."""
    tools = replay.toolchain(receipt)
    wanted = set(selected(rows))
    destination.mkdir(parents=True, exist_ok=False)
    replay._write_json(destination / "toolchain.json", tools)
    os.environ["CFLAGS"] = "-fno-builtin"
    os.environ.pop("CPPFLAGS", None)
    results = []
    for meta, raw in replay.inputs():
        i = meta["index"]
        for profile in PROFILES:
            if (profile, i) not in wanted:
                continue
            includes = [ROOT / p for p in meta["include_dirs"]]
            body = (
                raw if profile == "original" else replay.compatibility(raw, includes)[0]
            )
            expected = arm(rows[i], profile)
            require(digest(body) == expected["harness_sha256"], "Changed repeat input")
            work = destination / profile / f"{i:04d}"
            (work / "out").mkdir(parents=True)
            (work / "case.c").write_text(body, encoding="utf-8")
            command = replay.commands(tools, includes)[0][1]
            command.insert(2, "--run")
            stage = replay._stage(work, "execute", command, 30)
            log = (work / "execute.log").read_text(encoding="utf-8", errors="replace")
            unit = work / "out/case.exec.c"
            require(
                unit.is_file() and (work / "out/case.exec.out").is_file(),
                f"Build did not finish at {work}",
            )
            flags = replay.target_checks(unit.read_text(), meta["cn_function"])
            status, reason = replay._classify({**flags, "stages": [stage]}, log)
            results.append(
                {
                    "profile": profile,
                    "index": i,
                    "pair_id": meta["pair_id"],
                    "case_id": meta["case_id"],
                    "status": status,
                    "reason": reason,
                    "stage": stage,
                    "unit_sha256": replay._hash(unit),
                    "same_unit": replay._hash(unit) == expected["unit_sha256"],
                    "same_result": (status, reason, str(stage["returncode"]))
                    == (expected["status"], expected["reason"], expected["returncode"]),
                }
            )
    replay._write_json(destination / "repeat.json", results)
    print(
        f"Matching code and verdicts: {sum(r['same_unit'] and r['same_result'] for r in results)}/{len(wanted)}"
    )
    require(
        len(results) == len(wanted) and all(r["same_result"] for r in results),
        "Some verdicts changed",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--json", action="store_true", help="Print per-scope and per-origin counts"
    )
    parser.add_argument(
        "--repeat",
        type=Path,
        help="Run the independent controls in a fresh external directory",
    )
    parser.add_argument(
        "--receipt", type=Path, help="Installed build receipt for --repeat"
    )
    args = parser.parse_args()
    if bool(args.receipt) != bool(args.repeat):
        parser.error("Use --repeat and --receipt together")
    rows = audit()
    if args.repeat:
        repeat(rows, args.repeat, args.receipt)
        return
    stats = dict(breakdown(rows))
    if args.json:
        print(json.dumps(stats, indent=2))
    else:
        print(
            "profile/group  rows  PASS  FAIL  UNKNOWN  RUNTIME_FAILURE  match  missed_fail  unexpected_fail"
        )
        for key, values in stats.items():
            for profile in PROFILES:
                print(profile + "/" + key, values["rows"], *values[profile].values())
        print("Independent checks", dict(Counter(p for p, _ in selected(rows))))


if __name__ == "__main__":
    main()
