"""Construct pure alternatives and compile original VC groups in their pinned context."""

import hashlib
import os
import re
import shutil
import subprocess
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from . import coq_objects, paired_entry
from .auto_definitions import (
    ID,
    PRELUDE,
    QCP_INTEGER_PRELUDE,
    frozen_bytes,
    require,
    split_operator,
    unparen,
)
from .auto_guard_recheck import alignment_proof_source
from .certificates import QUALIFIED, check_dependency_namespace, digest
from .core import (
    _consume_balanced,
    _coq_dependency_code,
    _coq_load_path_args,
    _coq_required_modules,
    _runtime_coq_module,
    _runtime_sibling,
)
from .heap_encoding import Unsupported

_RUNTIME_PRELUDE = "SimpleC.Verification.VCPrelude"
# Each Coq object pins the digests of its imports. Both builds use the
# identical VCPrelude.v. Reproduction and verification are in docs/auto.md.
_RUNTIME_PRELUDE_OBJECTS = frozenset({
    "fe90bf1ebe715f9c20c9e27d2ade6ad9be3cf7071f4b8e4bb6eb606a98248a23",  # bundled
    "8d906ef5479a8792db4b3dc193e637e9dd1f3032a163c46aa8f9e18e0252ad9b",  # Coq 8.20.1, arm64 macOS
})


def _check_runtime_prelude(qcip):
    source = _runtime_coq_module(_RUNTIME_PRELUDE, qcip)
    require(source is not None, "missing_qcp_runtime_prelude")
    frozen_bytes(source, QCP_INTEGER_PRELUDE["../Verification/VCPrelude.v"])
    identity = digest(source.with_suffix(".vo"))
    require(identity in _RUNTIME_PRELUDE_OBJECTS, "unverified_runtime_prelude_object")
    return identity


def _pure_term(body):
    """Construct a candidate for forall ..., TT && emp |-- pure facts && emp."""
    if not body.startswith("forall "):
        return None
    header, formula = split_operator(body[7:], ",")
    sides = split_operator(formula, "|--")
    if not sides or unparen(sides[0]).split() != ["TT", "&&", "emp"]:
        return None
    names, hypotheses = [], {}
    while header:
        binder, end = _consume_balanced(header, 0, "(", ")")
        header = header[end:].strip()
        symbol, ty = (s.strip() for s in binder.split(":", 1))
        require(
            re.fullmatch(ID, symbol)
            and symbol not in names
            and symbol not in {"_", "tespec_m", "tespec_h"},
            "unbound_or_shadowed_binder",
        )
        names.append(symbol)
        hypotheses[unparen(ty)] = symbol
    parts = [s.strip() for s in unparen(sides[1]).split("&&")]
    if not (1 < len(parts) <= 128 and parts[-1] == "emp"):
        return None
    terms = []
    for atom in parts[:-1]:
        if not (atom.startswith("“") and atom.endswith("”")):
            return None
        prop = unparen(atom[1:-1])
        if prop in hypotheses:
            term = hypotheses[prop]
        elif prop == "True":
            term = "Coq.Init.Logic.I"
        elif ne := re.fullmatch(r"(-?\d{1,80})\s*<>\s*(-?\d{1,80})", prop):
            term = (
                f"(Coq.Init.Logic.proj1 (Z.eqb_neq ({ne[1]}) ({ne[2]})) "
                "Coq.Init.Logic.eq_refl)"
            )
        else:
            # Kernel conversion must verify the entire equality, including any
            # imported functions. No text-based evaluation or fresh axioms.
            term = "Coq.Init.Logic.eq_refl"
        terms.append(term)
    terms.append("(Coq.Init.Logic.proj2 tespec_h)")
    conjunction = terms[0]
    for term in terms[1:]:
        conjunction = f"(Coq.Init.Logic.conj {conjunction} {term})"
    return "(fun " + " ".join(names) + " tespec_m tespec_h => " + conjunction + ")"


def _arm_term(body, depth=0):
    require(len(body) <= 65536 and depth <= 8, "arm_budget")
    text = unparen(body)
    branches = split_operator(text, r"\/")
    if branches:
        for direction, branch in zip(("or_introl", "or_intror"), branches):
            term = _arm_term(branch, depth + 1)
            if term:
                return f"(Coq.Init.Logic.{direction} {term})"
        return None
    return _pure_term(text)


def _remaining(deadline):
    seconds = deadline - time.monotonic()
    require(seconds > 0, "original_proof_timeout")
    return seconds


def _decision_compiler(deadline, cwd, env):
    """Pin discovery of the QCP compiler for one paired execution.

    Only the switch lookup and version query are amortized. Hash the actual
    executable before each use. The post-compilation audit remains mandatory.
    """
    branch = paired_entry.active_pair()
    if branch is None or env is None:
        return _discover_compiler(deadline, cwd, env)
    pair = branch[0]
    key = hashlib.sha256(repr(sorted(env.items())).encode()).digest()
    require(pair.compiler_lock.acquire(timeout=_remaining(deadline)), "original_proof_timeout")
    try:
        if pair.compiler is None:
            compiler = _discover_compiler(deadline, cwd, env)
            _remaining(deadline)
            pair.compiler = key, compiler.copy()
            return compiler
        original_key, compiler = pair.compiler
    finally:
        pair.compiler_lock.release()
    if key != original_key:
        return _discover_compiler(deadline, cwd, env)
    require(digest(Path(compiler["path"])) == compiler["sha256"], "qcp_compiler_changed")
    _remaining(deadline)
    return compiler.copy()


def _discover_compiler(deadline, cwd, env):
    """Use the same QCP Coq switch as independent certificate checking."""

    def query(command):
        return subprocess.run(
            command,
            cwd=cwd,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=_remaining(deadline),
        ).stdout.strip()

    opam = shutil.which("opam")
    if opam:
        bindir = query([opam, "var", "--switch=qcp-8.20", "bin"])
        compiler = Path(bindir, "coqc")
    else:
        compiler = Path(shutil.which("coqc") or "")
    require(compiler.is_file() and compiler.is_absolute(), "missing_qcp_compiler")
    # A mismatched user compiler may still be used by legacy routes. Its stdout
    # is never taken as a proof audit by this route.
    override = os.environ.get("COQC")
    if override:
        path = shutil.which(override)
        require(path and Path(path).samefile(compiler), "different_qcp_compiler")
    version = query([str(compiler), "--version"])
    require(
        re.match(r"The Coq Proof Assistant, version 8\.20\.1(?:\s|$)", version),
        "unsupported_qcp_compiler",
    )
    return {"path": str(compiler), "version": version, "sha256": digest(compiler)}


def _fixed_load_paths(source):
    # Share only a successful syntactic scan. Check the compiler, load paths,
    # source hashes and resolved imports on every use, including object hits.
    if len(source) <= 128 * 1024:
        return _library_paths(source)
    if len(source) <= 2 * 1024**2:
        return _goal_paths(source)
    return _scan_load_paths(source)


def _scan_load_paths(source):
    # The proof and every domain dependency share the manifest's logical paths.
    require(
        not re.search(
            r"\b(?:Load\b|(?:Add|Remove)\s+(?:Rec\s+)?(?:LoadPath|ML\s+Path)"
            r"|Declare\s+ML\s+Module|Unset\s+(?:Guard|Positivity|Universe)\s+Checking)\b",
            _coq_dependency_code(source),
        ),
        "modified_checker_environment",
    )


_library_paths = lru_cache(maxsize=32)(_scan_load_paths)
_goal_paths = lru_cache(maxsize=2)(_scan_load_paths)


_GROUND_MODULES = ("GroundIntervals", "GroundRelations", "OutputWitnesses")


def _ground_support(suffix):
    """The prover may request a prefix of the closed ground decision library.

    The files are proof dependencies, never candidates for resolving a missing
    declaration dependency. Each module extends the preceding one.
    """
    imports = set(_coq_required_modules(suffix))
    count = max((i for i, mod in enumerate(_GROUND_MODULES, 1) if mod in imports), default=0)
    directory = Path(__file__).resolve().parents[1] / "runtime" / "tespec"
    support = {}
    requested = _GROUND_MODULES[:count]
    if "ObservedWords" in imports:
        requested += ("ObservedWords",)
    for name in requested:
        data = (directory / f"{name}.v").read_bytes()
        _fixed_load_paths(data.decode())
        support[name] = data
    return support


def _compile_original(
    manifest,
    receipt,
    raw,
    suffix,
    deadline,
    *,
    compiler_evidence=None,
    dependency_output=None,
    namespace_probe=False,
    goal_module=None,
    budget=None,
    request=None,
):
    """Compile the frozen goal and proof suffix in its original logical namespace."""
    started = time.monotonic()
    source_name = Path(manifest["files"]["goal"]).name
    require(re.fullmatch(ID + r"\.v", source_name), "invalid_goal_module")
    if deadline is None:
        raise Unsupported("missing_proof_deadline")
    inspection = isinstance(request, paired_entry.Inspection)
    if inspection:
        require(receipt is None and goal_module is None and not namespace_probe
                and dependency_output is None and suffix == request.program()
                and hashlib.sha256(raw).hexdigest() == manifest["immutable_sha256"]["goal"],
                "invalid_inspection")
    qcip = Path(manifest["qcip_root"]).resolve()
    _fixed_load_paths(raw.decode())
    pending = {}
    for dep in [*manifest["coq_dependencies"], *manifest["generated_coq_dependencies"]]:
        name = dep["module"]
        require(
            re.fullmatch(QUALIFIED, name)
            and name not in pending
            and name + ".v" != source_name,
            "ambiguous_local_module",
        )
        check_dependency_namespace(name, qcip / "SeparationLogic")
        data = frozen_bytes(dep["staged"], dep["sha256"])
        _fixed_load_paths(data.decode())
        if name == "input_def" and receipt:
            version = receipt["generated"][name]
            require(
                receipt["goal_sha256"] == manifest["immutable_sha256"]["goal"]
                and version["original"] == dep["sha256"],
                "wrong_alignment_context",
            )
            if version["compiled_source"] != version["original"]:
                data = alignment_proof_source(
                    data.decode(), manifest["target_layout"]
                ).encode()
                require(
                    hashlib.sha256(data).hexdigest() == version["compiled_source"],
                    "wrong_alignment_proof",
                )
        pending[name] = data

    projection = None
    if goal_module is not None and budget is not None and not receipt:
        from .goal_module import project

        if set(goal_module.roots) <= set(budget.roots):
            projection = project(raw, budget.roots, pending.values())

    def check_runtime():
        prelude = _check_runtime_prelude(qcip)
        sources = {}
        seen = set()
        for dep in manifest["runtime_dependencies"]:
            name = dep["module"]
            require(re.fullmatch(QUALIFIED, name) and name not in seen, "ambiguous_runtime_module")
            seen.add(name)
            _remaining(deadline)
            source = _runtime_coq_module(name, qcip)
            require(
                source is not None
                and source == Path(dep["source"]).resolve(),
                "wrong_runtime_dependency_path",
            )
            data = frozen_bytes(dep["source"], dep["sha256"])
            if dep["compiled"] is None:
                # Some QCP libraries ship as source only. Compile their exact
                # bytes under the manifest name, with the same import audit and
                # deadline as staged libraries. Never replace a pinned object.
                require(dep["compiled_sha256"] is None
                        and name not in PRELUDE and not source.with_suffix(".vo").exists(),
                        "missing_runtime_object")
                _fixed_load_paths(data.decode())
                sources[name] = data
                continue
            require(source.with_suffix(".vo") == Path(dep["compiled"]).resolve(),
                    "wrong_runtime_dependency_path")
            frozen_bytes(dep["compiled"], dep["compiled_sha256"])

        return prelude, sources

    prelude, runtime_sources = check_runtime()
    require(not pending.keys() & runtime_sources.keys(), "ambiguous_runtime_module")
    pending.update(runtime_sources)
    trusted_modules = set(pending) | {
        dep["module"] for dep in manifest["runtime_dependencies"]
    }
    with TemporaryDirectory(prefix="tespec-auto-original-") as tmp:
        wd = Path(tmp)
        # Prevent implicit Coq path overrides from changing the interpretation
        # of the same source on this machine.
        env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in {"COQPATH", "ROCQPATH", "COQLIB", "COQCORELIB", "ROCQCORELIB"}
        }
        identity = _decision_compiler(deadline, wd, env)
        compiler = [identity["path"]]
        args = [
            *compiler,
            "-q",
            *_coq_load_path_args(qcip / "SeparationLogic", wd),
        ]

        def compile_source(name, data, *, load_path=(), support_imports=None):
            path = wd / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            seconds = _remaining(deadline)
            result = subprocess.run(
                [*args, *load_path, str(path)],
                cwd=wd,
                env=env,
                capture_output=True,
                timeout=seconds,
                check=True,
            )
            require(path.with_suffix(".vo").is_file(), "missing_checked_object")
            # coqc records the resolved logical libraries in the .glob.
            # Reject implicit third-party libraries absent from the manifest,
            # including ones made available by a system-wide user-contrib.
            resolved = re.findall(
                r"(?m)^R\d+:\d+ (\S+) <> <> lib$",
                path.with_suffix(".glob").read_text(),
            )
            for module in set(resolved):
                # Shared proof tools must depend only on Coq and their
                # checked predecessors, never on this goal's namespace.
                if module.startswith("Coq."):
                    continue
                if support_imports is not None:
                    require(module in support_imports, "undeclared_proof_library")
                else:
                    require(module in trusted_modules or module in PRELUDE,
                            "undeclared_compiled_library")
            return result.stdout

        def build_dependencies():
            # -Q <workdir> "" only supports fully qualified imports. Preserve
            # relative sibling imports from recursively mapped runtime libraries,
            # while keeping task modules outside those recursive load paths.
            prerequisites = {}
            load_paths = {}
            for name, data in pending.items():
                imports = set(_coq_required_modules(data.decode()))
                if name in runtime_sources:
                    for module in list(imports):
                        sibling = _runtime_sibling(name, module, qcip)
                        if sibling in runtime_sources:
                            imports.add(sibling)
                            prefix = name.rpartition(".")[0]
                            directory = wd.joinpath(*prefix.split("."))
                            load_paths[name] = ("-R", str(directory), prefix)
                prerequisites[name] = imports & pending.keys()

            def compile_dependency(name, allowed):
                compile_source(
                    Path(*name.split(".")).with_suffix(".v"), pending[name],
                    load_path=load_paths.get(name, ()), support_imports=allowed,
                )

            # An ordered prefix sees only the already compiled objects, the
            # fixed runtime and Coq. Share it across different final closures.
            # Concurrent runtime builds have no such deterministic frontier.
            if cache and not runtime_sources and len(pending) > 1:
                base = coq_objects.dependency_key(
                    qcip, prelude, context, {}, (), manifest["runtime_dependencies"]
                )
                built = []
                while len(pending) > 1:
                    name = next((n for n in pending if not prerequisites[n] & pending.keys()), None)
                    require(name is not None, "cyclic_original_dependencies")
                    path = Path(*name.split(".")).with_suffix(".vo")
                    source = hashlib.sha256(pending[name]).digest()
                    key = ("dependency_prefix", base, tuple(built), name, source)
                    with coq_objects.checked_build(key, wd, [path], deadline) as found:
                        if not found:
                            # The current namespace also names future modules.
                            # They cannot authorize imports in a shared prefix.
                            compile_source(
                                path.with_suffix(".v"), pending[name],
                                support_imports=(trusted_modules - pending.keys()) | PRELUDE,
                            )
                            audit_build()
                    built.append((name, source, digest(wd / path)))
                    del pending[name]

            def build(names, allowed=None):
                todo = dict.fromkeys(names)
                workers = 3 if runtime_sources else 1
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    running = {}
                    while todo:
                        for name in todo:
                            if len(running) == workers:
                                break
                            if name in running.values() or prerequisites[name] & todo.keys():
                                continue
                            running[pool.submit(compile_dependency, name, allowed)] = name
                        require(running, "cyclic_original_dependencies")
                        completed, _ = wait(running, return_when=FIRST_COMPLETED)
                        for future in completed:
                            future.result()
                            del todo[running.pop(future)]

            # Use precisely the closure key for a job with no local modules.
            # No local object exists at this point. The compiler's resolved
            # imports must also stay within that smaller namespace.
            if cache and coq_objects.runtime_prefix(prerequisites, runtime_sources):
                prefix = coq_objects.dependency_key(
                    qcip, prelude, context, runtime_sources, runtime_sources,
                    manifest["runtime_dependencies"],
                )
                libs = [Path(*n.split(".")).with_suffix(".vo") for n in runtime_sources]
                with coq_objects.checked_build(prefix, wd, libs, deadline) as found:
                    if not found:
                        build(runtime_sources, PRELUDE | {d["module"] for d in manifest["runtime_dependencies"]})
                        audit_build()
                if compiler_evidence is not None:
                    compiler_evidence["runtime_prefix_hit"] = found
                for name in runtime_sources:
                    del pending[name]
            build(pending)

        reuse = coq_objects.enabled.get()
        cache = reuse and bool(pending)
        if reuse:
            # The compiler sees a scrubbed environment. Keep its fingerprint
            # in process memory only, including the logical runtime mapping.
            flags = tuple("$work" if a == str(wd) else a for a in args)
            fingerprint = hashlib.sha256(repr((sorted(env.items()), flags)).encode())
            context = dict(identity, environment_sha256=fingerprint.digest())
            closure = coq_objects.dependency_key(
                qcip, prelude, context, pending, runtime_sources,
                manifest["runtime_dependencies"],
            )
        paths = [Path(*name.split(".")).with_suffix(".vo") for name in pending]

        def audit_build():
            require(digest(Path(identity["path"])) == identity["sha256"], "qcp_compiler_changed")
            require(check_runtime() == (prelude, runtime_sources), "runtime_dependency_changed")
            _remaining(deadline)

        with coq_objects.checked_build(closure if cache else None, wd, paths, deadline) as hit:
            if pending and not hit:
                build_dependencies()
                if cache:
                    audit_build()
        if goal_module is not None:
            from .goal_module import WRAPPER

            require(not namespace_probe and dependency_output is None
                    and goal_module.name == source_name[:-2]
                    and not {goal_module.name, WRAPPER} & trusted_modules,
                    "ambiguous_goal_module")
            # An ordered projection can only serve its own original file and
            # selected closure. It contains no proofs or proof tools.
            obj = Path(source_name).with_suffix(".vo")
            key = None
            declarations = projection.data if projection else raw
            if reuse:
                key = ("declarations", closure, source_name, hashlib.sha256(raw).digest(),
                       hashlib.sha256(declarations).digest() if projection else None)
            with coq_objects.checked_build(key, wd, [obj], deadline) as reused:
                if not reused:
                    compile_source(source_name, declarations)
                    if projection:
                        projection.audit(goal_module.name, (wd / obj.with_suffix(".glob")).read_text())
                    audit_build()
            trusted_modules.add(goal_module.name)
            if reuse and budget is not None:
                finished = time.monotonic()
                require(finished < deadline, "original_proof_timeout")
                deadline += budget.share(finished - started)
        # Stage proof tools only after compiling the frozen dependencies.
        # Preserve the original namespace and audit every resolved import.
        support = _ground_support(suffix)
        if support:
            require(
                not support.keys() & trusted_modules
                and source_name[:-2] not in support
                and not support.keys() & set(_coq_required_modules(raw.decode())),
                "ambiguous_proof_dependency",
            )
            # Store each object under the digest of its entire prefix.
            # Extending a proof library never recompiles an unchanged prefix.
            prefix = {}
            for name, data in support.items():
                path = Path(f"{name}.vo")
                key = None
                if reuse:
                    key = ("tespec.proofs", name, coq_objects.dependency_key(
                        qcip, prelude, context, {**prefix, name: data}, {}, (),
                    ))
                with coq_objects.checked_build(key, wd, [path], deadline) as found:
                    if not found:
                        compile_source(f"{name}.v", data,
                                       support_imports=prefix)
                        if reuse:
                            audit_build()
                prefix[name] = data
                paths.append(path)
            trusted_modules.update(support)
            if compiler_evidence is not None:
                compiler_evidence["proof_dependencies"] = {
                    mod: hashlib.sha256(data).hexdigest() for mod, data in support.items()
                }
        # Loading this object *after* the proof leaves the proof's imports and
        # scopes intact. Coq rejects any inconsistent, previously loaded version
        # of one of its core libraries, including in older generated goal headers.
        suffix += f"\nRequire {_RUNTIME_PRELUDE}.\n"
        # Only the two synthetic declaration probes have no goal, proof,
        # receipt or caller-visible output. A paired request may share
        # the other arm's exact coqc invocation within this job.
        program = raw + suffix.encode()
        references = None
        if namespace_probe and reuse:
            require(
                receipt is None and compiler_evidence is None and not support
                and "immutable_sha256" not in manifest
                and all(
                    re.fullmatch(
                        rf"(?:From {QUALIFIED} )?(?:Require(?: Import)? |Import |Check @)"
                        rf"{QUALIFIED}(?: {QUALIFIED})*\.", line,
                    )
                    for line in program.decode().splitlines() if line
                ),
                "invalid_namespace_probe",
            )
            key = ("namespace", closure, source_name, hashlib.sha256(program).digest())
            with coq_objects.checked_build(key, wd, (), deadline) as found:
                if not found:
                    compile_source(source_name, program)
                    audit_build()
            log = b""
        elif goal_module is not None:
            wrapper = goal_module.wrapper(suffix)
            log = compile_source(WRAPPER + ".v", wrapper)
            goal_module.audit(wrapper, (wd / (WRAPPER + ".glob")).read_text())
            if compiler_evidence is not None:
                compiler_evidence["declarations"] = {
                    "module": goal_module.name,
                    "object_sha256": digest(wd / obj),
                    "wrapper_sha256": hashlib.sha256(wrapper).hexdigest(),
                    "reused": reused,
                }
                if projection:
                    compiler_evidence["declarations"]["projection"] = projection.evidence()
        elif (reuse and compiler_evidence is not None and dependency_output is None
              and (branch := paired_entry.current(request))):
            from .auto_decide import _verified_assumptions
            from .layout import target_layout_digest

            group, arm = branch
            label = {
                type(None): "paired_entry",
                paired_entry.Original: "paired_original",
                paired_entry.Projection: "paired_projection",
                paired_entry.Inspection: "paired_inspection",
            }[type(request)]
            # Both stages have checked the immutable manifest and prepared
            # their own objects. Pin the goal/suffix boundary as well as the
            # assembled bytes: only source references count for name lookup.
            key = (
                label, request,
                closure, source_name, target_layout_digest(manifest["target_layout"]),
                len(raw), hashlib.sha256(program).digest(),
                tuple(sorted((name, hashlib.sha256(data).digest()) for name, data in support.items())),
                tuple(sorted((path, digest(wd / path)) for path in paths)),
            )

            def compile_checked():
                try:
                    output = compile_source(source_name, program)
                except subprocess.CalledProcessError as error:
                    if not isinstance(request, paired_entry.Projection):
                        raise
                    refusal = request.refusal(error, wd / source_name, program, len(raw))
                    if refusal is None:
                        raise
                    audit_build()
                    return refusal
                refs = (wd / source_name).with_suffix(".glob").read_text() if support else None
                if request is None:
                    _verified_assumptions(output.decode(), 1)
                elif isinstance(request, paired_entry.Original):
                    _verified_assumptions(
                        output.decode(), len(request.roots), sizes=dict(request.sizes)
                    )
                elif inspection:
                    # Only the transcript is shared. Each arm checks the policy
                    # and proves any proposed specialization on its own VC.
                    from .retry_policy import _outside

                    if request.root and not _outside(output.decode()):
                        _verified_assumptions(output.decode(), 1)
                else:
                    # These goals end in Abort. Only share complete quotation
                    # transcripts, never a decision or a solver expression.
                    count = sum(map(len, request.groups))
                    expected = [(tag, str(i)) for i in range(count) for tag in ("ROOT", "END")]
                    tags = re.findall(r"(?m)^(ROOT|END)_(\d+)$", output.decode())
                    require(tags == expected, "ambiguous_root")
                audit_build()
                return output, refs

            result, owner = group.prove(arm, key, deadline, compile_checked)
            if isinstance(result, paired_entry.Refusal):
                if owner != arm:
                    audit_build()
                raise paired_entry.Unquotable(result)
            log, references = result
            compiler_evidence[label] = {
                "owner": owner, "shared": owner != arm,
                "request_sha256": hashlib.sha256(repr(key).encode()).hexdigest(),
            }
            if request is not None:
                compiler_evidence[label].update(
                    program_sha256=hashlib.sha256(program).hexdigest(),
                    log_sha256=hashlib.sha256(log).hexdigest(),
                    compiler_sha256=identity["sha256"],
                )
        else:
            log = compile_source(source_name, program)
        if compiler_evidence is not None and support and goal_module is None:
            # Inspect references inside the original VC only. A proof tactic
            # using another module cannot resolve a name in the declaration.
            if references is None:
                references = (wd / source_name).with_suffix(".glob").read_text()
            refs = {}
            for pos, module, name in re.findall(
                r"(?m)^R(\d+):\d+ (\S+) <> (\S+) (?:def|prf|ind|constr)$",
                references,
            ):
                if int(pos) < len(raw) and module in trusted_modules:
                    refs.setdefault(name, set()).add(module)
            compiler_evidence["resolved_symbols"] = {
                name: sorted(modules) for name, modules in refs.items()
            }
        if dependency_output is not None:
            require(cache, "unchecked_dependency_output")
            for path in paths:
                (dependency_output / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(wd / path, dependency_output / path)
    require(check_runtime() == (prelude, runtime_sources), "runtime_dependency_changed")
    require(
        digest(Path(identity["path"])) == identity["sha256"], "qcp_compiler_changed"
    )
    _remaining(deadline)
    if compiler_evidence is not None:
        compiler_evidence.update(identity)
        compiler_evidence["dependency_cache_hit"] = bool(cache and hit)
        compiler_evidence["qcp_prelude_object_sha256"] = prelude
        if runtime_sources:
            compiler_evidence["compiled_runtime_sources"] = {
                name: hashlib.sha256(data).hexdigest() for name, data in runtime_sources.items()
            }
    return log.decode()
