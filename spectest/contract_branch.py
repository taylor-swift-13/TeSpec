"""Immutable, lossless view of one PROP/LOCAL/SEP alternative.

Only syntax is shared. Check each caller's binder metadata independently.
Split clauses on demand so a projection can still read one field when a
different field is opaque. Keep the original match for span-based rewriting.
"""

import re
from dataclasses import dataclass
from functools import lru_cache

from . import qcp_import as qcp
from .heap_encoding import Unsupported


@lru_cache(maxsize=1024)
def _clauses(text):
    return tuple(qcp.split_top(text, ";"))


@lru_cache(maxsize=1024)
def _call(text):
    name, args = qcp.call(text)
    return text, name, tuple(args)


@dataclass(frozen=True, slots=True)
class Branch:
    match: re.Match
    names: tuple[str, ...]
    closed: bool

    @property
    def facts(self):
        return _clauses(self.match["pure"])

    @property
    def atoms(self):
        return _clauses(self.match["spatial"])

    def check_binders(self, declarations, error):
        if not self.closed or self.names != tuple(d["symbol"] for d in declarations):
            raise Unsupported(error)

    def calls(self):
        """Yield original text, operator and arguments in printer order."""
        return map(_call, self.atoms)


@lru_cache(maxsize=512)
def _parse(text):
    parts = qcp.assertion_parts(text)
    if len(parts) == 1:
        match = parts[0]
        return Branch(
            match, tuple(qcp.existential_names(match)), not match["local"].strip()
        )
    return None


def parse_branch(text, error="nonclosed_contract_assertion", *, closed=True):
    if not isinstance(text, str):
        raise Unsupported("missing_assertion")
    branch = _parse(text)
    if branch is None or closed and not branch.closed:
        raise Unsupported(error)
    return branch


def checked_branch(
    item,
    error="nonclosed_contract_assertion",
    binder_error="unmatched_existential_symbols",
):
    branch = parse_branch(item["text"], error)
    branch.check_binders(item["exists"], binder_error)
    return branch
