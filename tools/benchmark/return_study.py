"""Audit anchored return observations on the fixed FormalEval answer cohort."""

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.benchmark.comparison import FE, check, digest, read, unique
from tools.benchmark.structured_study import (
    KEY,
    LIBRARIES,
    OUTPUTS,
    SUPPORT,
    check_witness,
    compile_proofs,
    final,
    jsonl,
    load,
    observations,
    prepare,
    sha,
)

DEST = FE / "uniqueness"
SUPPORT_FILES = (*LIBRARIES, "OutputWitnesses.v", "ReturnImage.v")


def tasks(batch):
    for path in sorted((batch / "public").glob("*/job.json")):
        task = path.parent.name
        points = load(batch / "qcp" / task / "plan.json")["points"]
        by_id = {pt["id"] + "_answer": pt for pt in points}
        job = load(path)
        binds = []
        for b in job["binds"]:
            if "outcome" not in b:
                continue
            v = by_id[b["id"]]["expected"]
            check(type(v) in (int, bool) and b["outcome"] == {"return": int(v)}, task)
            binds.append(
                b
                | dict(
                    check="unique_return",
                    observe="truth" if type(v) is bool else "integer",
                )
            )
        if binds:
            yield job | {"binds": binds}, batch / "image" / task


def features(root, row, claims):
    """Syntactic indicators in local Rocq declarations reachable from the projections."""
    from spectest.predicate_imports import _commands

    source = root / "input/humaneval" / (row["task"] + ".v")
    bodies = {}
    for cmd in _commands(source.read_bytes()):
        if m := re.match(r"(?:Definition|Fixpoint|Inductive)\s+(\w+)\b", cmd):
            bodies[m[1]] = cmd
    reached = []
    todo = [c["claim"] for c in claims]
    while todo:
        for name in re.findall(r"\b\w+\b", todo.pop()):
            if name in bodies:
                cmd = bodies.pop(name)
                reached.append(cmd)
                todo.append(cmd)
    text = "\n".join(reached)
    cn = row["cn"]
    count = None
    if cn:
        path = root / cn["path"]
        check(sha(path) == cn["sha256"], row["task"])
        count = len(
            re.findall(r"\bfunction\s*\[rec\]", path.read_text()[: cn["start"]])
        )
    return dict(
        task=row["task"],
        source=sha(source),
        cn_rec=count,
        **{
            pat: bool(re.search(r"\b" + pat + r"\b", text))
            for pat in ("forall", "exists", "Fixpoint", "Inductive")
        },
    )


def script_id(item):
    return hashlib.sha256(item["script"].encode()).hexdigest()


def additional(proofs):
    """The common membership files remain in the preceding study."""
    previous = {script_id(item): item for item in read(OUTPUTS / "proofs.jsonl")}
    return [item for item in proofs if previous.get(script_id(item)) != item]


def collect(a):
    rows, proofs = observations(a)
    sources = {r["task"]: r for r in read(FE / "sources.jsonl")}
    results = []
    pairs = []
    syntax = []
    for job, folder in tasks(a.batch):
        task = folder.name
        source = sources[task]
        report = load(folder / "report.json")
        check(
            load(folder / "job.json") == job
            and report["source_sha256"] == source["qcp"]["sha256"]
            and report["executor_sha256"] == sha(a.binary),
            task,
        )
        files = {}
        claims = []
        for b, r in zip(job["binds"], report["results"], strict=True):
            key = b["id"].removesuffix("_answer")
            check(
                b == r["bind"]
                and r["execution"] == "NOT_RUN"
                and r["anchor_status"] == "PASS",
                (task, key),
            )
            export = load(folder / "contracts" / r["id"] / "frontend.json")
            check(
                export
                == load(
                    a.batch / "qcp" / task / "source/contracts/unbound/frontend.json"
                ),
                task,
            )
            check_witness(r, export["target_layout"])
            record = dict(
                task=task,
                id=key,
                binding=digest(
                    {k: v for k, v in b.items() if k not in ("check", "observe")}
                ),
                observe=r["observe"],
                status=r["status"],
                **r["image"],
            )
            for name, field in (
                ("anchor", "ground_evidence"),
                ("image", "image_evidence"),
                ("second", "alternative_evidence"),
            ):
                if field not in r:
                    continue
                e = r[field]
                script = folder / e["proof"]
                check(sha(script) == e["proof_sha256"], key)
                for lib, tag in zip(
                    SUPPORT_FILES, ("support", "relations", "witnesses", "image")
                ):
                    if tag != "image" or name == "image":
                        check(sha(SUPPORT / lib) == e[tag + "_sha256"], lib)
                item = dict(
                    task=task,
                    kind=name + "_",
                    modules=e["modules"],
                    script=script.read_text(),
                )
                check(files.setdefault(name, item) == item, task)
                record[name] = e["proof_sha256"]
                for c in e["claims"]:
                    sign = "~ " if c.get("status") == "NO" else ""
                    check(
                        f"Example {c['theorem']} : {sign}({c['claim']})."
                        in item["script"].splitlines(),
                        key,
                    )
                if name == "image":
                    claims.extend(e["claims"])
                    record["theorems"] = {
                        c["observe"]: c["theorem"] for c in e["claims"]
                    }
            if "alternative" in r:
                alt = next(
                    v
                    for v in load(folder / "alternatives/report.json")["results"]
                    if v["id"] == r["alternative_id"]
                )
                check(
                    alt["status"] == "PASS"
                    and alt["execution"] == "NOT_RUN"
                    and alt["witness"] == r["alternative"],
                    key,
                )
                check_witness(alt, export["target_layout"])
                pairs.append(
                    dict(
                        task=task,
                        id=key,
                        anchor=r["witness"],
                        alternative=r["alternative"],
                    )
                )
            results.append(record)
        feature = features(a.root, source, claims)
        check(files["image"]["modules"][task] == feature["source"], task)
        syntax.append(feature)
        proofs.extend(files.values())
    print("Rechecking", len(proofs), "scripts", flush=True)
    compile_proofs(a, proofs, extra=("ReturnImage.v",))
    for lib in SUPPORT_FILES:
        check(sha(SUPPORT / lib) == sha(a.batch / "checked" / lib), lib)
    for name, items in (
        ("queries", rows),
        ("proofs", additional(proofs)),
        ("observations", results),
        ("counterexamples", pairs),
        ("features", syntax),
    ):
        (DEST / (name + ".jsonl")).write_text(jsonl(items))


def tables():
    old = unique(read(OUTPUTS / "queries.jsonl"), *KEY)
    new = unique(read(DEST / "queries.jsonl"), *KEY)
    index = unique(read(DEST / "observations.jsonl"), "task", "id")
    examples = unique(read(DEST / "counterexamples.jsonl"), "task", "id")
    features = unique(read(DEST / "features.jsonl"), "task")
    sources = unique(read(FE / "sources.jsonl"), "task")
    check(old.keys() == new.keys() and len(sources) == 147, "cohort")
    check(index.keys() == {k[:2] for k in old if k[-1] == "ensure"}, "answers")
    check(features.keys() == {(t,) for t, _ in index}, "features")
    scripts = {}
    totals = Counter()
    shared = {r["proof"] for r in new.values() if "proof" in r}
    prior = [
        item for item in read(OUTPUTS / "proofs.jsonl") if script_id(item) in shared
    ]
    for item in prior + read(DEST / "proofs.jsonl"):
        ref = (item["task"], item.get("kind", ""))
        text = item["script"]
        h = script_id(item)
        check(
            ref not in scripts and not re.search(r"\b(?:Admitted|Abort|Axiom)\b", text),
            ref,
        )
        scripts[ref] = (h, text)
        pure = text.count("Print Assumptions ")
        conversion = text.count("exact Coq.Init.Logic.eq_refl.")
        check(pure + conversion == text.count("Example observed_"), ref)
        totals.update(dict(pure=pure, conversion=conversion))
        check("ReturnImage." not in text or ref[1] == "image_", ref)
        if ref[1] == "image_":
            check(item["modules"][ref[0]] == features[ref[:1]]["source"], ref)
    used = set()

    def use(task, kind, h):
        ref = task, kind
        check(scripts[ref][0] == h, ref)
        used.add(ref)
        return scripts[ref][1]

    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "task",
            "id",
            "side",
            "previous",
            "first",
            "replay",
            "answer",
            "observe",
            "integer",
            "observed",
            "alternative",
        ]
    )
    for key, r in new.items():
        t, i, side = key
        prev = old[key]
        check(prev["binding"] == r["binding"], key)
        if "proof" in r:
            use(t, "", r["proof"])
        line = [*key, final(prev), r["first"], final(r)]
        if side == "require":
            writer.writerow(line + [""] * 5)
            continue
        x = index[t, i]
        mode = "truth" if prev["boolean"] else "integer"
        check(
            x["binding"] == r["binding"]
            and x["observe"] == mode
            and r["value"] == prev["value"]
            and final(r) == "PASS",
            key,
        )
        use(t, "anchor_", x["anchor"])
        text = use(t, "image_", x["image"])
        for k, thm in x["theorems"].items():
            label = {"integer": "identity_at", "truth": "truth_at"}[k]
            val = str(r["value"]) if r["value"] >= 0 else f"({r['value']})"
            check(
                any(
                    s.startswith(f"Example {thm} : (ReturnImage.{label} ")
                    and s.endswith(f" {val}).")
                    for s in text.splitlines()
                ),
                key,
            )
        check(
            mode in x["theorems"] and x[mode] == "UNIQUE" and x["status"] == "PASS", key
        )
        alt = ""
        if x["integer"] == "MULTIPLE":
            use(t, "second_", x["second"])
            w = examples[t, i]
            a, b = w["anchor"], w["alternative"]
            alt = b["return_value"]
            if a["initial_bytes"] == []:
                original = dict(
                    id=i + "_answer",
                    args=a["args"],
                    values=a["values"],
                    memory=[],
                    outcome={"return": a["return_value"]},
                )
                check(digest(original) == r["binding"], key)
            check(
                all(a[k] == b[k] for k in ("args", "values", "initial_bytes"))
                and a["return_value"] == r["value"] != alt
                and mode == "truth"
                and bool(alt) == bool(r["value"]),
                key,
            )
        else:
            check(x["integer"] == "UNIQUE" and "integer" in x["theorems"], key)
        writer.writerow(line + [r["value"], mode, x["integer"], x[mode], alt])
    check(used == scripts.keys(), "proof coverage")
    check(
        examples.keys() == {k for k, x in index.items() if x["integer"] == "MULTIPLE"},
        "collision coverage",
    )

    def count(test):
        tasks = {t for (t,), x in features.items() if test(x)}
        return [len(tasks), sum(t in tasks for t, i in index)]

    def replay(file, keys):
        rows = unique(read(DEST / file), "task", "id", "probe")
        check(
            rows.keys()
            == {(*k, p) for k in keys for p in ("anchor", "alternative", "flip")},
            file,
        )
        for (t, i, k), r in rows.items():
            w = examples[t, i]
            v = (
                w[k]["return_value"]
                if k != "flip"
                else int(not w["anchor"]["return_value"])
            )
            check(
                v == r["value"]
                and (r["status"] == "ADMITTED") == (r["exit_code"] == 0)
                and (
                    r["status"] == "ERROR"
                    or r["status"] == ("REJECTED" if k == "flip" else "ADMITTED")
                ),
                (t, i, k),
            )
        return dict(Counter(r["status"] for r in rows.values())), {
            k[:2] for k, r in rows.items() if r["status"] == "ERROR"
        }

    original, errors = replay("fulminate.jsonl", examples)
    control, _ = replay("conditional.jsonl", errors)
    summary = dict(
        libraries={k: sha(SUPPORT / k) for k in SUPPORT_FILES},
        scripts=len(scripts),
        proofs=dict(totals),
        membership={
            s: {
                k: dict(Counter(f(r) for r in records.values() if r["side"] == s))
                for k, records, f in (
                    ("previous", old, final),
                    ("first", new, lambda r: r["first"]),
                    ("replay", new, final),
                )
            }
            for s in ("require", "ensure")
        },
        changed=sum(final(old[k]) != final(r) for k, r in new.items()),
        answers=len(index),
        tasks=len(features),
        raw=dict(Counter(r["integer"] for r in index.values())),
        observed=dict(Counter(r[r["observe"]] for r in index.values())),
        collision_tasks=len({t for t, i in examples}),
        syntax={
            k: count(lambda x: x[k])
            for k in ("forall", "exists", "Fixpoint", "Inductive")
        },
        quantified=count(lambda x: x["exists"] or x["forall"]),
        cn=count(lambda x: x["cn_rec"] is not None),
        quantified_cn=count(
            lambda x: x["cn_rec"] is not None and (x["exists"] or x["forall"])
        ),
        quantified_cn_rec=count(lambda x: x["cn_rec"] and (x["exists"] or x["forall"])),
        fulminate=original,
        conditional=control,
    )
    return {
        "comparison.csv": stream.getvalue(),
        "summary.json": json.dumps(summary, indent=2, sort_keys=True) + "\n",
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--collect", action="store_true")
    for k in ("batch", "root", "binary", "runtime"):
        p.add_argument("--" + k, type=Path)
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    if a.run:
        from tools.benchmark.formaleval_jobs import work

        prepare(a, alternate=False)
        with ProcessPoolExecutor(a.jobs) as pool:
            list(pool.map(work, tasks(a.batch)))
    if a.run or a.collect:
        collect(a)
    for name, text in tables().items():
        if a.run or a.collect:
            (DEST / name).write_text(text)
        check((DEST / name).read_text() == text, name)
    print("Return observations and paired counterexamples checked.")
