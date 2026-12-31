"""Check the ownership of QCP predicates before using an example as a test.

A short Rocq name is local to the translation unit. Only the runtime selected
by the job can supply a missing provider. No search of other benchmark cases.
"""

import hashlib
import json
import re
import subprocess
import time
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MappingProxyType

from . import core
from .certificates import strip_comments
from .errors import JobError

_ID = r"[A-Za-z_][A-Za-z_0-9']*"
_EE = "SimpleC.EE."
_DECL = re.compile(
    rf"(?:(?:Local|Global|Program)\s+)*(?:Definition|Fixpoint|Inductive|CoInductive|Record|CoFixpoint)\s+({_ID})\b"
)
_PROOF = re.compile(
    rf"(?:Lemma|Theorem|Corollary|Fact|Remark|Proposition)\s+({_ID})\s*:"
)


@lru_cache(maxsize=128)
def _commands(raw):
    return tuple(commands(raw))


def commands(raw):
    """Stream sentences for large generated modules outside the library cache."""
    # Mask comments and string delimiters when locating full stops, but keep
    # string *contents* (in particular field names) in the identity.
    text = strip_comments(raw.decode())
    masked = core._coq_dependency_code(text)
    start = 0
    for m in re.finditer(r"\.(?=\s|$)", masked):
        yield text[start : m.start()].strip()
        start = m.end()
    if text[start:].strip():
        raise JobError("incomplete Rocq library")


@lru_cache(maxsize=64)
def _normalized_commands(raw):
    """Shared immutable syntax, keyed by the verified bytes of a module."""
    return tuple(" ".join(c.split()) for c in _commands(raw))


# Only complete sentences between Proof and Qed can be erased. In
# particular, a bullet or a goal selector cannot hide a vernacular command.
_PROOF_EFFECT = re.compile(
    r"\b(?:admit|give_up|Admit|Admitted|Abort|Defined|Qed|Require|Import|Export|Notation|Module|"
    r"Scope|Set|Unset|Definition|Axiom|Parameter|Section|Instance|Ltac|Hint|"
    r"Arguments|Fixpoint|Theorem|Lemma|Coercion|Declare|Derive|Equations|Load|"
    r"Canonical|Variable|Record|Class|Infix|Inductive|Universe|Context|Existing)\b"
)


def inert_proof_step(command):
    """Check a tactic sentence only for its effect on subsequent declarations."""
    step = re.sub(r"^(?:[{}+*-]|\d+:|\s)+", "", command)
    return bool(
        re.match(
            r"(?:[a-z]|Intros\b|Intros_p\b|Exists\b|Left\b|Right\b|Split\b|[A-Z]\w*\.[a-z])",
            step,
        )
        and not _PROOF_EFFECT.search(step)
    )


@lru_cache(maxsize=64)
def _declarations(raw, namespace):
    """Compare declarations, allowing only opaque, tactic-only lemma differences.

    This never edits the source compiled by Rocq. Unknown vernacular, Defined,
    admitted proofs and effects inside proof scripts prevent coalescing.
    """
    declarations = []
    lemmas = {}
    imports = set()
    commands = iter(_commands(raw))
    for command in commands:
        theorem = _PROOF.match(command)
        if theorem and next(commands, None) == "Proof":
            for step in commands:
                if step == "Qed":
                    break
                if not inert_proof_step(step):
                    raise JobError("unsupported command in opaque proof")
            else:
                raise JobError("unclosed opaque proof")
            lemmas.setdefault(theorem[1], []).append(
                command if '"' in command else " ".join(command.split())
            )
            continue
        if theorem:
            raise JobError("unsupported theorem declaration")
        if command.startswith("From " + namespace + " Require "):
            imports.update(core._coq_required_modules(command + "."))
            command = command.replace(
                "From " + namespace + " Require ", "From @sibling Require ", 1
            )
        declarations.append(command)
    statements = MappingProxyType({k: tuple(v) for k, v in lemmas.items()})
    return tuple(declarations), statements, frozenset(imports)


@lru_cache(maxsize=32)
def _module_imports(raw):
    return tuple(core._coq_required_modules(raw.decode()))


def _equivalent(candidates, root, evidence, seen):
    """Require the complete computational declaration stream and siblings to agree."""
    if candidates in seen:
        return
    if len(seen) >= 64:
        raise JobError("too many example dependencies")
    seen.add(candidates)
    reference = None
    shared = {}
    siblings = {}
    for logical in candidates:
        path = core._runtime_coq_module(logical, root)
        if path is None:
            raise JobError("missing example dependency " + logical)
        data = path.read_bytes()
        evidence[logical] = hashlib.sha256(data).hexdigest()
        namespace = logical.rpartition(".")[0]
        declarations, lemmas, direct = _declarations(data, namespace)
        imports = set(direct)
        if reference is not None and reference != declarations:
            raise JobError("different computational declarations")
        reference = declarations
        for name, statements in lemmas.items():
            if shared.setdefault(name, statements) != statements:
                raise JobError("different statement of " + name)
        for imported in _module_imports(data):
            if sibling := core._runtime_sibling(logical, imported, root):
                imports.add(sibling)
        for name in imports:
            siblings.setdefault(name.removeprefix(namespace + "."), []).append(name)
    for group in siblings.values():
        if len(group) != len(candidates):
            raise JobError("inconsistent sibling dependencies")
        _equivalent(tuple(group), root, evidence, seen)


def _provider(name, source, config):
    root = config.qcip_root
    path = core._resolve_source_coq_module(name, source, root)
    runtime = core._runtime_coq_module(name, root)
    if runtime and path and core._sha256(runtime) != core._sha256(path):
        raise JobError("shadowed runtime module " + name)
    if path or runtime:
        return name, path or runtime, {}
    relative = Path(*name.split(".")).with_suffix(".v")
    paths = sorted(
        {
            (p / relative).resolve()
            for p in config.include_dirs
            if (p / relative).is_file()
        }
    )
    if paths:
        if len({core._sha256(p) for p in paths}) != 1:
            raise JobError("ambiguous local import " + name)
        return name, paths[0], {}
    examples = root / "SeparationLogic/examples"
    if "." in name or not examples.is_dir():
        return None
    # Preserve the original subdirectory where one exists. Do not resolve a
    # basename by scanning unrelated subtrees.
    subdir = Path() if source.parent.name == "examples" else Path(source.parent.name)
    candidates = tuple(
        sorted(
            _EE + ".".join((p.name, *subdir.parts, name))
            for p in examples.iterdir()
            if re.fullmatch(_ID, p.name) and (p / subdir / relative).is_file()
        )
    )
    if not candidates:
        return None
    evidence = {}
    if len(candidates) > 1:
        _equivalent(candidates, root, evidence, set())
    selected = candidates[0]
    return selected, core._runtime_coq_module(selected, root), evidence


def _predicates(source, spec):
    used = set(re.findall(r"\b" + _ID + r"(?:::" + _ID + r")*", spec))
    for body in core.extern_declarations(source):
        end = 0
        while (start := body.find("(", end)) >= 0:
            decl, end = core._consume_balanced(body, start, "(", ")")
            colon = core._top_level_colon(decl)
            if colon is None:
                continue
            result = core._split_top_level(decl[colon + 1 :], "->")[-1]
            if core._strip_outer_parentheses(result.strip()) in {"Assertion", "Prop"}:
                yield from used.intersection(decl[:colon].split())


@lru_cache(maxsize=64)
def _export_index(raw):
    """Cache declaration syntax, leaving provider resolution to each job."""
    commands = _commands(raw)
    local = set()
    # Ordinary modules qualify declarations. Sections do not. Leave
    # signatures, functors and aliases to Rocq's visibility check.
    scopes = []
    for command in commands:
        if re.match(r"(Module|Section)\s", command) and ":=" not in command:
            if command.startswith("Section "):
                scopes.append("")
            else:
                name = re.fullmatch(rf"Module\s+({_ID})", command)
                scopes.append(name[1] if name else None)
        elif command.startswith("End ") and scopes:
            scopes.pop()
        elif (
            None not in scopes
            and not command.startswith("Local ")
            and (m := _DECL.match(command))
        ):
            local.add("::".join([*(s for s in scopes if s), m[1]]))
    dependencies = []
    for command in commands:
        if command.startswith(("From ", "Require ")) and "Require Export" in command:
            dependencies.extend(core._coq_required_modules(command + "."))
    return frozenset(local), tuple(dependencies)


def _exports(path, root, seen):
    if path in seen or len(seen) >= 64:
        return
    seen.add(path)
    local, deps = _export_index(path.read_bytes())
    for name in local:
        yield name, str(path)
    for dep in deps:
        target = core._runtime_coq_module(dep, root)
        if target:
            for name, provider in _exports(target, root, seen):
                if name not in local:
                    yield name, provider


def _check_names(source, config, modules, missing, visibility):
    """Ask Rocq about names introduced by functors, re-exports or the VC prelude."""
    from .auto_original_arm import (
        _check_runtime_prelude,
        _compile_original,
        _decision_compiler,
    )

    names = [name.replace("::", ".") for name in missing]
    if not all(core._COQ_MODULE_RE.fullmatch(n) for n in names):
        return "invalid_predicate"
    program = "".join(f"Check @{name}.\n" for name in names)
    header = (
        "From SimpleC.Verification Require Import VCPrelude.\nImport naive_C_Rules.\n"
    )
    with TemporaryDirectory(prefix="tespec-names-") as tmp:
        manifest = {
            "files": {"goal": "Visibility.v"},
            "qcip_root": str(config.qcip_root),
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
        }
        deadline = time.monotonic() + 20
        try:
            imports = "".join(
                f"Require Import {rec['module']}.\n" for rec in modules.values()
            )
            if imports:
                annotations = "".join(
                    f"/*@ Import Coq Require Import {rec['module']} */\n"
                    for rec in modules.values()
                )
                manifest["coq_dependencies"] = core._stage_source_coq_dependencies(
                    source,
                    source,
                    config.qcip_root,
                    Path(tmp),
                    annotations,
                    manifest["runtime_dependencies"],
                    include_dirs=config.include_dirs,
                )
            # In an offline corpus scan many jobs have the same namespace.
            # Reuse positive symbol lookups only inside that scan. Every job
            # stages and fingerprints its own import closure first.
            if visibility is not None:
                key = (
                    config.qcip_root,
                    _check_runtime_prelude(config.qcip_root),
                    _decision_compiler(deadline, Path(tmp), None)["sha256"],
                    imports,
                    tuple(
                        (dep["module"], dep["sha256"], dep.get("compiled_sha256"))
                        for dep in manifest["coq_dependencies"]
                        + manifest["runtime_dependencies"]
                    ),
                )
                if visibility.get(key, set()).issuperset(names):
                    return None
            _compile_original(
                manifest, None, (header + imports).encode(), program, deadline,
                namespace_probe=True,
            )
            if visibility is not None:
                visibility.setdefault(key, set()).update(names)
            return None
        except subprocess.CalledProcessError as error:
            message = core._subprocess_text(error.stderr)
            if "Visibility.v" in message and "was not found" in message:
                return "missing_predicate"
            return "visibility_unverified"
        except (JobError, ValueError, OSError, subprocess.SubprocessError):
            return "visibility_unverified"


def inspect_predicates(source, signatures, spec, config, *, visibility=None):
    """Inventory selected Extern predicates without running the implementation."""
    predicates = sorted(set(_predicates(signatures, spec)))
    imports = core._source_coq_imports(
        "\n".join(t[0] for t in core.qcp_annotations(signatures, include_line=True))
    )
    owners = {name: set() for name in predicates}
    records, aliases, issues = {}, {}, []
    for name in imports:
        if name.startswith("Coq."):
            continue
        try:
            found = _provider(name, source, config)
            if not found:
                issues.append({"reason": "missing_module", "name": name})
                continue
            logical, path, evidence = found
            records[name] = {
                "module": logical,
                "source": str(path),
                "sha256": core._sha256(path),
            }
            if evidence:
                records[name]["compared"] = evidence
            if name != logical:
                aliases[name] = logical
            if predicates:
                for symbol, owner in _exports(path, config.qcip_root, set()):
                    if symbol in owners:
                        owners[symbol].add(owner)
        except (JobError, OSError, UnicodeError) as error:
            issues.append(
                {"reason": "unresolved_module", "name": name, "detail": str(error)}
            )
    missing = [name for name, paths in owners.items() if not paths]
    reason = "unresolved_predicate"
    if missing and not issues:
        reason = _check_names(source, config, records, missing, visibility)
        if reason is None:
            for name in missing:
                owners[name].add("rocq-visible")
    for name, paths in owners.items():
        if len(paths) != 1:
            issues.append(
                {"reason": "ambiguous_predicate" if paths else reason, "name": name}
            )
    return {
        "eligible": not issues,
        "issues": issues,
        "aliases": aliases,
        "modules": records,
        "predicates": {name: sorted(paths) for name, paths in owners.items()},
    }


def audit_job(path, *, visibility=None, case_ids=None):
    path = Path(path).resolve()
    raw = path.read_bytes()
    job = json.loads(raw)
    source = core._resolve(path.parent, job["source"], "source")
    config = core._parse_qcp_config(job, path.parent, source.parent)
    text = core.read_source_text(source)
    if job.get("spec_file"):
        text = core.attach_spec_to_source(
            text,
            core.read_source_text(
                core._resolve(path.parent, job["spec_file"], "spec_file")
            ),
            job["function"],
        )
    signatures = core.source_with_local_includes(
        source, config.include_dirs, primary_source=text
    )
    specs = {
        case.spec
        for case in core._job_bind_cases(job)
        if case_ids is None or case.case_id in case_ids
    }
    selected = "\n".join(
        core._find_function_spec(text, job["function"], name).body
        for name in sorted(specs, key=str)
    )
    return {
        **inspect_predicates(
            source, signatures, selected, config, visibility=visibility
        ),
        "translation_unit_sha256": hashlib.sha256(signatures.encode()).hexdigest(),
        "source_sha256": core._sha256(source),
        "job_sha256": hashlib.sha256(raw).hexdigest(),
    }


def missing_leaves(job_path, audit):
    """Recover an omitted base constructor only from the selected inductive.

    Require a unique top-level declaration, a matching recursive constructor
    already visible in QCP, and a single nullary alternative. This is a
    proposal only. The ordinary entry check must establish its meaning.
    """
    job_path = Path(job_path).resolve()
    job = json.loads(job_path.read_bytes())
    source = core._resolve(job_path.parent, job["source"], "source")
    config = core._parse_qcp_config(job, job_path.parent, source.parent)
    text = core.source_with_local_includes(source, config.include_dirs)
    signatures = core._extern_logic_signatures(text)
    results = {}
    for ty, producers in signatures.producers.items():
        recursive = {name for name, args in producers if ty in args}
        if (
            not recursive
            or any(not args for _, args in producers)
            or not re.fullmatch(_ID, ty)
        ):
            continue
        matches = []
        for record in audit["modules"].values():
            raw = Path(record["source"]).read_bytes()
            if hashlib.sha256(raw).hexdigest() != record["sha256"]:
                raise JobError("changed constructor provider")
            for cmd in _commands(raw):
                if cmd.startswith(("Module ", "Section ")):
                    break
                decl = re.fullmatch(
                    rf"Inductive\s+{ty}\s*:\s*(?:Type|Set)\s*:=\s*(.+)", cmd, re.DOTALL
                )
                if decl:
                    matches.append(decl[1])
        if len(matches) != 1:
            continue
        arms = [p.strip() for p in matches[0].split("|") if p.strip()]
        leaves = [m[1] for a in arms if (m := re.fullmatch(rf"({_ID})\s*:\s*{ty}", a))]
        if len(leaves) != 1 or re.search(rf"\b{re.escape(leaves[0])}\b", text):
            continue
        if any(re.match(rf"{name}\s*:", a) for name in recursive for a in arms):
            results[ty] = leaves[0]
    return results


def qualify_job(job_path, output, audit, *, leaves=None):
    """Stage only the selected module tokens, retaining the unmodified user job."""
    from .layout_job import stage_frontend

    job_path = Path(job_path).resolve()
    job = json.loads(job_path.read_bytes())
    source = core._resolve(job_path.parent, job["source"], "source")
    config = core._parse_qcp_config(job, job_path.parent, source.parent)
    if not audit["eligible"] or not (audit["aliases"] or leaves):
        raise JobError("no verified module binding")
    if (
        core._sha256(job_path) != audit["job_sha256"]
        or core._sha256(source) != audit["source_sha256"]
    ):
        raise JobError("job changed during predicate resolution")
    for record in audit["modules"].values():
        if core._sha256(Path(record["source"])) != record["sha256"]:
            raise JobError("changed predicate dependency")
        for name, digest in record.get("compared", {}).items():
            target = core._runtime_coq_module(name, config.qcip_root)
            if target is None or core._sha256(target) != digest:
                raise JobError("changed predicate alternative")
    output.mkdir(parents=True, exist_ok=True)
    for field in ("source", "spec_file"):
        if job.get(field):
            path = core._resolve(job_path.parent, job[field], field)
            job[field] = str(
                stage_frontend(
                    path, config.include_dirs, output / "frontend", audit["aliases"]
                )
            )
    if leaves:
        if leaves != missing_leaves(job_path, audit):
            raise JobError("unverified constructor declaration")
        staged = Path(job["source"])
        text = staged.read_text()
        includes = list(core._QUOTED_INCLUDE_RE.finditer(text))
        if not includes:
            raise JobError("no header declaring the recursive type")
        start = text.find("\n", includes[-1].end())
        if start < 0:
            raise JobError("incomplete header context")
        declarations = "".join(
            f"\n/*@ Extern ({name} : {ty}) */" for ty, name in leaves.items()
        )
        staged.write_text(text[:start] + declarations + text[start:])
    for record in audit["modules"].values():
        found = _provider(record["module"], Path(job["source"]), config)
        if not found or core._sha256(found[1]) != record["sha256"]:
            raise JobError("provider changed after staging " + record["module"])
    job["qcp"] = dict(
        job.get("qcp", {}),
        binary=str(config.binary),
        qcip_root=str(config.qcip_root),
        include_dirs=[str(p) for p in config.include_dirs],
    )
    resolved = output / "job.json"
    resolved.write_text(json.dumps(job, indent=2) + "\n")
    return resolved
