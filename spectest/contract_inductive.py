"""Sorts and constructor telescopes shared by exact and abstract interpreters.

Values live in a many-sorted free algebra. A finite shape fixes a tag and
the shapes of its fields, leaving the integer coordinates symbolic. An
absent or unproductive sort never stands for the empty type.
"""

import re
from dataclasses import dataclass, field, replace

from . import auto_definitions as defs
from . import core
from .auto_definitions import ID, require
from .auto_parent_evidence import _PARENT_RUNTIME
from .auto_projection import _CELL
from .errors import JobError
from .heap_encoding import Unsupported
from .predicate_imports import _normalized_commands, _provider

_RESERVED = (
    defs.RESERVED | {"NULL", "addr", "Assertion"} | {"store_" + x for x in _CELL}
)
_PRELUDE = defs.PRELUDE | {
    "Coq.Init.Datatypes",
    "Coq.Structures.Orders",
    "Coq.Structures.OrdersFacts",
}


def parse_signature(command):
    """Read a closed, possibly mutually recursive, first-order signature.

    Nominal references stay symbolic until all declarations have been read.
    No constructor taking a function or carrying a dependent index is erased.
    """
    types, selectors = {}, {}
    fresh = set()

    def claim(x):
        require(
            re.fullmatch(ID, x) and x != "_" and x not in fresh,
            "ambiguous_constructor_name:" + x,
        )
        fresh.add(x)

    def sort(t):
        t = defs.unparen(t.strip())
        require(re.fullmatch(ID, t), "unsupported_constructor_field:" + t)
        return t

    kind, _, body = command.partition(" ")
    require(kind in ("Inductive", "Record"), "expected_inductive_declaration")
    for decl in re.split(r"\s+with\s+", body):
        head = re.fullmatch(rf"({ID})\s*(?::\s*(?:Type|Set)\s*)?:=\s*(.+)", decl)
        require(head, "unsupported_constructor_telescope")
        name, rhs = head.groups()
        claim(name)
        ctors = types[name] = {}
        if kind == "Record":
            rec = re.fullmatch(rf"(?:({ID})\s*)?\{{(.+)\}}", rhs)
            require(rec, "unsupported_record_constructor")
            tag = rec[1] or "Build_" + name
            claim(tag)
            fields = ctors[tag] = []
            for group in rec[2].rstrip(" ;").split(";"):
                key, sep, ty = map(str.strip, group.partition(":"))
                require(sep, "unsupported_record_field")
                claim(key)
                selectors[key] = tag, len(fields)
                fields.append(sort(ty))
            continue
        for alt in rhs.lstrip("| ").split("|"):
            m = re.fullmatch(
                rf"({ID})\s*((?:\([^()]+\)\s*)*)(?::\s*(.+))?", alt.strip()
            )
            require(m, "constructor_not_first_order")
            tag, binders, ret = m.groups()
            claim(tag)
            fields = ctors[tag] = []
            bound = set()
            for group in re.findall(r"\(([^()]*)\)", binders):
                names, sep, ty = group.partition(":")
                require(sep and names.split(), "missing_field_sort")
                for var in names.split():
                    require(
                        re.fullmatch(ID, var)
                        and var not in bound
                        and sort(ty) not in bound,
                        "dependent_constructor",
                    )
                    fields.append(sort(ty))
                    bound.add(var)
            if ret:
                parts = [sort(t) for t in ret.split("->")]
                require(
                    parts.pop() == name and not bound.intersection(parts + [name]),
                    "dependent_constructor_result",
                )
                fields.extend(parts)
    return types, selectors


@dataclass
class Environment:
    types: dict = field(default_factory=dict)
    definitions: dict = field(default_factory=dict)
    selectors: dict = field(default_factory=dict)
    pure: dict = field(default_factory=dict)
    sections: dict = field(default_factory=dict)
    function_sorts: set = field(default_factory=set)
    aliases: dict = field(default_factory=dict)
    names: set = field(default_factory=set)
    commands: list = field(default_factory=list)
    exported: set = field(default_factory=set)

    def claim(self, name):
        require(name not in self.names | _RESERVED, "shadowed_constructor_name:" + name)
        self.names.add(name)

    @property
    def signatures(self):
        return {
            s: tuple((c, tuple(ts)) for c, ts in ctors.items())
            for s, ctors in self.types.items()
        }

    def declare(self, command, variables):
        if command.startswith(("Inductive ", "Record ")) and not re.match(
            rf"Inductive {ID}\s*:\s*[^=]*\bProp\s*:=", command
        ):
            types, projections = parse_signature(command)
            for sort, ctors in types.items():
                self.claim(sort)
                for tag, args in ctors.items():
                    self.claim(tag)
                    ctors[tag] = [self.aliases.get(t, t) for t in args]
                self.types[sort] = ctors
            for key in projections:
                self.claim(key)
            self.selectors.update(projections)
            return
        head = re.match(rf"(Definition|Inductive|Fixpoint) ({ID}'*)(?![\w'])", command)
        require(head, "unsupported_constructor_declaration")
        name = head[2]
        self.claim(name)
        if re.fullmatch(rf"Definition {ID}\s*:\s*(?:Set|Type)\s*:=\s*.+->.+", command):
            self.function_sorts.add(name)
            return
        alias = re.fullmatch(
            rf"Definition {ID}\s*(?::\s*(?:Set|Type)\s*)?:=\s*({ID})", command
        )
        if alias and alias[1] in (self.types.keys() | self.aliases.keys() | {"Z"}):
            self.aliases[name] = self.aliases.get(alias[1], alias[1])
            return
        m = re.fullmatch(
            rf"(Definition|Fixpoint) {name}\s*((?:\([^()]*\)\s*)+):\s*Assertion\s*:=\s*(.+)",
            command,
        )
        if not m:
            self.pure[name] = command
            captures = tuple(v for v in variables if re.search(rf"\b{v}\b", command))
            if captures:
                self.sections[name] = captures
            return
        args = []
        for group in re.findall(r"\(([^()]*)\)", m[2]):
            names, sep, sort = group.partition(":")
            require(sep, "missing_predicate_binder_sort")
            sort = self.aliases.get(sort.strip(), sort.strip())
            for var in names.split():
                require(
                    re.fullmatch(ID, var) and var not in self.names | _RESERVED,
                    "shadowed_constructor_parameter",
                )
                args.append((var, "Z" if sort == "addr" else sort))
        require(len(dict(args)) == len(args), "duplicate_constructor_parameter")
        self.definitions[name] = defs.Definition(
            tuple(args),
            "Assertion",
            m[3],
            True,
            m[1] == "Fixpoint",
            frozenset(self.names),
        )

    def verify(self):
        for tags in self.types.values():
            for fields in tags.values():
                require(
                    all(t == "Z" or t in self.types for t in fields),
                    "unresolved_constructor_sort",
                )


def _prelude(module, source, config):
    path = core._runtime_coq_module(module, config.qcip_root)
    local = core._resolve_source_coq_module(module, source, config.qcip_root)
    require(not local or local == path, "shadowed_constructor_prelude")
    for root in config.include_dirs:
        other = root.joinpath(*module.split(".")).with_suffix(".v")
        require(
            not other.is_file() or other.resolve() == path,
            "shadowed_constructor_prelude",
        )
    if path:
        original = core._runtime_coq_module(module, core.bundled_qcip_root())
        require(
            original and core._sha256(path) == core._sha256(original),
            "unverified_constructor_prelude",
        )
    else:
        require(module.startswith("Coq."), "missing_constructor_prelude")


def _read(env, commands, load, *, bundled):
    """Only top-level transparent declarations enter the evaluator.

    Sections supply explicit parameters. Sealed modules stay opaque. A
    module-local definition never competes with the global of the same name.
    """
    scopes = []
    modules = set()
    members = {}
    z_scope = False
    own = set()
    imports = set()
    public = set()
    variables = []
    proof = False
    for cmd in commands:
        if proof:
            if cmd == "Qed":
                proof = False
            else:
                require(
                    not re.search(
                        r"\b(?:Admitted|Defined|Notation|Infix|Hint|Import|Export|Require|Declare|Scope|Axiom|Definition|Fixpoint|Parameter|Variable|Ltac|Module|Inductive|Coercion)\b",
                        cmd,
                    ),
                    "unsafe_constructor_proof",
                )
            continue
        if cmd.startswith(("Theorem ", "Lemma ", "Corollary ", "Proposition ")):
            proof = True
            continue
        if m := re.fullmatch(rf"Module ({ID})(?:\s*<:.*)?", cmd):
            scopes.append(("module", m[1], len(variables)))
            modules.add(m[1])
            members[m[1]] = set()
            continue
        if m := re.fullmatch(rf"End ({ID})", cmd):
            require(scopes and scopes[-1][1] == m[1], "unbalanced_constructor_module")
            _, _, cut = scopes.pop()
            del variables[cut:]
            continue
        opened = [name for k, name, _ in scopes if k == "module"]
        if opened:
            if decl := re.match(
                rf"(?:Definition|Fixpoint|Record|Inductive|Parameter|Variable|Axiom) ({ID})",
                cmd,
            ):
                members[opened[0]].add(decl[1])
            continue
        if cmd.startswith("Section "):
            scopes.append(("section", cmd[8:], len(variables)))
        elif cmd.startswith("Variable "):
            require(
                scopes and re.fullmatch(r"Variable (?:\([^()]*\)\s*)+", cmd),
                "unsupported_section_context",
            )
            for group in re.findall(r"\(([^()]+)\)", cmd):
                names, _, ty = group.partition(":")
                require(
                    env.aliases.get(ty.strip(), ty.strip()) == "Z",
                    "noninteger_section_parameter",
                )
                variables.extend(names.split())
        elif re.fullmatch(r"(?:From [\w.]+ )?Require (?:Import|Export) [\w. ]+", cmd):
            for module in core._coq_required_modules(cmd + "."):
                symbols = load(module)
                imports.update(symbols)
                if "Require Export " in cmd:
                    public.update(symbols)
        elif re.fullmatch(r"Local Open Scope (?:Z_scope|sac|sets|string|list)", cmd):
            if cmd.endswith("Z_scope") and not scopes:
                z_scope = True
            continue
        elif m := re.fullmatch(rf"(?:Import|Export) ({ID})", cmd):
            require(
                m[1] in modules | {"naive_C_Rules", "ListNotations", "SetsNotation"},
                "unresolved_constructor_open",
            )
            if m[1] in modules:
                # Opening arbitrary modules could also import notations and
                # functor-generated names absent from the top-level index.
                require(
                    bundled and not members[m[1]] & env.names, "unverified_module_open"
                )
        elif cmd.startswith(("Definition ", "Inductive ", "Record ", "Fixpoint ")):
            if ":=" in cmd and not z_scope and not cmd.startswith("Record "):
                body = cmd.partition(":=")[-1].replace("->", "").replace("**", "")
                require(not re.search(r"[+*/%<-]", body), "unverified_integer_scope")
            if head := re.match(
                rf"(?:Definition|Inductive|Record|Fixpoint) ({ID}'*)", cmd
            ):
                own.add(head[1])
            # A mutual block binds the entire family simultaneously. The
            # telescope distinguishes "with f (...) : Assertion :=" from
            # the eliminator "match ... with ... end".
            if cmd.startswith("Fixpoint "):
                block = re.split(
                    rf"\s+with\s+(?={ID}\s*(?:\([^()]*\)\s*)+:\s*Assertion\s*:=)",
                    cmd[9:],
                )
                if len(block) > 1:
                    before = set(env.definitions)
                    for part in block:
                        env.declare("Fixpoint " + part, variables)
                    family = env.definitions.keys() - before
                    require(len(block) == len(family), "unsupported_mutual_telescope")
                    own.update(family)
                    for name in family:
                        env.definitions[name] = replace(
                            env.definitions[name], visible=frozenset(imports | own)
                        )
                    continue
            before = env.names.copy()
            env.declare(cmd, variables)
            own.update(env.names - before)
            if head and head[1] in env.definitions:
                env.definitions[head[1]] = replace(
                    env.definitions[head[1]], visible=frozenset(imports | own)
                )
        elif (
            re.fullmatch(
                r'Notation "x \'\.\(\w+\)\'" := \(\w+\.\w+ x\) \(at level 1\)', cmd
            )
            or cmd.startswith("Ltac ")
            and not re.search(r"\b(?:Notation|Import|Definition|Declare)\b", cmd)
        ):
            continue
        else:
            raise Unsupported("unsupported_constructor_context:" + cmd[:64])
    require(not proof and not scopes, "unclosed_constructor_context")
    return own | public


def environment(modules, source, config, record):
    env = Environment()
    done = {}
    pending = set()
    checked = set()

    def load(module):
        # The bundled auxiliary library is opaque. No constructor rules
        # are inferred from a module name or an unchecked replacement.
        if module in _PRELUDE or module.startswith("AUXLib."):
            if module not in checked:
                _prelude(module, source, config)
                checked.add(module)
            return set()
        provider = _provider(module, source, config)
        require(provider and provider[1], "missing_constructor_module:" + module)
        name, path, _ = provider
        require(
            name not in pending and len(pending) + len(done) < 64,
            "constructor_import_cycle",
        )
        if name in done:
            return done[name]
        pending.add(name)
        digest = core._sha256(path)
        receipts = record.setdefault("definitions", {})
        require(receipts.setdefault(name, digest) == digest, "definition_hash_mismatch")
        code = _normalized_commands(defs.frozen_bytes(path, digest))
        runtime = core._runtime_coq_module(name, core.bundled_qcip_root())
        bundled = bool(runtime and core._sha256(runtime) == digest)
        done[name] = _read(env, code, load, bundled=bundled)
        env.commands.extend(code)
        pending.remove(name)
        return done[name]

    try:
        if modules:
            for path, digest in _PARENT_RUNTIME.items():
                defs.frozen_bytes(
                    config.qcip_root / "SeparationLogic/SeparationLogic" / path, digest
                )
        for name in modules:
            env.exported.update(load(name))
        env.verify()
    except (JobError, OSError, UnicodeError) as exc:
        raise Unsupported("constructor_context:" + str(exc)) from exc
    return env
