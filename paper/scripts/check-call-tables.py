"""Recompute both main tables from the driver study and matched CN evidence."""

import argparse
import csv
import json
import math
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

PAPER = Path(__file__).resolve().parents[1]
ROOT = PAPER.parent
CONFIGS = {
    "Base": "effects",
    "Replay": "footprints",
    "Adaptive": "observers",
    "Full": "trails",
}
DECISIONS = {"PASS", "FAIL"}
BUILD = {"instrument_failed", "compile_failed", "link_failed"}
STOP = {"signal", "abnormal_exit"}


def results(root, series):
    file = "effect-study" if series == "effects" else series
    evidence = json.loads((root / f"paper/evidence/{file}.json").read_bytes())
    side = "before" if series == "effects" else "after"
    if series == CONFIGS["Full"]:
        with (root / f"paper/evidence/{series}-c-main.csv").open() as stream:
            drivers = list(csv.DictReader(stream))
    for section in ("qcp", "fe", "external_cohort"):
        counts = evidence[section][side]
        panel = series == CONFIGS["Full"] and section != "external_cohort"
        if panel:
            group = [row for row in drivers if row["suite"] == section]
            counts = {mode: Counter(row[mode] for row in group)
                      for mode in ("inline", "modular", "paired")}
            counts["complete"] = sum(int(row["complete"]) for row in group)
            for row in group:
                statuses = {row[k] for k in ("inline", "modular", "paired")}
                if "INVALID" in statuses and statuses != {"INVALID"}:
                    raise ValueError(("one-sided rejection", row["task"], row["input"]))
        invalid = counts["paired"].get("INVALID", 0)
        line = [counts["complete"], invalid]
        for mode in ("inline", "modular", "paired"):
            bucket = Counter(counts[mode])
            values = [bucket[key] for key in ("PASS", "FAIL", "UNKNOWN")]
            absent = int(not panel and mode == "modular" and section == "qcp")
            if (sum(values) + absent + invalid != evidence[section]["inputs"]
                    or bucket["NOT_RUN"] != absent or bucket["INVALID"] != invalid):
                raise ValueError((series, section, mode, bucket))
            line.extend(values)
        yield line


def cohorts(root, series):
    with (root / "benchmark/comparison" / series / "formaleval.csv").open() as f:
        data = list(csv.DictReader(f))
    yield [r for r in data if r["cn"] != "no_cn"]
    yield [r for r in data if r["same_code"] == "True"]


def native(root, column):
    for cohort in cohorts(root, CONFIGS["Full"]):
        counts = Counter(r[column] for r in cohort)
        if counts.keys() - DECISIONS - BUILD - STOP:
            raise ValueError((column, counts))
        yield [sum(counts[k] for k in group) for group in (DECISIONS, BUILD, STOP)] + [
            "---", "---", len(cohort)
        ]


def compare(root, series):
    column = "control_paired" if series == "effects" else "latest_paired"
    for cohort in cohorts(root, series):
        counts = Counter(r[column] for r in cohort)
        if counts.keys() - DECISIONS - {"UNKNOWN", "INVALID"}:
            raise ValueError((series, counts))
        yield [counts["PASS"] + counts["FAIL"], "---", "---", counts["INVALID"], counts["UNKNOWN"], len(cohort)]


def scoped(output, series, stage="first"):
    """Count one entire pair at the requested stage, preserving both C-driver hashes."""
    with (PAPER / f"evidence/{series}-resumed-c-main.csv").open(newline="") as f:
        drivers = list(csv.DictReader(f))
    if len(drivers) != 765 or len({(d["suite"], d["task"], d["input"]) for d in drivers}) != 765:
        raise ValueError("missing or duplicate driver")
    if output is results:
        groups = [[r for r in drivers if r["suite"] == s] for s in ("qcp", "fe")]
        groups.append([r for r in drivers if r["external"] == "True"])
        for inputs, size in zip(groups, (398, 367, 169), strict=True):
            if len(inputs) != size:
                raise ValueError("driver cohort")
            invalid = sum(r[stage + "_paired"] == "INVALID" for r in inputs)
            line = [sum(int(r[stage + "_complete"]) for r in inputs), invalid]
            for mode in ("inline", "modular", "paired"):
                counts = Counter(r[stage + "_" + mode] for r in inputs)
                line.extend(counts[k] for k in ("PASS", "FAIL", "UNKNOWN"))
                if sum(line[-3:]) + invalid != size:
                    raise ValueError(mode)
            yield line
    else:
        fe = {(r["task"], r["input"]): r for r in drivers if r["suite"] == "fe"}
        for cohort in cohorts(ROOT, "trails"):
            rows = []
            for r in cohort:
                d = fe[r["task"], r["id"]]
                if any(d[k] != r[k] for k in ("main_sha256", "entry_sha256")):
                    raise ValueError("different C captures")
                rows.append(d[stage + "_paired"])
            counts = Counter(rows)
            yield [counts["PASS"] + counts["FAIL"], "---", "---", counts["INVALID"],
                   counts["UNKNOWN"], len(cohort)]


def arm_profile(parent, folder):
    """Disjoint phases within each arm. Times across arms can overlap."""
    arms = {}
    for name in ("inline", "modular"):
        path = Path(parent["branches"][name]["report"])
        if not path.resolve().is_relative_to(folder.resolve()) or path.parent.name != name:
            raise ValueError("misplaced arm report")
        raw = path.read_bytes()
        branch = json.loads(raw)
        if (branch["provenance"]["binary_sha256"] != parent["provenance"]["binary_sha256"]
                or sorted((r["id"], r["status"]) for r in branch["results"])
                != sorted((r["id"], r[name]["status"]) for r in parent["results"])):
            raise ValueError("unmatched arm")
        summary = branch["summary"]
        entry = summary["entry_match_seconds"]
        arms[name] = dict(sha256=sha256(raw).hexdigest(), total=summary["duration_seconds"],
                          native=summary["native_seconds"], entry=entry,
                          after_entry=round(summary["auto_seconds"] - entry, 6))
    return arms


def check_profile(jobs):
    for job in jobs.values():
        arms = job.get("arms", {})
        if set(arms) != {"inline", "modular"}:
            raise ValueError("incomplete arm profile")
        for row in arms.values():
            if (not re.fullmatch("[0-9a-f]{64}", row["sha256"])
                    or not 0 < row["total"] < math.inf
                    or any(not 0 <= row[k] <= row["total"] for k in ("native", "entry", "after_entry"))
                    or row["native"] + row["entry"] + row["after_entry"] > row["total"] + 0.00001):
                raise ValueError("invalid phase times")


def phase_totals(series, archive):
    """Sum each measured phase over arms of direct C jobs. Numeric fallbacks can omit an arm."""
    run = json.loads((PAPER / f"evidence/{series}.json").read_bytes())
    raw = (archive / "manifest.json").read_bytes()
    if sha256(raw).hexdigest() != run["run"]["manifest_sha256"]:
        raise ValueError("wrong timing archive")
    expected = {}
    with (PAPER / f"evidence/{series}-c-main.csv").open(newline="") as stream:
        for r in csv.DictReader(stream):
            expected.setdefault(r["suite"] + "/" + r["task"], set()).add(r["input"])
    jobs, totals, fallbacks = {}, {}, []
    for rec in json.loads(raw):
        task = rec["task"]
        folder = (archive if "paired" in rec else archive / "fallback") / task
        data = json.loads((folder / "report.json").read_bytes())
        if (data["provenance"]["binary_sha256"] != run["versions"][1]["binary_sha256"]
                or data["provenance"]["job_sha256"] != (rec.get("paired") or rec["fallback"])["job_sha256"]
                or {r["id"] for r in data["results"]} != expected.pop(task)
                or len(data["results"]) != len(rec["inputs"])):
            raise ValueError("changed timed job")
        if "fallback" in rec:
            fallbacks.append(task)
            continue
        arms = arm_profile(data, folder)
        jobs[task] = dict(arms=arms)
        for name, row in arms.items():
            count = totals.setdefault(task.split("/")[0] + "/" + name, Counter())
            count.update(jobs=1, **{k: round(1e6 * row[k])
                                    for k in ("native", "entry", "after_entry", "total")})
    if expected:
        raise ValueError("missing timed job")
    check_profile(jobs)
    return dict(manifest_sha256=run["run"]["manifest_sha256"],
                excluded_fallbacks=sorted(fallbacks), arm_microseconds=totals)


def launched_seconds(series, archive=None, *, write=False):
    """Sum paired runner times only for whole jobs covered by native CN launches."""
    panel = ROOT / "benchmark/comparison/trails/formaleval.json"
    launches = json.loads(panel.read_bytes())["costs"]["matching_c_launches"]
    keys = {(r["task"], r["id"]) for r in launches}
    with (PAPER / f"evidence/{series}-resumed-c-main.csv").open(newline="") as stream:
        points = {(r["task"], r["input"]): r for r in csv.DictReader(stream) if r["suite"] == "fe"}
    tasks = sorted({task for task, _ in keys})
    if len(keys) != len(launches) or keys != {k for k in points if k[0] in tasks}:
        raise ValueError("partial job in launch comparison")
    evidence = PAPER / f"evidence/{series}-launches.json"
    run = json.loads((PAPER / f"evidence/{series}.json").read_bytes())
    manifest = run["run"]["manifest_sha256"]
    # Earlier receipts carry only the paired wall time.
    profile = (write and archive is not None) or any(
        "arms" in j for j in json.loads(evidence.read_bytes())["jobs"].values()
    )
    if archive is not None:
        raw = (archive / "manifest.json").read_bytes()
        if sha256(raw).hexdigest() != manifest:
            raise ValueError("wrong launch archive")
        records = {r["task"]: r for r in json.loads(raw)}
        jobs = {}
        for t in tasks:
            rec = records["fe/" + t]
            report = (archive / "fe" / t / "report.json").read_bytes()
            data = json.loads(report)
            if "versions" in run and (
                data["provenance"]["binary_sha256"] != run["versions"][1]["binary_sha256"]
                or data["provenance"]["job_sha256"] != rec["paired"]["job_sha256"]
            ):
                raise ValueError("wrong launch executable or job")
            expected = {i for task, i in keys if t == task}
            for rows in (rec["inputs"], data["results"]):
                if len(rows) != len(expected) or {r["id"] for r in rows} != expected:
                    raise ValueError("changed launch cohort")
            for r in rec["inputs"]:
                if any(r[f] != points[t, r["id"]][f] for f in ("main_sha256", "entry_sha256")):
                    raise ValueError("changed driver or capture")
            if any(r["status"] != points[t, r["id"]]["first_paired"] for r in data["results"]):
                raise ValueError("changed job outcomes")
            jobs[t] = dict(report_sha256=sha256(report).hexdigest(),
                           seconds=data["summary"]["duration_seconds"])
            if profile:
                jobs[t]["arms"] = arm_profile(data, archive / "fe" / t)
        result = dict(manifest_sha256=manifest, jobs=jobs)
        if write:
            evidence.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        elif result != json.loads(evidence.read_bytes()):
            raise ValueError("changed job timings")
    saved = json.loads(evidence.read_bytes())
    if profile:
        check_profile(saved["jobs"])
    if (saved["manifest_sha256"] != manifest or sorted(saved["jobs"]) != tasks or
            any(not (0 < job["seconds"] < math.inf and re.fullmatch("[0-9a-f]{64}", job["report_sha256"]))
                for job in saved["jobs"].values())):
        raise ValueError("incomplete matched timing ledger")
    continuation = json.loads((PAPER / f"evidence/{series}-resumed.json").read_bytes())
    if continuation["first_sha256"] != sha256((PAPER / f"evidence/{series}.json").read_bytes()).hexdigest():
        raise ValueError("retry ledger belongs to another first run")
    retries = [(t, job) for t in tasks
               for job in continuation["batches"].get("fe/" + t, {}).get("jobs", ())]
    if (Counter((t, i) for t, job in retries for i in job["inputs"])
            != Counter(k for k in keys if points[k]["retry_factor"])
            or any(not 0 < job["timer"]["wall_s"] < math.inf for _, job in retries)):
        raise ValueError("changed retry population or cost")
    return (sum(job["seconds"] for job in saved["jobs"].values()),
            sum(job["timer"]["wall_s"] for _, job in retries))


def render(table, rows, current, scoped_series, seconds_scoped):
    values = {
        k: iter(rows(current if k == "Full" else ROOT, series)) for k, series in CONFIGS.items()
    }
    if rows is compare:
        values["Fulminate"] = native(current, "cn")
        values["Fulminate, supplementary"] = native(current, "diagnostic")
    text = table.read_text()
    values["Scoped"] = scoped(rows, scoped_series)
    values["Deeper"] = scoped(rows, scoped_series, "joint")
    if rows is compare:
        fixed, retry = seconds_scoped
        panel = current / "benchmark/comparison" / CONFIGS["Full"] / "formaleval.json"
        seconds = json.loads(panel.read_bytes())["costs"]["latest"]["launched_job_seconds"]
        text, replacements = re.subn(
            r"corresponding 20 jobs take [0-9]+ seconds in Full and [0-9]+ in Scoped",
            f"corresponding 20 jobs take {seconds:.0f} seconds in Full and {fixed:.0f} in Scoped",
            text,
        )
        if replacements != 1:
            raise ValueError("missing matched launch time")
        text, replacements = re.subn(r"The retry adds [0-9]+\.[0-9]+ seconds\.",
                                     f"The retry adds {retry:.2f} seconds.", text)
        if replacements != 1:
            raise ValueError("missing matched retry time")
    lines = []
    for line in text.splitlines():
        fields = [s.strip() for s in line.split("&")]
        if len(fields) > 1:
            label = fields[1].removeprefix(r"\sys{}, ")
            if label in values:
                row = next(values[label])
                line = " & ".join(fields[:2] + list(map(str, row))) + r" \\"
        lines.append(line)
    if any(next(it, None) is not None for it in values.values()):
        raise ValueError(f"{table.name}: missing configuration")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default=ROOT, type=Path, help="directory for the Full run")
    parser.add_argument("--write", action="store_true", help="refresh the numerical rows")
    parser.add_argument("--drivers", type=Path, help="verify the final study's matched job timings")
    parser.add_argument("--phases", choices=("uninterrupted", "guarded", "boundaries", "premises", "realizations", "scopes", "links", "scheduling", "events", "signatures", "resumption"),
                        help="recompute direct C first-pass arm timings from --drivers and exit")
    parser.add_argument("--series", choices=("views", "bridges", "discharge", "contexts", "conditions", "trails"), default=CONFIGS["Full"])
    parser.add_argument("--scoped-series", choices=("resources", "folds", "indices", "fibers", "recovery", "refold", "interfaces", "guarded", "boundaries", "premises", "realizations", "scopes", "links", "scheduling", "events", "signatures", "resumption"), default="resumption",
                        help="fixed-budget study supplying the Scoped rows and timings")
    args = parser.parse_args()
    if args.phases:
        if not args.drivers or args.write:
            parser.error("--phases needs --drivers and cannot update tables")
        print(json.dumps(phase_totals(args.phases, args.drivers), sort_keys=True, indent=2))
        raise SystemExit
    CONFIGS["Full"] = args.series
    seconds_scoped = launched_seconds(args.scoped_series, args.drivers, write=args.write)
    updates = {
        path: render(path, fn, args.data, args.scoped_series, seconds_scoped)
        for path, fn in ((PAPER / "effect-counts.tex", results),
                         (PAPER / "effect-cross-table.tex", compare))
    }
    for table, text in updates.items():
        if args.write:
            table.write_text(text)
        elif table.read_text() != text:
            raise ValueError(f"{table.name}: table does not match released evidence")
        print(f"Checked {table.name}")
