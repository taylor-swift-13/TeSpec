"""Closed declaration environments for the finite contract interpreter."""

import re
from dataclasses import replace
from functools import lru_cache
from hashlib import sha256

from . import auto_definitions as defs
from . import core
from .contract_bounds import NeedsLength
from .heap_encoding import Unsupported
from .layout import generate_layout_source
from .layout_job import _definition_closure
from .layout_libraries import ADDRESS_ALIASES, elaborate_library
from .predicate_imports import _declarations, _provider


def checked_layout(layout, record):
    try:
        source = generate_layout_source(layout)
    except (ValueError, KeyError, TypeError) as error:
        raise Unsupported("invalid_contract_layout:" + str(error)) from error
    record["address_interpretation"] = {
        "mode": "computational-field-layout/v1",
        "generated_layout_sha256": sha256(source.encode()).hexdigest(),
        "legacy_equivalence_checked": False,
    }


def _commands(raw):
    """Retain all definitions. Exclude only closed opaque proofs.

    Both validators must accept: Qed blocks contain tactics only, effects
    on syntax/imports are forbidden, and the surrounding declaration
    stream belongs to the simple transparent library grammar.
    """
    declarations, opaque, _ = _declarations(raw, "")
    if any(
        re.match(r"(Lemma|Theorem|Corollary|Fact|Proof|Defined|Qed)\b", c)
        for c in declarations
    ):
        raise Unsupported("unsupported_proof_declaration")
    if opaque:
        source = raw.decode()
        _definition_closure({"Library": source}, source)
        names = set(re.findall(r"[a-zA-Z_][\w']*", " ".join(declarations)))
        if names & opaque.keys():
            raise Unsupported("referenced_opaque_proof")
    return [" ".join(c.split()) for c in declarations], sorted(opaque)


def _prepare(commands, imports, layout, config, record):
    text = ".\n".join(commands) + ".\n"
    if "Local Open Scope sac" not in commands:
        return re.sub(
            r"Local Open Scope string\.", "Local Open Scope string_scope.", text
        )
    checked_layout(layout, record)
    base = config.qcip_root / "SeparationLogic/SeparationLogic"
    for file, digest in (defs.QCP_INTEGER_PRELUDE | defs._QCP_ADDRESS_PRELUDE).items():
        defs.frozen_bytes(base / file, digest)
    # Select one address scope after all header imports. Importing a
    # definitions-only library cannot bind operators in this grammar.
    boundary = commands.index("Local Open Scope sac")
    if any("Require Import " in cmd for cmd in commands[boundary:]):
        defs.require(
            boundary > 0 and commands[boundary - 1] == "Import naive_C_Rules",
            "unknown_address_scope",
        )
        end = next(
            (
                i
                for i, c in enumerate(commands)
                if c.startswith(("Definition ", "Fixpoint "))
            ),
            len(commands),
        )
        defs.require(
            end > boundary
            and all(
                "Require Import " in c
                and set(core._coq_required_modules(c + ".")) <= imports.keys()
                for c in commands[boundary + 1 : end]
            ),
            "unknown_address_scope",
        )
        commands = (
            commands[: boundary - 1]
            + commands[boundary + 1 : end]
            + commands[boundary - 1 : boundary + 1]
            + commands[end:]
        )
        text = ".\n".join(commands) + ".\n"
    return elaborate_library(text, check_address_aliases=True)


@lru_cache(maxsize=32)
def _declared_names(raw):
    # A conservative index, never authority for a definition's meaning.
    # Extra hits (e.g. in comments) only disable unqualified lookup.
    return frozenset(
        re.findall(
            r"\b(?:Definition|Fixpoint|Inductive|Record|Parameter|Variable|Axiom|Lemma|Theorem)\s+([A-Za-z_][\w']*)",
            raw.decode(),
        )
    )


def check_prelude_scope(names, modules, config):
    """Prevent either consumer from using a definition hidden by a library."""
    if not names:
        return
    for module in modules:
        path = core._runtime_coq_module(module, config.qcip_root)
        if path:
            collision = names.intersection(_declared_names(path.read_bytes()))
            if collision:
                raise Unsupported("ambiguous_prelude_symbol:" + min(collision))


def load_reduction(modules, source, config, record, layout, *, pure=False):
    """Resolve imports in declaration order and keep non-exported names private."""
    definitions = {}
    reserved = set()
    checked = set()
    standard_modules = defs.PRELUDE | {"Permutation", "String", "compcert.lib.Integers"}
    if pure:
        standard_modules |= {"Coq.Init.Datatypes", "Coq.micromega.Lia"}
    list_modules = {"Coq.Lists.List", "SimpleC.Verification.VCPrelude"}
    list_scope = set()

    def standard(module):
        """A local provider must never acquire the meaning of a standard name."""
        if module in checked:
            return True
        if module not in standard_modules:
            return False
        runtime = core._runtime_coq_module(module, config.qcip_root)
        actual = core._resolve_source_coq_module(module, source, config.qcip_root)
        defs.require(not actual or actual == runtime, "shadowed_prelude:" + module)
        if not runtime:
            for directory in config.include_dirs:
                path = directory.joinpath(*module.split(".")).with_suffix(".v")
                defs.require(not path.is_file(), "shadowed_prelude:" + module)
        if module == "SimpleC.Verification.VCPrelude":
            defs.require(runtime, "missing_prelude:" + module)
            defs.frozen_bytes(
                runtime, defs.QCP_INTEGER_PRELUDE["../Verification/VCPrelude.v"]
            )
        checked.add(module)
        return True

    exports = {}
    visiting = set()
    report = record.setdefault("definition_context", {})
    digests = record.setdefault("definitions", {})

    def load(request):
        try:
            provider = _provider(request, source, config)
        except core.JobError as error:
            raise Unsupported("ambiguous_dependency:" + request) from error
        if not provider or not provider[1]:
            raise Unsupported("missing_definition_module:" + request)
        name, path, aliases = provider
        defs.require(name not in visiting, "cyclic_definition_import:" + name)
        if name in exports:
            defs.frozen_bytes(path, digests[name])
            return exports[name]
        defs.require(len(digests) < 64, "definition_module_budget")
        visiting.add(name)
        digests.setdefault(name, core._sha256(path))
        raw = defs.frozen_bytes(path, digests[name])
        commands, opaque = _commands(raw)
        imports = {}
        prelude = set()
        public = set()
        context = []
        in_header = True
        for command in commands:
            if command.startswith(("Definition ", "Fixpoint ")):
                in_header = False
            match = re.fullmatch(
                r"(?:From [\w.]+ )?Require (Import|Export) [\w. ]+", command
            )
            if match:
                defs.require(in_header, "late_definition_import")
                for dependency in core._coq_required_modules(command + "."):
                    if standard(dependency):
                        prelude.add(dependency)
                        continue
                    symbols = imports[dependency] = load(dependency)
                    if match[1] == "Export":
                        public.update(symbols)
                command = command.replace("Require Export ", "Require Import ")
            context.append(command)
        check_prelude_scope(
            {n for group in imports.values() for n in group}, prelude, config
        )
        if pure:
            from .contract_pure import prepare_pure

            interpreted = prepare_pure(context, imports, opaque)
        else:
            interpreted = _prepare(context, imports, layout, config, record)
        visible = frozenset(n for group in imports.values() for n in group)
        if not pure and "Local Open Scope sac" in commands:
            defs.require(
                not visible.intersection(ADDRESS_ALIASES), "shadowed_address_alias"
            )
            imports["GeneratedLayout"] = ()
        parsed = defs.parsed_module(
            interpreted.encode(), tuple(sorted(imports.items()))
        )
        defs.require(
            not reserved.intersection(parsed.keys() | set(opaque)),
            "ambiguous_definition_name",
        )
        reserved.update(parsed)
        reserved.update(opaque)
        for key, d in parsed.items():
            definitions[key] = replace(d, visible=d.visible | visible)
        if prelude & list_modules:
            list_scope.update(parsed)
        public.update(parsed)
        report[name] = {
            "interpreted_sha256": sha256(interpreted.encode()).hexdigest(),
            "opaque_proofs": opaque,
            "prelude": sorted(prelude),
            "imports": sorted(imports),
            "aliases": aliases,
        }
        visiting.remove(name)
        exports[name] = tuple(sorted(public))
        return exports[name]

    visible = set()
    try:
        for module in modules:
            if not standard(module):
                visible.update(load(module))
        check_prelude_scope(visible, set(modules) & standard_modules, config)
    except (core.JobError, OSError, UnicodeError, ValueError) as error:
        if isinstance(error, Unsupported):
            raise
        raise Unsupported("definition_context:" + str(error)) from error
    red = ContractReduction(definitions, layout, visible)
    red.list_notation = bool(checked & list_modules) and "rev" not in reserved
    red.list_scope = frozenset(list_scope) if red.list_notation else frozenset()
    return red


class ContractReduction(defs.Reduction):
    """Each local existential gets its own symbolic sequence per occurrence."""

    def branch(self, lengths):
        """Only immutable definitions are shared by alternative refinements."""
        red = ContractReduction(self.defs, self.layout, self.visible)
        red.list_notation = self.list_notation
        red.list_scope = self.list_scope
        red.lengths = lengths
        red.position = 0
        return red

    def apply(self, name, values, spatial, depth):
        current = self.list_notation
        self.list_notation = name in self.list_scope
        try:
            return super().apply(name, values, spatial, depth)
        finally:
            self.list_notation = current

    def sequence(self, name, size=None, maximum=None):
        if size is None:
            key = f"local:{self.position}:{name}"
            self.position += 1
            if key not in self.lengths:
                raise NeedsLength(key, maximum)
            size = self.lengths[key]
        defs.require(type(size) is int and 0 <= size <= 128, "list_budget")
        return tuple(self.fresh() for _ in range(size))

    def term(self, text, env, depth):
        expr = defs.unparen(text)
        if self.list_notation:
            self.budget(depth)
            pair = defs.split_operator(expr, "++")
            if pair:
                left, right = [self.term(t, env, depth + 1) for t in pair]
                defs.require(
                    isinstance(left, tuple)
                    and isinstance(right, tuple)
                    and len(left) + len(right) <= 512,
                    "unsupported_list_append",
                )
                return left + right
            if expr.startswith("rev ") and "rev" not in env:
                defs.require(
                    len(defs.list_application_parts(expr)) == 2, "invalid_reverse_arity"
                )
                values = self.term(expr[4:], env, depth + 1)
                defs.require(isinstance(values, tuple), "unsupported_reverse")
                return values[::-1]
        try:
            return super().term(text, env, depth)
        except Unsupported:
            raise
        except ValueError as error:
            raise Unsupported("definition_layout:" + str(error)) from error

    def _sizes(self, text, env, pending, depth):
        """Infer a missing length from a mandatory concatenation equality.

        Append adds lengths and reverse preserves them. Only one unknown
        occurrence is solved here. The original equality is still asserted.
        """
        self.budget(depth)
        text = defs.unparen(text)
        if text.startswith("EX ") or defs.split_operator(
            text, "||", stop_at_binder=True
        ):
            return
        pair = defs.split_operator(text, "&&", stop_at_binder=True)
        if pair:
            for arg in pair:
                yield from self._sizes(arg, env, pending, depth + 1)
            return
        if not (
            self.list_notation
            and text.startswith("“")
            and text.endswith("”")
            and text.count("“") == text.count("”") == 1
        ):
            return
        eq = defs.split_operator(defs.unparen(text[1:-1]), "=")
        if not eq:
            return

        def summands(expr, level):
            self.budget(level)
            expr = defs.unparen(expr)
            pair = defs.split_operator(expr, "++")
            if pair:
                for child in pair:
                    yield from summands(child, level + 1)
            elif expr.startswith("rev ") and "rev" not in env:
                yield from summands(expr[4:], level + 1)
            elif expr in pending:
                yield expr
            else:
                seq = self.term(expr, env, level + 1)
                defs.require(isinstance(seq, tuple), "nonlist_equation")
                yield len(seq)

        try:
            left, right = (list(summands(x, depth + 1)) for x in eq)
        except Unsupported:
            return
        for lhs, rhs in ((left, right), (right, left)):
            unknown = [x for x in lhs if isinstance(x, str)]
            if unknown and all(type(x) is int for x in rhs):
                fixed = sum(x for x in lhs if type(x) is int)
                # Lengths are nonnegative. A partition of a fixed length
                # bounds every summand, including repeated occurrences.
                total = max(0, sum(rhs) - fixed)
                limit = total // unknown.count(unknown[0])
                yield unknown[0], (limit if len(set(unknown)) == 1 else None), limit

    def formula(self, text, env, depth, lists=frozenset()):
        if not lists:
            return super().formula(text, env, depth)
        scoped = dict(env)
        witnesses = []
        while pending := lists - scoped.keys():
            try:
                scoped = defs.bind_list_witnesses(text, scoped, pending, self, depth)
                break
            except Unsupported as error:
                if str(error) != "unknown_entry_list_spine":
                    raise
            name, size, maximum = next(
                self._sizes(text, scoped, pending, depth), (min(pending), None, None)
            )
            scoped[name] = self.sequence(name, size, maximum)
            witnesses.extend(scoped[name])
        branches = super().formula(text, scoped, depth)
        for branch in branches:
            branch.exists.extend(witnesses)
        return branches


def closed_integer(symbol, modules, source, config, record):
    """Singleton interval from a direct Z literal or a qualified alias chain."""
    from .predicate_imports import _commands as vernacular

    if not re.fullmatch(r"[A-Za-z_]\w*", symbol):
        return None
    chain = {}

    def candidates(name, hosts):
        for module in dict.fromkeys(hosts):
            provider = _provider(module, source, config)
            if not provider or not provider[1]:
                raise Unsupported("unresolved_constant_module")
            path = provider[1]
            raw = path.read_bytes()
            if name.encode() not in raw:
                continue
            prefix = []
            for text in vernacular(raw):
                cmd = " ".join(text.split())
                if re.match(
                    rf"(?:Local |Global |Program )?(?:Definition|Fixpoint|Parameter|Variable|Axiom|Lemma|Theorem|Notation|Inductive) {name}(?![\w'])",
                    cmd,
                ):
                    defs.require(
                        not any(
                            re.search(
                                r"^(?:Section|Module|Delimit Scope|Number Notation|Numeral Notation)\b",
                                t,
                            )
                            for t in prefix
                        ),
                        "unverified_integer_context",
                    )
                    match = re.fullmatch(
                        rf"Definition {name}\s*:\s*Z\s*:=\s*(-?\d+|[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)",
                        cmd,
                    )
                    defs.require(match, "unsupported_integer_definition")
                    chain[module] = sha256(raw).hexdigest()
                    yield match[1], tuple(prefix)
                prefix.append(cmd)

    try:
        name = symbol
        hosts = modules
        for _ in range(8):
            ((term, prefix),) = candidates(name, hosts)
            if re.fullmatch(r"-?\d+", term):
                value = int(term)
                record.setdefault("integer_definitions", {})[symbol] = {
                    "modules": chain,
                    "value": value,
                }
                return value
            path, name = term.rsplit(".", 1)
            hosts = [
                m
                for m in core._coq_required_modules(".\n".join(prefix) + ".")
                if m == path or m.endswith("." + path)
            ]
            if len(hosts) != 1:
                return None
    except (core.JobError, Unsupported, OSError, ValueError):
        return None
