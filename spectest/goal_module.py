"""Reuse elaborated declarations across positive proofs of one QCP interface."""

import hashlib
import re
from dataclasses import dataclass
from functools import cached_property, lru_cache

from .auto_definitions import ID, require
from .certificates import IDENT, QUALIFIED, strip_comments
from .errors import JobError
from .predicate_imports import commands

WRAPPER = "TeSpecGroup"
_HEADER = re.compile(
    rf"(?:(?:From {QUALIFIED} )?Require Import|Import) {QUALIFIED}(?: {QUALIFIED})*"
    rf"|Local Open Scope {IDENT}"
)
_DEFINITION = re.compile(rf"Definition\s+({IDENT})\s*:=")
_AXIOM = re.compile(rf"Axiom\s+proof_of_({IDENT})\s*:\s*\1")


def worth_sharing(size, groups):
    # A single proof of a large interface can also benefit when only a
    # few of its declarations are live. It gets no shared budget rebate.
    return (groups - 1) * size >= 256 * 1024 or (groups == 1 and size >= 1024 * 1024)


@dataclass
class GroupBudget:
    """Distribute the first successful declaration build over its consumers.

    The build itself must fit the first group's original deadline. With n
    groups and preparation cost c, give back c - c/n to the first group,
    then debit c/n from each later group. Never redistribute tactics.
    """
    groups: int
    debit: float = 0.0
    index: int = 0
    roots: tuple = ()
    pending: int = 0
    checkpoints: int = 0
    declaration_groups: int = 0

    @property
    def consumers(self):
        """Checkpoint reuse affects build cost, never the number of deadlines."""
        return max(self.declaration_groups, self.groups + self.checkpoints)

    def adjustment(self):
        return self.debit * (self.groups - 1) if self.index == 0 else -self.debit

    def share(self, seconds):
        if self.index or self.debit or self.groups < 2:
            return 0.0
        self.debit = seconds / self.groups
        return self.adjustment()


@dataclass(frozen=True)
class GoalModule:
    name: str
    header: str
    roots: tuple

    def wrapper(self, suffix):
        return (self.header + f"Require {self.name}.\n" + suffix).encode()

    def qualify(self, program):
        """Change only the generated lemma's statement and matching unfold."""
        names = tuple(f"{self.name}.{r}" for r in self.roots)
        seen = []

        def emit(match):
            index = len(seen)
            require(index < len(names) and match[1] == str(index)
                    and match[2] == self.roots[index], "unexpected_goal_reference")
            seen.append(index)
            name = names[index]
            return f"Lemma checked_{index} : {name}.\nProof. unfold {name}."

        program = re.sub(
            rf"(?m)^Lemma checked_(\d+) : ({IDENT})\.\nProof\. unfold \2\.", emit, program
        )
        require(len(seen) == len(names), "missing_goal_reference")
        return program, names

    def audit(self, data, glob):
        """Require Rocq's own resolution at each generated qualified reference."""
        expected = {f"{self.name}.{r}".encode(): r for r in self.roots}
        positions = {
            (m.start(), m.end() - 1): expected[m[0]]
            for m in re.finditer(rb"(?<![.\w])" + self.name.encode() + rb"\.\w+", data)
            if m[0] in expected
        }
        require(set(positions.values()) == set(self.roots), "missing_goal_reference")
        for start, end, mod, name in re.findall(
            r"(?m)^R(\d+):(\d+) (\S+) <> (\S+) def$", glob
        ):
            key = int(start), int(end)
            if key in positions:
                require(mod == self.name and name == positions[key], "wrong_goal_reference")
                del positions[key]
        require(not positions, "unresolved_goal_reference")


@dataclass(frozen=True)
class _Syntax:
    """Only syntax depends solely on the exact bytes of a verified source."""

    raw: bytes

    @cached_property
    def clean(self):
        return strip_comments(self.raw.decode())

    @cached_property
    def proposals(self):
        # Syntactic hints have a weaker grammar than the checked projection.
        # Never use their spans for slicing the proof module.
        return tuple(
            (m[1], m.span(2))
            for m in re.finditer(
                rf"^Definition ({ID})\s*:=\s*(.*?)\.(?=\s|$)",
                self.clean,
                re.MULTILINE | re.DOTALL,
            )
        )

    @cached_property
    def spine(self):
        return _spine(self.raw)

    @cached_property
    def ranges(self):
        return _ranges(self.raw)


# One active file per arm. Large outliers still use the same parser, uncached.
_recent = lru_cache(maxsize=2)(_Syntax)


def _syntax(raw):
    return _recent(raw) if len(raw) <= 32 * 1024**2 else _Syntax(raw)


def _lookup(raw):
    # Avoid retaining a second decoded copy of unusually large interfaces.
    return _syntax(raw) if len(raw) <= 2 * 1024**2 else _Syntax(raw)


def goal_text(raw):
    """Comment-free text shared by statement lookup and definition loading."""
    return _lookup(raw).clean


def root_bodies(raw, roots):
    """Keep declarations in source order and return a private result map."""
    wanted = set(roots)
    source = _lookup(raw)
    return {
        name: source.clean[start:end]
        for name, (start, end) in source.proposals if name in wanted
    }


def eligible(raw, name, roots):
    """Check each requested root against the complete original interface."""
    if name == WRAPPER or not re.fullmatch(IDENT, name):
        return None
    spine = _syntax(raw).spine
    if spine and set(roots) <= spine[1]:
        return GoalModule(name, spine[0], tuple(roots))
    return None


def _spine(raw):
    """Every interface member must refer to a distinct definition of this module."""
    header, definitions, interface = [], set(), set()
    stream = commands(raw)
    for sentence in stream:
        if sentence == "Module Type VC_Correct":
            break
        if match := _DEFINITION.match(sentence):
            if match[1] in definitions or re.search(r"\bwhere\b", sentence):
                return None
            definitions.add(match[1])
        elif not definitions and _HEADER.fullmatch(sentence):
            header.append(sentence + ".\n")
        else:
            return None
    else:
        return None
    for sentence in stream:
        if sentence == "End VC_Correct":
            if next(stream, None) is None:
                return "".join(header), frozenset(interface)
            return None
        match = _AXIOM.fullmatch(sentence)
        if not match or match[1] not in definitions or match[1] in interface:
            return None
        interface.add(match[1])
    return None


# Only the printer's flat fragment can be weakened. A definition either reads
# no local name or combines earlier declarations by a transparent implication.
# In particular a qualified occurrence, a rebinding or a hidden command is not
# a reason to silently drop a potential dependency.
_HEADER_BYTES = re.compile(
    rb"From SimpleC\.Verification Require Import VCPrelude\.\nImport naive_C_Rules\.\n"
    rb"(?:Require Import [A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\.\n)*"
    rb"Local Open Scope sac\.\nLocal Open Scope Z_scope\.\n\n"
    rb"\(\*----- Function [A-Za-z_]\w* -----\*\)\n\n"
)
_WITNESS = rb"[A-Za-z_]\w*_wit_[0-9]+(?:_\w+)?"
_START = re.compile(rb"Definition (" + _WITNESS + rb") :=")
_LINK = re.compile(rb" (" + _WITNESS + rb") -> (" + _WITNESS + rb")")
_FIELD = re.compile(
    rb"\(\* tespec-target-field-address-v1: bits=\d+; offset=\d+; size=\d+; align=\d+ \*\)"
)
_EXTRA = re.compile(
    rb"\(\*|\*\)|\.(?![a-zA-Z_])|:=|\b(?:where|ltac|ltac2|by|tactic|VC_Correct)\b"
    rb'|[^a-zA-Z0-9_ \n.,():@#*|%&+<>\\/=~-]'
)
_QUOTED = re.compile(rb'"[A-Za-z_]\w*"')
_APPLICATION = re.compile(rb"\([A-Za-z]\w* +")
_ARGUMENT = re.compile(rb" *(\(@[A-Za-z]\w*(?: +[A-Za-z]\w*)*\)|-?\d+|[()])")


def _closed_application(body):
    """Flat printer atoms with integers and explicit constructor applications.

    The only names inside arguments occur in parentheses such as (@K T).
    Keep local witness references on the separate, audited link grammar.
    """
    term = body.strip()
    head = _APPLICATION.match(term)
    if not head:
        return False
    depth, pos, need_term = 1, head.end(), True
    while depth and pos < len(term):
        token = _ARGUMENT.match(term, pos)
        if not token:
            return False
        if token[1] == b")":
            if need_term:
                return False
            depth -= 1
        else:
            if not need_term and token.start(1) == pos:
                return False
            need_term = token[1] == b"("
            if need_term:
                depth += 1
        pos = token.end()
    return depth == 0 and pos == len(term)


def _plain_body(body):
    # A split pure goal can be a closed application. A bare constant is
    # insufficient, and all accepted forms still pass the lexical checks.
    if b"|--" not in body and b" = " not in body and not _closed_application(body):
        return False
    if b"(*" in body:
        body = _FIELD.sub(b" ", body)
    body = _QUOTED.sub(b" ", body)
    for op in ("“", "”", "÷"):
        body = body.replace(op.encode(), b" ")
    return not _EXTRA.search(body)


def _plain_dependency(raw):
    # An imported command which changes the grammar, installs hints or can
    # resolve names dynamically invalidates lexical independence.
    if b"_wit_" in raw:
        return False
    for c in commands(raw):
        if _HEADER.fullmatch(c) or re.fullmatch(rf"Open Scope {IDENT}", c):
            continue
        if not re.match(rf"(?:Definition|Fixpoint) {IDENT}\b", c) or re.search(
            r"\b(?:where|ltac|ltac2|by|tactic)\b", c
        ):
            return False
    return True


@dataclass(frozen=True)
class Projection:
    data: bytes
    spans: tuple
    names: frozenset

    def evidence(self):
        return {
            "source_ranges": [list(r) for r in self.spans],  # half-open byte offsets
            "source_sha256": hashlib.sha256(self.data).hexdigest(),
            "definitions": len(self.names),
        }

    def audit(self, module, glob):
        """Check Rocq's declaration sites, links and interface references."""
        declarations, references = {}, {}
        for m in re.finditer(rb"\b" + _WITNESS + rb"\b", self.data):
            if self.data.endswith(b"Axiom ", 0, m.start()):
                continue
            definition = self.data.endswith(b"Definition ", 0, m.start())
            target = declarations if definition else references
            target[m.start(), m.end() - 1] = m[0].decode()
        require(set(declarations.values()) == self.names, "wrong_projected_declarations")
        for start, end, name in re.findall(r"(?m)^def (\d+):(\d+) <> (\S+)$", glob):
            require(declarations.pop((int(start), int(end)), None) == name,
                    "wrong_projected_declaration")
        for start, end, mod, name in re.findall(r"(?m)^R(\d+):(\d+) (\S+) <> (\S+) def$", glob):
            if mod == module:
                require(references.pop((int(start), int(end)), None) == name,
                        "wrong_projected_reference")
        require(not declarations and not references, "unresolved_projection")


def project(raw, roots, dependencies):
    """Keep the ordered closure of all requested roots, or use the entire file.

    Called only after the complete original interface and spine are validated.
    Local names live in a reserved lexical class. Header, retained statements
    and interface members are literal byte ranges, in original order.
    """
    if not roots:
        return None
    try:
        if not all(_plain_dependency(data) for data in dependencies):
            return None
    except (UnicodeError, JobError):
        return None
    ranges = _syntax(raw).ranges
    if not ranges:
        return None
    header_end, defs, interface, start, fields, end = ranges
    keep = {root.encode() for root in roots}
    if not keep.issubset(name for name, _ in fields):
        return None
    for name, (_, _, reads) in reversed(defs):
        if name in keep:
            keep.update(reads)
    if len(keep) == len(defs):
        return None
    spans = []

    def include(a, b):
        if spans and spans[-1][1] == a:
            a = spans.pop()[0]
        spans.append((a, b))

    include(0, header_end)
    for name, (a, b, _) in defs:
        if name in keep:
            include(a, b)
    include(interface, start)
    for name, (a, b) in fields:
        if name in keep:
            include(a, b)
    include(end, len(raw))
    return Projection(b"".join(raw[a:b] for a, b in spans), tuple(spans),
                      frozenset(name.decode() for name in keep))


def _ranges(raw):
    """Index literal declaration ranges. Dependency and root checks stay per use."""
    header = _HEADER_BYTES.match(raw)
    if not header or b"_wit_" in header[0]:
        return None
    marker = b"Module Type VC_Correct.\n"
    interface = raw.find(marker)
    if interface == -1:
        return None
    defs = {}
    start = header.end()
    while start < interface:
        decl = _START.match(raw, start)
        if not decl or decl[1] in defs or decl[1].startswith(b"proof_of_"):
            return None
        stop = raw.find(b".\n\n", decl.end(), interface)
        if stop < 0:
            return None
        body = raw[decl.end():stop]
        reads = ()
        if b"_wit_" in body:
            link = _LINK.fullmatch(body)
            if not link or not all(ref in defs for ref in link.groups()):
                return None
            reads = link.groups()
        elif not _plain_body(body):
            return None
        defs[decl[1]] = (start, stop + 3, reads)
        start = stop + 3
    fields = {}
    start = interface + len(marker)
    end = start
    for m in re.finditer(rb"Axiom proof_of_(\w+) : \1\.\n", raw[start:]):
        if raw[end:start + m.start()].strip() or m[1] not in defs or m[1] in fields:
            return None
        fields[m[1]] = (start + m.start(), start + m.end())
        end = start + m.end()
    if raw[end:].strip() != b"End VC_Correct.":
        return None
    return header.end(), tuple(defs.items()), interface, start, tuple(fields.items()), end
