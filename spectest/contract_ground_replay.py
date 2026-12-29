"""Specialize unresolved declaration tests with closed local Rocq facts."""

import hashlib
import re
import shutil
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import z3

from . import core
from .contract_ground_facts import SUPPORT, atoms, prove, residual, visible_terms
from .errors import JobError
from .heap_encoding import Unsupported
from .predicate_imports import _provider

NAME = re.compile(r"[A-Za-z_]\w*", re.ASCII)


def _context(source, config, imports):
    """Read the closed local dependency graph, in dependency order.

    Restrict this fallback to direct, flat imports alongside the source.
    Nonlocal dependencies are resolved by the configured compiler load path.
    Do not merge equally named modules from different directories.
    """
    sources = {}
    pending = set()

    def visit(name):
        if name in sources:
            return
        if name in pending or len(pending) + len(sources) >= 32:
            raise ValueError("cyclic or oversized import graph")
        if not NAME.fullmatch(name) or name in {
            "GroundIntervals",
            "Probe_Ground",
            "Observe_Ground",
        }:
            raise ValueError("unsupported ground import")
        path = source.with_name(name + ".v")
        provider = _provider(name, source, config)
        if (
            not provider
            or provider[0] != name
            or provider[1].resolve() != path.resolve()
        ):
            raise ValueError("nonlocal or ambiguous ground import")
        pending.add(name)
        data = path.read_bytes()
        for dep in core._coq_required_modules(data.decode()):
            if NAME.fullmatch(dep) and source.with_name(dep + ".v").is_file():
                visit(dep)
        pending.remove(name)
        sources[name] = data

    for module in imports:
        visit(module)
    return sources


# Only the shipped, standard-library-only proof module is reusable.
# A worker never loads cached project definitions or user proof objects.
_support_object = None


def _stage_support(work, support, compile_file):
    global _support_object
    key = (shutil.which("coqc"), support)
    path = work / SUPPORT.name
    path.write_bytes(support)
    obj = path.with_suffix(".vo")
    cached = _support_object
    if cached is not None and cached[0] == key:
        obj.write_bytes(cached[1])
    else:
        compile_file(path)
        _support_object = (key, obj.read_bytes())


def _check(sources, imports, items, config, folder, deadline):
    flags = core._runtime_load_paths(config.qcip_root / "SeparationLogic")
    support = SUPPORT.read_bytes()
    with TemporaryDirectory() as tmp:
        work = Path(tmp)

        def compile_file(path):
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError("ground timeout")
            result = subprocess.run(
                [
                    "coqc",
                    "-q",
                    *([] if path.name == SUPPORT.name else flags),
                    path.name,
                ],
                cwd=work,
                capture_output=True,
                text=True,
                timeout=left,
                check=True,
            )
            return result.stdout

        _stage_support(work, support, compile_file)
        for module, data in sources.items():
            path = work / (module + ".v")
            path.write_bytes(data)
            compile_file(path)
        found = prove(" ".join(imports), items, work, "Ground", compile_file)
        if not found:
            return {}, {}
        text = (work / "Observe_Ground.v").read_bytes()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "Observe_Ground.v").write_bytes(text)
    return found, {
        "proof_sha256": hashlib.sha256(text).hexdigest(),
        "support_sha256": hashlib.sha256(support).hexdigest(),
        "modules": {k: hashlib.sha256(v).hexdigest() for k, v in sources.items()},
        "checker": "coqc+Print Assumptions",
    }


def _point(record, case):
    raw = record["bind"]
    if record["status"] != "UNKNOWN" or "check" in raw or "vary" in raw:
        return None
    entry = "entry" in raw.get("law", {})
    if not entry and type(raw.get("outcome", {}).get("return")) is not int:
        return None
    point = {
        "id": case.case_id,
        "bind": {"args": case.arguments, "values": case.values},
    }
    if not entry:
        point["expected"] = raw["outcome"]["return"]
    return point


def _batch(contract, candidates, defs, tokens):
    """Share proofs of identical closed propositions within this import scope.

    Applicability is checked separately at every use. In particular a proof
    of P(3) does not authorize replacing P(x) without reconstructing x.
    """
    index = {}
    obligations = []
    uses = {}
    for _, _, point in candidates:
        selected = []
        for atom in atoms(contract, point, defs, tokens):
            ordinal = index.setdefault(atom["prop"], len(index))
            if ordinal == len(obligations):
                obligations.append(atom)
            selected.append((ordinal, atom))
        uses[point["id"]] = selected
    return obligations, uses


def replay(data, source, text, config, imports, pairs, output, budget, rocq_budget):
    """One proof batch per declaration. Rebuild each residual query independently."""
    from .contract_query import _request

    if not imports or not rocq_budget:
        return
    candidates = [(r, c, p) for r, c in pairs if (p := _point(r, c))]
    if not candidates:
        return
    contract = data["contract"]
    try:
        spec = core._find_function_spec(
            text, contract["function"], candidates[0][1].spec
        )
        if core._source_coq_imports(text[: spec.start]) != imports:
            return
        sources = _context(source, config, imports)
        defs, tokens = visible_terms({m: sources[m] for m in imports})
        items, uses = _batch(contract, candidates, defs, tokens)
        if not items or len(items) > 256:
            return
        folder = output / "contracts" / candidates[0][1].case_id / "proofs"
        found, receipt = _check(
            sources,
            imports,
            items,
            config,
            folder,
            time.monotonic() + rocq_budget / 1000,
        )
        if not found:
            return
        receipt["proof"] = str((folder / "Observe_Ground.v").relative_to(output))
        if any(
            source.with_name(k + ".v").read_bytes() != v for k, v in sources.items()
        ):
            raise ValueError("definition changed")
    except (
        JobError,
        KeyError,
        OSError,
        ValueError,
        Unsupported,
        subprocess.SubprocessError,
    ) as exc:
        for rec, _, _ in candidates:
            rec["ground_attempt"] = type(exc).__name__
        return

    for rec, case, point in candidates:
        claims = [
            {
                "id": a["id"],
                "side": a["side"],
                "fact": a["fact"],
                "claim": a["prop"],
                "status": "NO" if found[i] == "NO" else "YES",
                "theorem": f"observed_{i}",
            }
            for i, a in uses[point["id"]]
            if i in found
        ]
        if not claims:
            continue
        side = "ensure" if "expected" in point else "require"
        outcome = rec["bind"].get("outcome", {})
        trial = {
            k: rec[k] for k in ("id", "spec", "scope", "execution", "expect", "bind")
        }
        if "law" in rec:
            trial.update(law=rec["law"], law_scope=rec["law_scope"])
        trial.update(
            stage="entry", status="UNKNOWN", entry="UNKNOWN", relation="UNKNOWN"
        )
        out = output / "contracts" / case.case_id / "specialized"
        out.mkdir(exist_ok=True)
        try:
            reduced, pin = residual(contract, point, side, claims)
            if any(outcome.get(k) != v for k, v in pin.items()):
                raise ValueError("unfixed answer")
            _request(
                data | {"contract": reduced},
                source,
                config,
                imports,
                {},
                case,
                outcome,
                budget,
                trial,
                out,
            )
        except (
            Unsupported,
            ValueError,
            JobError,
            z3.Z3Exception,
            RecursionError,
        ) as exc:
            rec["ground_attempt"] = str(exc)
            continue
        if trial["status"] == "UNKNOWN":
            continue
        trial.update(
            ground_evidence=receipt
            | {
                "claims": claims,
                "previous": rec["reason"],
                "obligations": "specialized",
            },
            core={"eligible": False, "reason": "kernel_specialization"},
        )
        rec.clear()
        rec.update(trial)
