"""Reuse elaborated declarations across positive proofs of one QCP interface."""

import re
from dataclasses import dataclass

from .auto_definitions import require
from .certificates import IDENT, QUALIFIED
from .predicate_imports import commands

WRAPPER = "TeSpecGroup"
_HEADER = re.compile(
    rf"(?:(?:From {QUALIFIED} )?Require Import|Import) {QUALIFIED}(?: {QUALIFIED})*"
    rf"|Local Open Scope {IDENT}"
)
_DEFINITION = re.compile(rf"Definition\s+({IDENT})\s*:=")
_AXIOM = re.compile(rf"Axiom\s+proof_of_({IDENT})\s*:\s*\1")


def worth_sharing(size, groups):
    # Pay for an additional compiler launch only for repeated large inputs.
    return (groups - 1) * size >= 256 * 1024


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


def eligible(raw, name, roots):
    """Recognize the inert declaration spine. Compile *all* original bytes.

    Auxiliary definitions need not be obligations. Each interface member must
    refer to a distinct definition of this module. Unknown commands retain
    single-file checking, including their scope and notation effects.
    """
    if name == WRAPPER or not re.fullmatch(IDENT, name):
        return None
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
            if next(stream, None) is None and set(roots) <= interface:
                return GoalModule(name, "".join(header), tuple(roots))
            return None
        match = _AXIOM.fullmatch(sentence)
        if not match or match[1] not in definitions or match[1] in interface:
            return None
        interface.add(match[1])
    return None
