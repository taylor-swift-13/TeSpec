"""Specialize unresolved declaration tests with closed local Rocq facts."""

import hashlib
import re
import shutil
import subprocess
import time
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory

import z3

from . import core
from .contract_ground_facts import (
    DOMAIN,
    IMAGE,
    RELATIONS,
    SUPPORT,
    WITNESSES,
    atoms,
    prove,
    residual,
    visible_terms,
)
from .contract_ground_terms import conversions, observations, spatial_residual
from .errors import JobError
from .heap_encoding import Unsupported
from .predicate_imports import _provider

NAME = re.compile(r"[A-Za-z_]\w*", re.ASCII)


def _context(source, config, imports):
    """Read the closed local dependency graph, in dependency order.

    Flat source modules must be adjacent to the declaration. Qualified
    modules must resolve on the configured runtime path.
    Do not merge equally named modules from different directories.
    """
    sources = {}
    pending = set()

    def visit(name):
        if name in sources:
            return
        if name in pending or len(pending) + len(sources) >= 32:
            raise ValueError("cyclic or oversized import graph")
        if not all(NAME.fullmatch(k) for k in name.split(".")) or name in {
            "GroundIntervals",
            "GroundRelations",
            "OutputWitnesses",
            "ReturnImage",
            "DomainImage",
            "Probe_Ground",
            "Observe_Ground",
        }:
            raise ValueError("unsupported ground import")
        path = (
            core._runtime_coq_module(name, config.qcip_root)
            if "." in name
            else source.with_name(name + ".v")
        )
        provider = _provider(name, source, config)
        if (
            not path
            or not provider
            or provider[0] != name
            or provider[1].resolve() != path.resolve()
        ):
            raise ValueError("nonlocal or ambiguous ground import")
        pending.add(name)
        data = path.read_bytes()
        for dep in core._coq_required_modules(data.decode()):
            if NAME.fullmatch(dep) and source.with_name(dep + ".v").is_file():
                visit(dep)
            elif "." in dep:
                lib = core._runtime_coq_module(dep, config.qcip_root)
                if lib and not lib.with_suffix(".vo").exists():
                    visit(dep)
        pending.remove(name)
        sources[name] = data

    for module in imports:
        visit(module)
    return sources


# Only the shipped, standard-library-only proof module is reusable.
# A worker never loads cached project definitions or user proof objects.
_support_object = {}


def _stage_support(work, module, support, compile_file):
    key = (
        shutil.which("coqc"),
        SUPPORT.read_bytes(),
        RELATIONS.read_bytes(),
        WITNESSES.read_bytes(),
        IMAGE.read_bytes() if module == DOMAIN else None,
        support,
    )
    path = work / module.name
    path.write_bytes(support)
    obj = path.with_suffix(".vo")
    cached = _support_object.get(module)
    if cached is not None and cached[0] == key:
        obj.write_bytes(cached[1])
    else:
        compile_file(path)
        _support_object[module] = (key, obj.read_bytes())


def _check(sources, imports, items, config, folder, deadline):
    flags = list(core._runtime_load_paths(config.qcip_root / "SeparationLogic"))
    support = SUPPORT.read_bytes()
    relations = RELATIONS.read_bytes()
    witnesses = WITNESSES.read_bytes()
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        paths = {}
        for name in sources:
            prefix, _, base = name.rpartition(".")
            root = work
            if prefix:
                root = work / prefix.replace(".", "/")
                root.mkdir(parents=True, exist_ok=True)
                if str(root) not in flags:
                    flags.extend(["-R", str(root), prefix])
            paths[name] = root / (base + ".v")

        def compile_file(path):
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError("ground timeout")
            result = subprocess.run(
                [
                    "coqc",
                    "-q",
                    *(
                        []
                        if path.name
                        in (
                            SUPPORT.name,
                            RELATIONS.name,
                            WITNESSES.name,
                            IMAGE.name,
                            DOMAIN.name,
                        )
                        else flags
                    ),
                    path.name,
                ],
                cwd=path.parent,
                capture_output=True,
                text=True,
                timeout=left,
                check=True,
            )
            return result.stdout

        _stage_support(work, SUPPORT, support, compile_file)
        _stage_support(work, RELATIONS, relations, compile_file)
        _stage_support(work, WITNESSES, witnesses, compile_file)
        extra = {}
        if any(a.get("image") for a in items):
            image = IMAGE.read_bytes()
            _stage_support(work, IMAGE, image, compile_file)
            extra["image_sha256"] = hashlib.sha256(image).hexdigest()
        if any(a.get("domain") for a in items):
            domain = DOMAIN.read_bytes()
            _stage_support(work, DOMAIN, domain, compile_file)
            extra["domain_sha256"] = hashlib.sha256(domain).hexdigest()
        for module, data in sources.items():
            path = paths[module]
            path.write_bytes(data)
            compile_file(path)
        spatial = any(
            "conversion" in a or re.search(r"\b(?:Znth|Zlength)\b", a["prop"])
            for a in items
        )
        found = prove(
            " ".join(imports),
            items,
            work,
            "Ground",
            compile_file,
            relations=True,
            spatial=spatial,
        )
        if not found:
            return {}, {}
        text = (work / "Observe_Ground.v").read_bytes()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "Observe_Ground.v").write_bytes(text)
    return found, {
        **extra,
        "proof_sha256": hashlib.sha256(text).hexdigest(),
        "witnesses_sha256": hashlib.sha256(witnesses).hexdigest(),
        "relations_sha256": hashlib.sha256(relations).hexdigest(),
        "support_sha256": hashlib.sha256(support).hexdigest(),
        "modules": {k: hashlib.sha256(v).hexdigest() for k, v in sources.items()},
        "checker": "coqc+Print Assumptions (pure), eq_refl (conversion)",
    }


def _point(record, case):
    raw = record["bind"]
    if record["status"] != "UNKNOWN" or "vary" in raw:
        return None
    if "check" in raw and raw["check"] != "execution":
        return None
    entry = "entry" in raw.get("law", {})
    if not entry and type(raw.get("outcome", {}).get("return")) is not int:
        return None
    point = {
        "id": case.case_id,
        "memory": case.memory,
        "bind": {"args": case.arguments, "values": case.values},
    }
    if raw.get("check") == "execution":
        point["execution"] = True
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
        seen = set()
        try:
            candidates_at_point = list(
                chain(
                    atoms(contract, point, defs, tokens, ranked=True),
                    observations(contract, point, defs),
                    conversions(contract, point, defs),
                )
            )
        except (ValueError, KeyError, Unsupported):
            continue
        for atom in candidates_at_point:
            key = atom["side"], atom["fact"]
            if key in seen:
                continue
            seen.add(key)
            ordinal = index.setdefault(atom["prop"], len(index))
            if ordinal == len(obligations):
                body = defs.get(atom["relation"], "")
                if "exists" in body:
                    atom["dependencies"] = True
                if "forall" in body:
                    atom["universal"] = True
                obligations.append(atom)
            selected.append((ordinal, atom))
        uses[point["id"]] = selected
    return obligations, uses


def context(source, raw, config, imports, contract, name):
    spec = core._find_function_spec(raw, contract["function"], name)
    prefix = core.source_with_local_includes(
        source, config.include_dirs, primary_source=raw[: spec.start], ordered=True
    )
    visible = core._source_coq_imports(prefix)
    if not visible or set(visible) != set(imports):
        raise ValueError("ambiguous import scope")
    sources = _context(source, config, visible)
    defs, tokens = visible_terms({m: sources[m] for m in visible})
    return visible, sources, defs, tokens


def replay(data, source, text, config, imports, pairs, output, budget, rocq_budget):
    """One proof batch per declaration. Rebuild each residual query independently."""
    from .contract_query import _request

    if not imports or not rocq_budget:
        return
    candidates = []
    for r, c in pairs:
        point = _point(r, c)
        if point is None:
            continue
        if r.get("check") == "execution" and data["contract"]["with"]:
            from .contract_readback import readback

            try:
                c = readback(
                    data, source, config, imports, c,
                    output / "contracts" / c.case_id, budget,
                )
            except (Unsupported, ValueError, z3.Z3Exception, RecursionError) as exc:
                r["ground_attempt"] = str(exc)
                continue
            point["bind"]["values"] = c.values
            r["readback"] = c.values
        candidates.append((r, c, point))
    if not candidates:
        return
    contract = data["contract"]
    try:
        raw = text
        imports, sources, defs, tokens = context(
            source, raw, config, imports, contract, candidates[0][1].spec
        )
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
        if sources != _context(source, config, imports) or raw != core.read_source_text(
            source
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
            if isinstance(exc, subprocess.CalledProcessError):
                rec["ground_detail"] = exc.stderr[-420:]
            elif isinstance(exc, ValueError):
                rec["ground_detail"] = str(exc)
        return

    for rec, case, point in candidates:
        claims = [
            {
                "id": a["id"],
                "side": a["side"],
                "fact": a["fact"],
                "claim": a["prop"],
                "status": found[i] if found[i] in ("NO", "CONVERT") else "YES",
                "theorem": f"observed_{i}",
            }
            for i, a in uses.get(point["id"], ())
            if i in found
        ]
        if not claims:
            continue
        side = "ensure" if "expected" in point else "require"
        outcome = rec["bind"].get("outcome", {})
        trial = {
            k: rec[k] for k in ("id", "spec", "scope", "execution", "expect", "bind")
        }
        if rec.get("check") == "execution":
            trial["check"] = "execution"
            if "readback" in rec:
                trial["readback"] = rec["readback"]
        if "law" in rec:
            trial.update(law=rec["law"], law_scope=rec["law_scope"])
        trial.update(
            stage="entry", status="UNKNOWN", entry="UNKNOWN", relation="UNKNOWN"
        )
        out = output / "contracts" / case.case_id / "specialized"
        out.mkdir(exist_ok=True)
        try:
            reduced, pin = residual(
                contract,
                point,
                side,
                [p for p in claims if p["status"] != "CONVERT"],
                definitions=defs,
            )
            if any(p["status"] == "CONVERT" for p in claims):
                from .auto_route import _verified_prelude

                if not _verified_prelude(
                    {"qcip_root": str(config.qcip_root)}, set(), matrix=True
                ):
                    raise ValueError("unverified spatial prelude")
            reduced, matrix = spatial_residual(reduced, point, defs, claims)
            if any(outcome.get(k) != v for k, v in pin.items()):
                raise ValueError("unfixed answer")
            _request(
                data | {"contract": reduced},
                source,
                config,
                [] if matrix else imports,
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
            rec["ground_attempt"] = trial.get("constructor_error", str(exc))
            continue
        if trial["status"] == "UNKNOWN":
            rec["ground_attempt"] = trial.get("constructor_error", trial["reason"])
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
