"""Propose list witnesses from observed cells and verify target size declarations."""

import re
from collections import defaultdict

from .auto_definitions import frozen_bytes
from .certificates import strip_comments

# A constructor is only a hint. Even an incorrect grouping must prove the
# original predicate and the entire separating conjunction on the same heap.
_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
_SIZE = re.compile(
    rf"^\s*Axiom\s+({_NAME})\s*:\s*sizeof_front_end_type\s*"
    rf'\(\s*FET_alias\s+"({_NAME})"\s*\)\s*=\s*([1-9][0-9]{{0,8}})\s*\.',
    re.MULTILINE,
)


def checked_sizes(case):
    """Recognize only exact, unambiguous sizes of already bound C layouts."""
    from .auto_bound_entry import _layout_sizes
    from .layout import target_layout_digest

    entry = case.get("entry_match", {})
    if entry.get("status") != "MATCHED" or not entry.get("attempts"):
        return {}
    attempt = entry["attempts"][-1]
    if attempt.get("proof", {}).get("certificate") != "KERNEL_CHECKED":
        return {}
    layout = case["vc"]["target_layout"]
    if (
        attempt.get("target_layout_sha256") != target_layout_digest(layout)
        or case.get("target_layout") != layout
    ):
        return {}
    sizes = _layout_sizes(layout)
    if not sizes or attempt.get("layout_premises") != sizes:
        return {}
    found = defaultdict(list)
    for dep in case["vc"]["coq_dependencies"]:
        module = dep["module"]
        if not re.fullmatch(r"TeSpecLayout_[0-9a-f]{24}", module):
            continue
        text = strip_comments(frozen_bytes(dep["staged"], dep["sha256"]).decode())
        for name, tag, value in _SIZE.findall(text):
            if int(value) == sizes.get(tag):
                found[name].append((module + "." + name, tag, int(value)))
    return {name: choices[0] for name, choices in found.items() if len(choices) == 1}


def size_checks(sizes):
    """Check the actual type as a kernel term, independent of pretty printing."""
    checks = []
    for identity, tag, value in sizes.values():
        checks.append(f'''Goal True.
  let actual := type of {identity} in
  let expected := constr:(@Coq.Init.Logic.eq Coq.Numbers.BinNums.Z
    (SimpleC.SL.CNotation.sizeof_front_end_type
      (SimpleC.SL.CNotation.FET_alias "{tag}"%string)) {value}%Z) in
  constr_eq actual expected; exact I.
Qed.
''')
    return "".join(checks)


def scalar_runs(final):
    """Split at holes, uninitialized storage, pointer cells and type changes."""
    run = []
    last = kind = None
    for cell in sorted(final, key=lambda x: x["address"]):
        address = cell["address"]
        scalar = (
            cell["type"]
            in ("signed int", "int", "char", "signed char", "unsigned char")
            and type(cell.get("value")) is int
        )
        width = 1 if "char" in cell["type"] else 4
        if run and (not scalar or kind != cell["type"] or address != last + width):
            yield run
            run = []
        if scalar:
            run.append(cell["value"])
        last, kind = address, cell["type"]
    if run:
        yield run


def list_terms(final, bindings, returned=None):
    """Rebuild flat and record lists without using source-specific names."""
    ctors = set()
    for seq in bindings.values():
        if not isinstance(seq, list) or not seq:
            continue
        first = seq[0]
        if not isinstance(first, dict) or not isinstance(first.get("ctor"), str):
            continue
        name = first["ctor"]
        args = first.get("args")
        if (
            not re.fullmatch(_NAME, name)
            or not isinstance(args, list)
            or not 1 <= len(args) <= 8
        ):
            continue
        if all(
            isinstance(item, dict)
            and item.get("ctor") == name
            and isinstance(item.get("args"), list)
            and len(item["args"]) == len(args)
            and all(type(v) is int for v in item["args"])
            for item in seq
        ):
            ctors.add((name, len(args)))
    terms = {}

    def suggest(elements):
        def literal(xs):
            return "(" + " :: ".join([*xs, "nil"]) + ")%list"

        terms[literal(elements)] = None
        if type(returned) is int and 0 < returned <= len(elements):
            prefix = elements[:returned]
            terms[literal(prefix)] = None
            terms[literal(reversed(prefix))] = None

    for run in scalar_runs(final):
        if len(run) > 64:
            continue
        values = [f"({x})" for x in run]
        for name, n in sorted(ctors):
            if len(values) % n == 0:
                records = [
                    f"({name} {' '.join(values[k : k + n])})"
                    for k in range(0, len(values), n)
                ]
                suggest(records)
        suggest(values)
        if len(terms) >= 16:
            break
    return list(terms)[:16]


def witness_tactic(final, bindings):
    choices = [*list_terms(final, bindings), "(@nil _)"]
    # Keep the old whole-heap suggestion for other integer storage types.
    values = [f"({x['value']})" for x in final if type(x.get("value")) is int]
    if values and len(values) <= 128:
        choices.append("(" + " :: ".join([*values, "nil"]) + ")%list")
    steps = " | ".join(
        f"solve [exists {term}; observed_views m mem n]"
        for term in dict.fromkeys(choices)
    )
    return r"""
Ltac observed_views m mem fuel :=
  lazymatch fuel with
  | O => match_entry m mem
  | S ?n =>
    first [ lazymatch goal with
            | |- @naive_C_Rules.exp _ _ m => first [CHOICES]
            end
          | match_entry m mem ]
  end.
""".replace("CHOICES", steps)
