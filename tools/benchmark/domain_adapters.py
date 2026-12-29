"""Propose collisions of conditional return observations. Replay each full declaration."""

import os
import re
import subprocess
from pathlib import Path
import z3

from tools.benchmark.domain_study import FE, check, load, read, models, sha
from tools.benchmark.formaleval_qcp import qcp_job
from tools.benchmark.formaleval_bind import project, call_body, bind
from tools.benchmark.fulminate_codegen import repair
from tools.contract_regression import check as run
from spectest.contract_bounds import scalar_guard
from spectest.contract_law import Law, View, _expression, _parse
from spectest.contract_query import _var, _range


def collision(c, terms, law):
    args = {d["name"]: _var(d["symbol"]) for d in c["args"] if "*" not in d["ctype"]}
    shared = {d["symbol"] for d in c["args"] if "*" not in d["ctype"]}
    x, y = z3.Ints("legal rejected")

    def measure(r):
        return z3.If(
            *[
                _expression(
                    _parse(re.sub(r"\breturn\b", "result", t.strip())),
                    [View(args, None, r, ())],
                )
                for t in terms
            ]
        )

    s = z3.Optimize()
    s.set(timeout=2000)
    s.add(z3.Or([scalar_guard(arm, shared) for arm in c["require"]]))
    for d in c["args"]:
        if d["name"] in args:
            s.add(_range(args[d["name"]], d["layout"], 32))
    for r in (x, y):
        s.add(_range(r, c["return_layout"], 32))
    s.add(
        measure(x) == measure(y),
        law.holds(View(args, None, x, ())),
        law.violation(View(args, None, y, ())),
    )
    s.minimize(z3.Sum([z3.Abs(t) for t in [*args.values(), x, y]]))
    if s.check() != z3.sat:
        return
    m = s.model()

    def value(t):
        return m.eval(t, model_completion=True).as_long()

    concrete = {}
    for d in c["args"]:
        n = d["name"]
        item = value(args[n]) if n in args else 0
        for _ in range(d["ctype"].count("*")):
            item = [item]
        concrete[n] = item
    return concrete, value(x), value(y)


def main_body(plan, definition, code, fn):
    """Supply explicit ghost maps by element type over the allocation tree."""
    *lines, call = call_body(plan, fn).splitlines()
    objects = {obj["address"]: obj for obj in plan["objects"]}
    for obj in objects.values():
        name = obj["name"]
        lines.append(
            f"c_add_to_ghost_state({name},sizeof {name},get_cn_stack_depth());"
        )
    ghost = re.search(r"\bcn_ghost\s+([^;]+);", definition)
    if ghost:
        tag = re.search(r"enum CN_GHOST_ENUM ghost_spec = (\w+);", code)[1]
        types = re.findall(r"(map<[^;]+?>)\s+\w+\s*(?:,|$)", ghost[1])
        check(len(types) == code.count("load_arg_from_ghost_frame("), fn)
        lines.append(f"push_ghost_frame({tag},{len(types)});")

        def make(addr, ty):
            if ty == "pointer":
                return f"convert_to_cn_pointer({objects[addr]['name']})"
            if ty == "integer":
                return f"convert_to_cn_integer({addr})"
            check(ty.startswith("map<integer,") and ty.endswith(">"), ty)
            var = f"map_{len(lines)}"
            lines.append(f"cn_map *{var}=map_create();")
            for k, v in enumerate(objects[addr]["values"]):
                elem = make(v, ty[len("map<integer,") : -1])
                lines.append(f"cn_map_set({var},convert_to_cn_integer({k}),{elem});")
            return var

        (root,) = [v for k, v in plan["addresses"].items() if plan["parameters"][k][1]]
        for j, t in enumerate(types):
            val = make(root, re.sub(r"\s+", "", t))
            lines.append(f"add_arg_to_ghost_frame({j},{val});")
    return "\n".join(
        [
            "int main(void){",
            "fulminate_init((struct fulm_init_config){.flags={.with_ghost_args=1}});",
            *lines,
            call,
            "return 0;}",
        ]
    )


def replay(folder, definition, fn, plan, value):
    folder.mkdir(parents=True)
    (folder / "out").mkdir()
    target = definition + f"\n{{ return {value}; }}\n"
    cc = "/usr/bin/clang"

    def invoke(*args):
        return subprocess.run(
            args,
            cwd=folder,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )

    def verdict(p):
        if "Failed at" in p.stdout and "function " + fn + "," in p.stdout:
            return "REJECTED"
        if p.returncode == 0 and "Failed at" not in p.stdout:
            return "ADMITTED"
        return "ERROR"

    params = ["cn", "instrument", "--cc=" + cc, "--output-dir=out"]
    raw = folder / "raw.c"
    raw.write_text(
        target
        + "int main(void)\n/*@ trusted; @*/\n{\n"
        + call_body(plan, fn)
        + "\nreturn 0; }\n"
    )
    result = invoke(*params, "--run", "raw.c")
    (folder / "raw.log").write_text(result.stdout)
    rec = dict(native=verdict(result), probe=sha(raw))
    if rec["native"] != "ERROR":
        check((folder / "out/raw.exec.c").is_file(), fn)
        return rec
    # Diagnostic only. Instrument the target without a caller, then supply
    # the ghost inputs via the runtime. Allow only enum spelling corrections.
    (folder / "target.c").write_text(target)
    p = invoke(*params, "target.c")
    check(p.returncode == 0, p.stdout[-240:])
    code, edits = repair((folder / "out/target.exec.c").read_text())
    check(all(e["kind"] == "ghost_tag" for e in edits), fn)
    src = folder / "monitor.c"
    src.write_text(code + "\n" + main_body(plan, definition, code, fn) + "\n")
    rt = Path(os.environ["OPAM_SWITCH_PREFIX"]) / "lib/cn/runtime"
    p = invoke(
        cc,
        "-g",
        "-fno-builtin",
        "-I" + str(rt / "include"),
        "monitor.c",
        str(rt / "libcn_exec.a"),
        "-o",
        "monitor",
    )
    check(p.returncode == 0, p.stdout[-240:])
    p = invoke("./monitor")
    (folder / "diagnostic.log").write_text(p.stdout)
    return rec | dict(diagnostic=verdict(p), renamed=len(edits))


def scan(a):
    for row in read(FE / "sources.jsonl"):
        cn = row.get("cn")
        if not cn:
            continue
        path = a.root / cn["path"]
        check(sha(path) == cn["sha256"], row["task"])
        text = path.read_text()
        spec = text[cn["spec_start"] : cn["spec_end"]]
        for match in re.finditer(r"\(([^()?;]+)\?([^?:;()]+):([^();?]+)\)\s*==", spec):
            if "return" not in match[0]:
                continue
            t = row["task"]
            annotation = models().get(("formal", int(t[1:4])))
            if not annotation or not cn["same_signature"]:
                continue
            c = load(a.batch / "qcp" / t / "source/contracts/unbound/frontend.json")[
                "contract"
            ]
            hit = collision(c, match.groups(), Law({"all": annotation["model"]}))
            if not hit:
                continue
            args, x, y = hit
            folder = a.batch / "adapters" / t
            plan = project(row, dict(args=args))
            vals = [x, y, 2 * x - y]
            job = qcp_job(a.root, row, a.binary, a.runtime)
            trials = [
                bind(plan, c, f"probe_{i}") | dict(outcome={"return": v})
                for i, v in enumerate(vals)
            ]
            rs = run(job | dict(query="contract", binds=trials), folder / "qcp")
            deps = re.findall(
                r"/\*@\s*(?:predicate|function)\b.*?@\*/", text[: cn["start"]], re.S
            )
            header = text[cn["start"] : cn["body_start"]].strip()
            check(header.endswith("@*/") and spec.strip() in header, t)
            definition = "\n".join([*deps, header])
            probes = []
            for i, v in enumerate(vals):
                obs = replay(folder / str(i), definition, cn["function"], plan, v)
                probes.append(dict(value=v, qcp=rs[i]["relation"], **obs))
            yield dict(task=t, adapter=match[0], args=args, probes=probes)
