"""Capture C mains from qcp_main and formaleval_main and check both QCP modes.

Use a fresh output directory for each run. --without-hints removes With values
and type assignments. --callback-fallback runs missing callback inputs separately
under fallback/qcp, while retaining the corresponding capture refusals.
--callback-mains instead captures archived C drivers in the same worker pool.
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from spectest import run_job
from spectest.c_driver import capture
from tools.qcp_regression import sha


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def component(name):
    if not re.fullmatch(r"[\w-][\w.-]*", str(name)):
        raise ValueError(f"invalid task or input ID {name!r}")
    return str(name)


def tasks(qcp, fe, binary, runtime, *, without_hints=False, callback_fallback=False,
          callback_mains=False):
    """Validate the sidecars before starting workers. Never load historical reports."""
    if callback_mains and (qcp is None or callback_fallback):
        raise ValueError("callback mains require QCP inputs without numeric fallback")
    groups = {}
    for suite, manifest in (("qcp", qcp), ("fe", fe)):
        if manifest is None:
            continue
        rows = json.loads(manifest.read_bytes())
        callbacks = {}
        if suite == "qcp" and callback_mains:
            from tools.benchmark import callback_study as cb

            for old, archived in cb.match(rows, cb.ARCHIVE, selected_only=True):
                callbacks[old["id"]] = cb.adapt(cb.ARCHIVE.parent, archived).encode()
        for row in rows:
            is_qcp = suite == "qcp"
            callback = callbacks.get(row["id"])
            key = suite + "/" + component(row["id"] if is_qcp else row["task"])
            sidecar = Path(row["job"])
            original = json.loads(sidecar.read_bytes())
            source = Path(original["source"])
            if sha(source) != row["source_sha256"]:
                raise ValueError(f"stale source for {key}")
            if is_qcp:
                if (
                    sha(sidecar) != row["job_sha256"]
                    or str(source) != row["source"]
                    or original["function"] != row["function"]
                ):
                    raise ValueError(f"stale QCP job for {key}")
                (binding,) = original["binds"]
            else:
                if original["id"] != row["id"] or original["main"] != row["main"]:
                    raise ValueError(f"wrong FormalEval sidecar for {key}")
                binding = original
            name = component(binding["id"])
            settings = {
                k: original["qcp"][k]
                for k in (
                    "include_dirs",
                    "loop_unroll_limit",
                    "call_depth_limit",
                    "timeout_seconds",
                )
            }
            settings.update(
                execution="both", binary=str(binary), qcip_root=str(runtime),
                memory_scope="caller" if "main" in row or callback is not None else "owned",
            )
            job = {
                k: original[k] for k in ("source", "function", "spec") if k in original
            }
            job["qcp"] = settings
            base, points = groups.setdefault(key, (job, {}))
            if base != job or name in points:
                raise ValueError(f"conflicting job or duplicate input {key}/{name}")
            allowed = ("id", "externals", "spec") + (
                () if without_hints or callback is not None else ("values", "types")
            )
            hints = {k: binding[k] for k in allowed if k in binding}
            point = {
                "id": name,
                "sidecar": str(sidecar),
                "sidecar_sha256": sha(sidecar),
                "source_sha256": row["source_sha256"],
            }
            if callback is not None:
                if set(hints) != {"id"}:
                    raise ValueError(f"unexpected sidecar hints for {key}")
                point.update(callback_main=True, _source=callback,
                             main_sha256=sha256(callback).hexdigest(), assumptions=[])
            elif "main" in row:
                if sha(Path(row["main"])) != row["main_sha256"]:
                    raise ValueError(f"stale C driver for {key}/{name}")
                point.update(
                    main=row["main"],
                    main_sha256=row["main_sha256"],
                    assumptions=row.get("assumptions", []),
                )
            else:
                point.update(capture="refused", reason=row["refused"])
                if (
                    is_qcp
                    and callback_fallback
                    and row["refused"] == "callback symbol absent"
                ):
                    hints.update(
                        {k: binding[k] for k in ("args", "memory") if k in binding}
                    )
                    point["fallback"] = True
            points[name] = point, hints
    return sorted(groups.items(), key=lambda group: -len(group[1][1]))


def execute(folder, job, binds):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "job.json"
    save(path, dict(job, binds=binds))
    try:
        report = run_job(path, folder)
        if [r["id"] for r in report["results"]] != [b["id"] for b in binds]:
            raise ValueError("executor changed input order or IDs")
    except (OSError, ValueError, RuntimeError) as exc:
        return {"job": str(path), "error": str(exc)}
    return {
        "job": str(path),
        "job_sha256": sha(path),
        "report": str(folder / "report.json"),
    }


def trial(group, *, out):
    key, (job, points) = group
    dest = out / key
    dest.mkdir(parents=True)
    binds, fallback, records = [], [], []
    for name, (point, hints) in points.items():
        record = dict(point)
        records.append(record)
        callback = record.pop("_source", None)
        if "main" not in record and callback is None:
            if record.get("fallback"):
                fallback.append(hints)
            continue
        folder = dest / "inputs" / name
        folder.mkdir(parents=True)
        main = folder / "main.c"
        if callback is not None:
            main.write_bytes(callback)
            record["main"] = str(main)
        else:
            main.write_bytes(Path(record["main"]).read_bytes())
        if sha(main) != record["main_sha256"]:
            raise ValueError(f"changed driver for {key}/{name}")
        record["driver"] = str(main)
        try:
            entry = capture(
                job["source"],
                job["function"],
                main,
                include_dirs=job["qcp"]["include_dirs"],
                spec=job.get("spec"),
            )
        except (OSError, ValueError, RuntimeError) as exc:
            record.update(capture="error", reason=str(exc))
            continue
        # Whitelist only call-entry observations even if capture gains other outputs.
        initial = {"args": entry["args"], "memory": entry["memory"]}
        save(folder / "entry.json", initial)
        record.update(capture="ok", entry_sha256=sha(folder / "entry.json"))
        binds.append(dict(hints, **initial))
    result = {"task": key, "inputs": records}
    if binds:
        result["paired"] = execute(dest, job, binds)
    if fallback:
        result["fallback"] = execute(out / "fallback" / key, job, fallback)
    save(dest / "drivers.json", result)
    return result


def summarize(out, results):
    """Keep capture failures and non-C replays visible in the denominator."""
    counts = defaultdict(Counter)
    with (out / "results.csv").open("w", newline="", encoding="utf-8") as fp:
        table = csv.writer(fp)
        table.writerow(
            [
                "task",
                "input",
                "capture",
                "fallback",
                "inline",
                "modular",
                "paired",
                "complete",
                "same_entry",
                "reason",
                "main_sha256",
            ]
        )
        for group in results:
            cases = {}
            for arm in ("paired", "fallback"):
                path = group.get(arm, {}).get("report")
                if path:
                    report = json.loads(Path(path).read_bytes())
                    cases.update((c["id"], c) for c in report["results"])
            for point in group["inputs"]:
                case = cases.get(point["id"], {})
                fallback = point.get("fallback", False)
                result = group.get("fallback" if fallback else "paired", {})
                status = case.get("status", "NOT_RUN")
                name = group["task"].split("/")[0]
                counts[name][status] += 1
                table.writerow(
                    [
                        group["task"],
                        point["id"],
                        point["capture"],
                        fallback,
                        case.get("inline", {}).get("status"),
                        case.get("modular", {}).get("status"),
                        status,
                        case.get("instance", {}).get("complete"),
                        case.get("same_entry"),
                        case.get("reason")
                        or point.get("reason")
                        or result.get("error"),
                        point.get("main_sha256"),
                    ]
                )
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--qcp", type=Path, help="qcp_main manifest.json")
    parser.add_argument("--fe", type=Path, help="formaleval_main index.json")
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--first-suite", choices=("fe", "qcp"),
        help="submit one suite first and announce its completion without changing the manifest order",
    )
    parser.add_argument("--without-hints", action="store_true")
    policy = parser.add_mutually_exclusive_group()
    policy.add_argument("--callback-fallback", action="store_true")
    policy.add_argument("--callback-mains", action="store_true")
    args = parser.parse_args()
    if not (args.qcp or args.fe) or args.workers < 1:
        parser.error("supply at least one manifest and a positive worker count")
    extra = {}
    if args.callback_mains:
        from tools.benchmark import callback_study as cb

        if not args.qcp:
            parser.error("--callback-mains requires --qcp")
        extra.update(callback_mains=True, callback_archive_sha256=sha(cb.ARCHIVE))
    groups = tasks(
        args.qcp,
        args.fe,
        args.binary.resolve(strict=True),
        args.runtime.resolve(strict=True),
        without_hints=args.without_hints,
        callback_fallback=args.callback_fallback,
        callback_mains=args.callback_mains,
    )
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        parser.error("use an empty output directory")
    save(
        out / "run.json",
        {
            "binary_sha256": sha(args.binary),
            "manifests": {str(path): sha(path) for path in (args.qcp, args.fe) if path},
            "without_hints": args.without_hints,
            "callback_fallback": args.callback_fallback,
            **extra,
        },
    )
    # Use a single worker pool. Only dispatch order changes. The announcement
    # follows the last committed drivers.json in the requested suite.
    queue = list(enumerate(groups))
    if args.first_suite:
        prefix = args.first_suite + "/"
        queue.sort(key=lambda pair: not pair[1][0].startswith(prefix))
        count = sum(group[0].startswith(prefix) for group in groups)
    results = [None] * len(groups)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        jobs = pool.map(partial(trial, out=out), (group for _, group in queue))
        for n, ((index, _), result) in enumerate(zip(queue, jobs, strict=True), 1):
            results[index] = result
            if args.first_suite and n == count:
                print("suite-complete", args.first_suite, flush=True)
    save(out / "manifest.json", results)
    save(out / "summary.json", summarize(out, results))
    records = [p for result in results for p in result["inputs"]]
    bad = sum("error" in r.get(k, {}) for r in results for k in ("paired", "fallback"))
    for row in results:
        for point in row["inputs"]:
            if point["capture"] != "ok":
                print(row["task"], point["id"], point["capture"], point["reason"])
    print(
        f"{sum(p['capture'] == 'ok' for p in records)}/{len(records)} captured, {bad} job errors"
    )
    if bad or any(p["capture"] == "error" for p in records):
        raise SystemExit(1)
    if args.callback_mains:
        if any(p["capture"] != "ok" for p in records):
            raise SystemExit("not every input has a C capture")
        selected = {f"qcp/{old['id']}": row for old, row in
                    cb.match(cb.read(args.qcp), cb.ARCHIVE, selected_only=True)}
        cb.check(sha(cb.ARCHIVE) == extra["callback_archive_sha256"], "changed callback archive")
        cb.record(out, cb.ARCHIVE, sha(args.binary), selected, results)


if __name__ == "__main__":
    main()
