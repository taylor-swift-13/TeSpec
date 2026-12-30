"""Isolate lifetime bookkeeping in CN diagnostics without replacing any verdict."""

import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import fulminate_replay as replay
from tools.benchmark.effects_comparison import check, sha
from tools.benchmark.formaleval_repair import UNIT, checked
from tools.benchmark.formaleval_runtime import ARMS


def instrument(source, edits):
    """Pair a registered for-local with removal at its C lexical scope exit."""
    lines = source.splitlines(keepends=True)
    hooks = []
    for edit in edits:
        if edit["kind"] != "for_initializer":
            continue
        i = edit["line"] - 1
        decl = re.fullmatch(
            r"(?P<type>[\w ]+) (?P<var>\w+) = "
            r"\(c_add_to_ghost_state\(\(&(?P=var)\), sizeof\((?P=type)\), "
            r"get_cn_stack_depth\(\)\), .+\);\n",
            lines[i],
        )
        check(
            i > 0
            and lines[i - 1].strip() == "for ("
            and decl
            and edit["after"] in lines[i],
            "unexpected loop registration",
        )
        hook = f"tespec_scope_exit_{i}"
        check(hook not in source, "helper collision")
        hooks.append(
            f"static void {hook}({decl['type']} *p) "
            "{ c_remove_from_ghost_state(p, sizeof(*p)); }\n"
        )
        lines[i] = lines[i].replace(" = ", f" __attribute__((cleanup({hook}))) = ", 1)
    check(hooks, "no registered for-local")
    start = lines.index("#include <cn-executable/utils.h>\n") + 1
    return "".join(lines[:start] + hooks + lines[start:]), len(hooks)


def run(base, out, tools):
    prior = checked(base, tools)
    check(sha(base / "edits.json") == prior["repair"]["edits_sha256"], "edit log")
    source = (base / UNIT).read_text()
    code, count = instrument(source, json.loads((base / "edits.json").read_bytes()))
    target = prior["function"]
    sites = replay.target_checks(code, target)
    check(sites == replay.target_checks(source, target), "changed check sites")
    (out / "out").mkdir(parents=True, exist_ok=False)
    (out / UNIT).write_text(code)
    r = dict(sites, stages=[])
    for name, argv in replay.commands(tools)[1:]:
        step = replay._stage(out, name, argv, 30)
        r["stages"].append(step)
        if step["timed_out"] or step["returncode"]:
            break
    replay.finalize(out, r)
    hit = r.get("failed_at", {})
    return {
        "source": prior["unit_sha256"],
        "original_log": prior["stages"][-1]["log_sha256"],
        "leak": "Postcondition leak check failed."
        in (base / "execute.log").read_text(),
        "before": prior["reason"],
        "registrations": count,
        "unit": sha(out / UNIT),
        "after": r["reason"],
        "log": step["log_sha256"],
        "false_post_detected": r["reason"] == "check_post"
        and hit.get("function") == target
        and "cn_assert(convert_to_cn_bool(false), POST)"
        in code.splitlines()[hit["line"] - 1],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for field in ("cn", "tables", "output", "receipt"):
        p.add_argument(field, type=Path)
    args = p.parse_args()
    tools = replay.toolchain(args.receipt)
    with (args.tables / "formaleval.csv").open() as f:
        rows = [r for r in csv.DictReader(f) if r["diagnostic"] == "FAIL"]
    results = []
    for row in rows:
        key = Path(ARMS[row["diagnostic_variant"]]) / row["task"] / row["id"]
        record = {
            k: row[k]
            for k in ("task", "id", "same_code", "diagnostic_variant", "latest_paired")
        }
        for mode in ("original", "negative"):
            record[mode] = run(args.cn / key / mode, args.output / key / mode, tools)
        print(
            key,
            record["original"]["leak"],
            record["original"]["after"],
            record["negative"]["false_post_detected"],
        )
        results.append(record)
    (args.tables / "lifetimes.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
