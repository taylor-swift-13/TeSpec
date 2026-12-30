"""Prepare an ordinary teSpec job whose selected Coq imports use the C target layout."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import coq_objects
from .core import (
    _COQ_LOGICAL_NAME,
    _COQ_REQUIRE_RE,
    _QUOTED_INCLUDE_RE,
    JobError,
    _coq_dependency_code,
    _coq_load_path_args,
    _coq_required_modules,
    _default_coqc_command,
    _find_function_spec,
    _job_bind_cases,
    _parse_qcp_config,
    _relocate_strategy_includes,
    _require_object,
    _resolve,
    _sha256,
    _stage_source_coq_dependencies,
    _subprocess_text,
    qcp_annotations,
    read_source_text,
    source_with_local_includes,
)
from .errors import FieldLayoutMismatch
from .layout import generate_layout_source, target_layout_digest
from .layout_guards import candidates, check_guard_header, prepare_guards
from .layout_libraries import elaborate_library
from .preflight import export_program_preflight


def rewrite_imports(source, names, *, coq=False):
    """Change exact module tokens in Require commands, including From imports."""
    if coq:
        # Scan masked text, apply spans to the original to preserve all other bytes.
        pattern = _COQ_REQUIRE_RE
        scanned = _coq_dependency_code(source)
    else:
        pattern = re.compile(
            rf"(?P<open>/\*@\s*Import\s+Coq\s+)(?:From\s+(?P<prefix>{_COQ_LOGICAL_NAME})\s+)?"
            rf"Require\s+(?P<mode>(?:Import|Export)\s+)?"
            rf"(?P<modules>{_COQ_LOGICAL_NAME}(?:\s+{_COQ_LOGICAL_NAME})*)\s*\*/"
        )
        matches = (
            pattern.fullmatch(source, token.start(), token.end())
            for token in qcp_annotations(source)
        )
    chunks, pos = [], 0
    for m in pattern.finditer(scanned) if coq else matches:
        if m is None:
            continue
        modules = [
            (m["prefix"] + "." if m["prefix"] else "") + n for n in m["modules"].split()
        ]
        if not any(k in names for k in modules):
            continue
        renamed = " ".join(names.get(n, n) for n in modules)
        if coq:
            mode = re.search(r"\bRequire\s+(?:(Import|Export)\s+)?", m[0]).group(1)
            replacement = "Require " + (mode + " " if mode else "") + renamed + "."
        else:
            replacement = m["open"] + "Require " + (m["mode"] or "") + renamed + " */"
        chunks.extend([source[pos : m.start()], replacement])
        pos = m.end()
    return "".join([*chunks, source[pos:]])


def reject_old_qualifiers(source, names):
    # Coq allows shortened module qualifiers. A reference that still names an
    # old module could resolve through a transitive import of the original.
    qualifiers = {
        ".".join(parts[index:])
        for name in names
        for parts in [name.split(".")]
        for index in range(len(parts))
    }
    alternatives = "|".join(re.escape(name) for name in sorted(qualifiers))
    if re.search(
        rf"(?<![\w.'])(?:{alternatives})\.[^\W\d]",
        _coq_dependency_code(source),
    ):
        raise FieldLayoutMismatch(
            "qualified reference to an original field layout module"
        )


def stage_frontend(source, roots, output, names):
    """Copy the include chain leading to a changed annotation; reuse other headers."""
    source = source.resolve()
    files, includes, changed = {}, {}, {source}
    pending = [source]
    while pending:
        path = pending.pop()
        if path in files:
            continue
        if len(files) >= 512:
            raise JobError("layout job exceeds the frontend include limit")
        original = read_source_text(path)
        files[path] = rewrite_imports(original, names)
        if files[path] != original:
            changed.add(path)
        includes[path] = {}
        for match in _QUOTED_INCLUDE_RE.finditer(original):
            relative = Path(match["path"])
            target = next(
                (
                    d / relative
                    for d in (path.parent, *roots)
                    if (d / relative).is_file()
                ),
                None,
            )
            if target:
                includes[path][match["path"]] = target.resolve()
                pending.append(target.resolve())

    # Propagate changes to includers, including cycles with header guards.
    while True:
        parents = {
            p for p, edges in includes.items() if changed.intersection(edges.values())
        }
        if parents <= changed:
            break
        changed.update(parents)
    locations = {
        p: output / hashlib.sha256(str(p).encode()).hexdigest()[:20] / p.name
        for p in changed
    }
    for path, dest in locations.items():

        def include(m, path=path):
            target = includes[path].get(m["path"])
            if target is None:
                return m[0]
            return (
                m[0][: m.start("path") - m.start()]
                + str(locations.get(target, target))
                + '"'
            )

        text = _QUOTED_INCLUDE_RE.sub(include, files[path])
        if re.search(
            r"\b(?:__FILE__|__BASE_FILE__|__FILE_NAME__)\b|^\s*#\s*include_next\b",
            text,
            re.MULTILINE,
        ):
            raise JobError(
                "layout staging cannot preserve a path-sensitive source: " + str(path)
            )
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(_relocate_strategy_includes(text, path))
    return locations[source]


def _compile_auto_libraries(depdir, build, runtime, modules, other_runtime):
    """Use the original-goal compiler to check and reuse the layout libraries.

    Discover the runtime closure *after* rebinding, as for the actual VC.
    A renamed source may import modules hidden by an installed object before
    rebinding. Only the objects audited by the strict compiler can be reused.
    """
    from .auto_original_arm import _compile_original
    from .heap_encoding import Unsupported

    # Include the other imports of this translation unit in the audit.
    # They may introduce further source-only dependencies under -R.
    header = "Require " + " ".join([*modules, *other_runtime]) + "."
    source = depdir.parent.parent / "TeSpecLayoutCheck.c"
    runtime_deps = []
    with tempfile.TemporaryDirectory(prefix="tespec-layout-imports-") as tmp:
        deps = _stage_source_coq_dependencies(
            source, source, runtime.parent, Path(tmp),
            "/*@ Import Coq " + header[:-1] + " */", runtime_deps
        )
        if {d["module"]: d["sha256"] for d in deps} != {
            name: _sha256(depdir / Path(*name.split(".")).with_suffix(".v"))
            for name in modules
        }:
            raise JobError("changed layout import closure")
        manifest = {
            "qcip_root": str(runtime.parent),
            "files": {"goal": "TeSpecLayoutCheck.v"},
            "coq_dependencies": deps,
            "runtime_dependencies": runtime_deps,
            "generated_coq_dependencies": [],
        }
        try:
            _compile_original(
                manifest, None, header.encode(), "\n", time.monotonic() + 120,
                dependency_output=build, namespace_probe=True,
            )
        except subprocess.CalledProcessError as error:
            message = _subprocess_text(error.stderr)
            raise JobError("layout library compilation failed: " + message[-1800:]) from error
        except (Unsupported, OSError):
            # Standalone layout preparation also supports other installations.
            # Their objects never enter the audited dependency cache.
            return False
        except subprocess.TimeoutExpired as error:
            raise JobError("layout library compilation timed out") from error
    return True


def _definition_closure(sources, roots, *, selected=None):
    """Slice simple declaration libraries, following references across imports.

    Only ordinary definitions and opaque lemmas are eligible. No proof is
    turned into an assumption. Missing names fail during elaboration.
    """
    declarations = {}
    units = {}
    for name, text in sources.items():
        code = _coq_dependency_code(text)
        end = 0
        entries = []
        in_proof = False
        for stop in re.finditer(r"\.(?=\s|$)", code):
            raw = text[end : stop.end()]
            command = " ".join(code[end : stop.start()].split())
            end = stop.end()
            if in_proof:
                if command == "Qed":
                    in_proof = False
                elif re.search(
                    r"\b(?:Admit|Admitted|Abort|Defined|Require|Import|Export|Notation|Module|Scope|Set|Unset|Definition|Axiom|Parameter|Section|Instance|Ltac|Hint|Arguments|Fixpoint|Theorem|Lemma)\b",
                    command,
                ):
                    raise JobError("unsupported library proof context")
                continue
            if re.match(r"^(?:Lemma|Theorem|Corollary|Fact)\s+", command):
                if ":=" in command:
                    raise JobError("unsupported inline proof")
                in_proof = True
                continue
            match = re.match(r"^(?:Definition|Fixpoint)\s+([A-Za-z_][\w']*)\b", command)
            if match and ":=" in command:
                key = match[1]
                if key in declarations:
                    raise JobError("ambiguous definition in dependency closure")
                declarations[key] = set(re.findall(r"[A-Za-z_][\w']*", command))
                entries.append((key, raw))
            elif re.fullmatch(
                r"(?:(?:From [\w.]+ )?Require (?:Import |Export )?|Import |Local Open Scope )[\w. ]+",
                command,
            ):
                entries.append((None, raw))
            else:
                raise JobError("unsupported library declaration context")
        if in_proof or code[end:].strip():
            raise JobError("incomplete library declaration")
        units[name] = entries
    needed = set(re.findall(r"[A-Za-z_][\w']*", roots)) & declarations.keys()
    if selected is not None:
        active = set(re.findall(r"[A-Za-z_][\w']*", selected))
        if not needed & active:
            raise JobError("selected specification does not use these definitions")
    if not needed:
        raise JobError("no visible definition to project")
    pending = list(needed)
    while pending:
        new = (declarations[pending.pop()] & declarations.keys()) - needed
        needed.update(new)
        pending.extend(new)
    return {
        name: "".join(raw for key, raw in entries if key is None or key in needed)
        + "\n"
        for name, entries in units.items()
    }


def _prepare_libraries(
    inventory, modules, layout, depdir, build, runtime, compiler, *, requested=None
):
    # A source bundle may contain a layout emitted for a different compiler
    # revision. Rebuild its generated module, keeping the notation semantics.
    prebound = "GeneratedLayout" in inventory
    if prebound:
        canonical = Path(__file__).resolve().parents[1] / "runtime/tespec/LayoutAddress.v"
        if inventory.get("LayoutAddress", {}).get("sha256") != _sha256(canonical):
            raise JobError("different layout address semantics")
        inventory = {n: d for n, d in inventory.items()
                     if n not in {"GeneratedLayout", "LayoutAddress"}}
    sources = {}
    imports = {}
    for name, dep in inventory.items():
        raw = Path(dep["source"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != dep["sha256"]:
            raise JobError("Coq source changed during preparation: " + name)
        sources[name] = raw.decode("utf-8")
        imports[name] = set(_coq_required_modules(sources[name]))
    affected = set(modules)
    while True:
        users = {name for name, required in imports.items() if affected & required}
        if users <= affected:
            break
        affected.update(users)
    if requested is not None:
        if any("compiled" not in inventory[name] for name in affected):
            raise JobError("definition closure requires runtime libraries")
        projected = _definition_closure(
            {name: sources[name] for name in affected}, **requested
        )
        sources.update(projected)
    names = {
        name: "TeSpecLayout_"
        + hashlib.sha256(
            (
                name
                + ":"
                + inventory[name]["sha256"]
                + ":"
                + target_layout_digest(layout)
                + (
                    ":" + hashlib.sha256(sources[name].encode()).hexdigest()
                    if requested is not None
                    else ""
                )
            ).encode()
        ).hexdigest()[:24]
        for name in affected
    }
    depdir.mkdir(parents=True)
    records = []
    (depdir / "GeneratedLayout.v").write_text(generate_layout_source(layout))
    shutil.copyfile(
        Path(__file__).resolve().parents[1] / "runtime/tespec/LayoutAddress.v",
        depdir / "LayoutAddress.v",
    )
    pending = {}
    for name, dep in inventory.items():
        text = sources[name]
        if name in names:
            text = rewrite_imports(text, names, coq=True)
            reject_old_qualifiers(text, names)
            if name in modules:
                rules = set(
                    re.findall(
                        r"(?m)^\s*Import\s+(naive_C_Rules(?:64)?)\s*\.",
                        _coq_dependency_code(text),
                    )
                )
                if rules - {layout.get("memory_rules")}:
                    raise JobError(
                        "predicate library and target use different memory rules: "
                        + name
                    )
                if not (prebound and "GeneratedLayout" in imports[name]):
                    text = elaborate_library(text, check_address_aliases=True)
        elif "staged" not in dep:
            continue
        module = names.get(name, name)
        dest = depdir / Path(*module.split(".")).with_suffix(".v")
        if dest.exists():
            raise JobError("layout dependency name collision: " + module)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)
        pending[module] = dest
        records.append(
            {
                "module": name,
                "active_module": module,
                "source_sha256": dep["sha256"],
                "active_sha256": _sha256(dest),
                **(
                    {"definition_closure": True}
                    if requested is not None and name in affected
                    else {}
                ),
            }
        )
    # Compile every retained declaration. Full modules include auxiliary lemmas.
    # Keep build products private and publish only source and the receipt.
    shutil.copytree(depdir, build)
    args = _coq_load_path_args(runtime, build)
    order = ["LayoutAddress", "GeneratedLayout"]
    while pending:
        ready = [
            n
            for n, p in pending.items()
            if not set(_coq_required_modules(p.read_text())) & pending.keys()
        ]
        if not ready:
            raise JobError("cyclic layout library dependency")
        for n in ready:
            order.append(n)
            del pending[n]
    other_runtime = [
        n for n, dep in inventory.items() if n not in names and "compiled" in dep
    ]
    if not (
        coq_objects.enabled.get() and compiler == auto_compiler()
        and _compile_auto_libraries(depdir, build, runtime, order, other_runtime)
    ):
        for name in order:
            unit = Path(*name.split(".")).with_suffix(".v")
            result = subprocess.run(
                [*compiler, "-q", *args, str(build / unit)],
                cwd=build,
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
            if result.returncode:
                raise JobError(
                    f"layout library compilation failed for {unit.stem}: " + result.stderr[-1800:]
                )

    from .opaque_imports import compiled_interface

    interfaces = {}
    for item in records:
        module = item["active_module"]
        if module != item["module"]:
            continue
        interface = compiled_interface(
            module, sources[module], build, [*compiler, "-q", *args]
        )
        if interface:
            interfaces[module] = interface
    return names, records, order, interfaces


def _uses_field_addresses(source):
    """Select field notation in declarations, excluding comments, strings and proofs."""
    code = _coq_dependency_code(source)
    bound = False
    for command in re.split(r"\.(?=\s|$)", code):
        if command.strip() == "Import GeneratedLayout.AddressNotations":
            bound = True
        if (
            not bound
            and re.match(r"\s*(?:(?:Local|Global|Program)\s+)*(?:Definition|Fixpoint)\s+", command)
            and re.search(r"&\s*\([^;]*?(?:->ₛ|\.ₛ)", command, re.DOTALL)
        ):
            return True
    return False


def auto_layout_modules(job_path):
    job_path = Path(job_path).resolve()
    job = _require_object(json.loads(job_path.read_text()), "job")
    if "field_layout_context" in job:
        return []
    base = job_path.parent
    source = _resolve(base, job.get("source"), "source")
    config = _parse_qcp_config(job, base, source.parent)
    text = read_source_text(source)
    if job.get("spec_file"):
        from .core import attach_spec_to_source
        text = attach_spec_to_source(text, read_source_text(_resolve(base, job["spec_file"], "spec_file")), job["function"])
    text = source_with_local_includes(source, config.include_dirs, primary_source=text)
    runtime = []
    with tempfile.TemporaryDirectory(prefix="tespec-layout-discovery-") as tmp:
        staged = _stage_source_coq_dependencies(source, source, config.qcip_root, Path(tmp), text, runtime,
                                                include_dirs=config.include_dirs)
        return sorted({d["module"] for d in [*staged, *runtime]
                       if _uses_field_addresses(Path(d["source"]).read_text())
                       or "GeneratedLayout" in _coq_required_modules(Path(d["source"]).read_text())})


def auto_compiler():
    compiler = os.environ.get("COQC")
    if compiler:
        command = [compiler]
    elif shutil.which("opam"):
        command = ["opam", "exec", "--switch=qcp-8.20", "--", "coqc"]
    else:
        command = _default_coqc_command()
    return command


def prepare_auto_layout(job_path, output, *, project_guards=True):
    job = json.loads(Path(job_path).read_text())
    modules = auto_layout_modules(job_path)
    if not modules:
        return {"status": "prebound" if "field_layout_context" in job else "not_required"}
    if output.exists():
        # Preserve the bound libraries referenced by a previous report on retry.
        output = Path(tempfile.mkdtemp(dir=output.parent, prefix="layout-")) / "bound"
    try:
        receipt = prepare_layout_job(
            job_path,
            modules,
            output,
            coqc_command=auto_compiler(),
            project_guards=project_guards,
        )
    except JobError as error:
        if job.get("spec_file") or not str(error).startswith(
            "layout library compilation failed:"
        ):
            raise
        # Never publish an unchecked lemma or assume the rejected module.
        # Retry only with independently compiled, reachable definitions.
        receipt = prepare_layout_job(
            job_path,
            modules,
            output,
            coqc_command=auto_compiler(),
            project_guards=False,
            _definitions_only=True,
        )
    derived = Path(receipt["job"])
    prepared = json.loads(derived.read_bytes())
    if project_guards and "guard_projection" in prepared["field_layout_context"]:
        prepared["field_layout_context"]["auto_final_guard_check"] = True
        derived.write_text(json.dumps(prepared, indent=2) + "\n")
    return {
        "status": "bound",
        "modules": modules,
        "job": receipt["job"],
        "original_job_sha256": receipt["original_job_sha256"],
        "layout_sha256": receipt["target_layout_sha256"],
        "original_source_sha256": _sha256(
            _resolve(Path(job_path).resolve().parent, job["source"], "source")
        ),
        "libraries": receipt["libraries"],
    }


def prepare_layout_job(
    job_path,
    modules,
    output,
    *,
    coqc_command=None,
    project_guards=True,
    _definitions_only=False,
):
    job_path, output = Path(job_path).resolve(), Path(output).resolve()
    job = _require_object(json.loads(job_path.read_text()), "job")
    cases = _job_bind_cases(job)
    first = cases[0]
    if (
        not modules
        or len(set(modules)) != len(modules)
        or any(not re.fullmatch(_COQ_LOGICAL_NAME, name) for name in modules)
    ):
        raise JobError("select distinct Coq module names")
    if output.exists():
        raise JobError("layout job requires a fresh output directory")
    source = _resolve(job_path.parent, job.get("source"), "source")
    config = _parse_qcp_config(job, job_path.parent, source.parent)
    output.mkdir(parents=True)
    try:
        with tempfile.TemporaryDirectory(prefix="tespec-layout-job-") as tmp:
            base = Path(tmp)
            pre = export_program_preflight(
                job_path, base / "preflight", case_id=first.case_id
            )
            layout = pre["target_layout"]
            inventory = {
                d["module"]: d
                for d in (*pre["coq_dependencies"], *pre["runtime_dependencies"])
            }
            if not set(modules) <= inventory.keys():
                raise JobError(
                    "unresolved selected module: "
                    + ", ".join(sorted(set(modules) - inventory.keys()))
                )
            depdir = output / "dependencies" / "coq"
            compiler = coqc_command or _default_coqc_command()
            names, records, order, interfaces = _prepare_libraries(
                inventory,
                modules,
                layout,
                depdir,
                base / "coq",
                config.qcip_root / "SeparationLogic",
                compiler,
                requested=dict(
                    roots=source_with_local_includes(source, config.include_dirs),
                    selected="\n".join(
                        _find_function_spec(
                            read_source_text(source), job["function"], case.spec
                        ).body
                        for case in cases
                    ),
                )
                if _definitions_only
                else None,
            )

            staged_source = stage_frontend(
                source, config.include_dirs, output / "frontend", names
            )
            new_job = dict(
                job, source=str(staged_source), output_dir=str(output / "run")
            )
            if "spec_file" in job:
                spec = (job_path.parent / job["spec_file"]).resolve()
                new_job["spec_file"] = str(
                    stage_frontend(
                        spec, config.include_dirs, output / "frontend", names
                    )
                )
            new_job["qcp"] = dict(
                job.get("qcp", {}),
                binary=str(config.binary),
                qcip_root=str(config.qcip_root),
                include_dirs=[str(depdir), *map(str, config.include_dirs)],
            )
            new_job["field_layout_context"] = {
                "modules": names,
                "runtime_source_sha256": pre["provenance"]["runtime_source_sha256"],
                "target_layout_sha256": target_layout_digest(layout),
                "dependencies": {
                    n: _sha256(depdir / Path(*n.split(".")).with_suffix(".v"))
                    for n in order
                },
            }
            if interfaces:
                new_job["field_layout_context"]["opaque_imports"] = interfaces
            job_file = output / "job.json"
            proposals = list(
                candidates(
                    source_with_local_includes(staged_source, config.include_dirs),
                    [names[m] for m in modules],
                    base / "coq",
                    layout,
                )
            ) if project_guards else []
            guard_receipt = {"proved": [], "skipped": {}}
            if not project_guards:
                guard_receipt["activation"] = "NOT_REQUESTED"
            if proposals:
                job_file.write_text(json.dumps(new_job))
                active = export_program_preflight(
                    job_file, base / "active-preflight", case_id=first.case_id
                )
                context = new_job["field_layout_context"]
                actual = {d["module"]: d["sha256"] for d in active["coq_dependencies"]}
                if (
                    actual != context["dependencies"]
                    or active["target_layout"] != layout
                    or active["provenance"]["runtime_source_sha256"]
                    != context["runtime_source_sha256"]
                ):
                    raise JobError("prepared projection and execution contexts differ")
                guards, guard_receipt = prepare_guards(
                    proposals, active, base / "coq", output / "guards", compiler,
                    list_lengths={len(v) for c in cases
                                  for v in c.values.values()
                                  if isinstance(v, list) and len(v) <= 16 and all(type(e) == int for e in v)}
                )
                if guards:
                    context["guard_projection"] = guards
                    job_file.write_text(json.dumps(new_job))
                    try:
                        export_program_preflight(
                            job_file, base / "guard-preflight", case_id=first.case_id
                        )
                    except JobError as error:
                        # Some declared definitions are unavailable in the native
                        # frontend. Keep the ordinary prepared job in that case.
                        del context["guard_projection"]
                        guard_receipt["activation"] = "SKIPPED"
                        guard_receipt["reason"] = str(error)
                    else:
                        guard_receipt["activation"] = "CHECKED"
            receipt = {
                "guard_projection": guard_receipt,
                "interpretation": "target-layout",
                "original_job_sha256": pre["provenance"]["job_sha256"],
                "target_layout_sha256": target_layout_digest(layout),
                "libraries": records,
                "compiled": order,
                "job": str(output / "job.json"),
            }
            if any(
                _sha256(Path(item["path"])) != item["sha256"]
                for item in (
                    *pre["original_inputs"],
                    *pre["frontend_snapshot"]["files"],
                )
            ):
                raise JobError("frontend inputs changed during layout preparation")
            (output / "layout-job.json").write_text(
                json.dumps(receipt, indent=2) + "\n"
            )
            (output / "job.json").write_text(json.dumps(new_job, indent=2) + "\n")
            return receipt
    except BaseException:
        shutil.rmtree(output)
        raise


def validate_layout_context(expected, manifest, runtime_digest, *, incomplete_without_goal=False):
    active = {dep["module"]: dep["sha256"] for dep in manifest["coq_dependencies"]}
    if (
        not isinstance(expected, dict)
        or runtime_digest != expected.get("runtime_source_sha256")
        or target_layout_digest(manifest.get("target_layout"))
        != expected.get("target_layout_sha256")
        or not isinstance(expected.get("dependencies"), dict)
        or not {"LayoutAddress", "GeneratedLayout"} <= expected["dependencies"].keys()
        or not expected["dependencies"].keys() <= active.keys()
        or any(active[n] != sha for n, sha in expected["dependencies"].items())
    ):
        raise FieldLayoutMismatch("execution and prepared field layout context differ")
    selected = expected.get("modules")
    goal = manifest["files"].get("goal")
    if (
        not isinstance(selected, dict)
        or not selected
        or any(
            not isinstance(n, str) or not re.fullmatch(_COQ_LOGICAL_NAME, n)
            for n in selected
        )
        or any(not isinstance(n, str) or n not in active for n in selected.values())
    ):
        raise FieldLayoutMismatch(
            "missing prepared field layout module bindings or goal"
        )
    if not goal:
        if (incomplete_without_goal and "guard_projection" not in expected
                and manifest.get("status") == "not_generated" and manifest.get("residual_goals") == []
                and manifest.get("counterexample_goals") == []):
            return
        raise FieldLayoutMismatch("missing original goal for layout validation")
    sources = {
        d["module"]: Path(d["staged"])
        for d in (
            *manifest["coq_dependencies"],
            *manifest.get("generated_coq_dependencies", []),
        )
    }
    goal_source = Path(goal).read_text()
    guard_check = None
    if "guard_projection" in expected:
        guard = expected["guard_projection"]
        generated = {d["module"]: d["sha256"] for d in manifest.get("generated_coq_dependencies", [])}
        if generated == guard.get("generated_modules"):
            check_guard_header(guard, goal_source)
        elif expected.get("auto_final_guard_check") is True:
            from .auto_guard_recheck import recheck
            guard_check = recheck(guard, manifest, auto_compiler())
        else:
            raise FieldLayoutMismatch("goal dependencies differ from the checked guard bindings")
    reject_old_qualifiers(goal_source, selected)
    pending = _coq_required_modules(goal_source)
    reachable = set()
    while pending:
        module = pending.pop()
        if module not in reachable:
            reachable.add(module)
            if module in sources:
                source = sources[module].read_text()
                reject_old_qualifiers(source, selected)
                pending.extend(_coq_required_modules(source))
    if not set(selected.values()) <= reachable or selected.keys() & reachable:
        raise FieldLayoutMismatch(
            "generated goal imports a different field layout interpretation"
        )
    return guard_check


def layout_job_cli(args):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    parser.add_argument("--module", dest="modules", action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--coqc", help="Coq compiler compatible with the QCP runtime")
    opts = parser.parse_args(args)
    try:
        receipt = prepare_layout_job(
            opts.job,
            opts.modules,
            opts.output,
            coqc_command=[opts.coqc] if opts.coqc else None,
        )
    except (OSError, ValueError, JobError, subprocess.TimeoutExpired) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(receipt, indent=2))
    return 0
