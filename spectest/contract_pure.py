"""Reduce closed first-order Rocq definitions in QCP contract expressions.

The declaration loader owns import resolution, proof barriers and name
visibility. This adapter adds Z decision procedures, conditionals, let
bindings, and finite list observations to its structural reducer.
"""

import re

from . import auto_definitions as defs
from . import core, qcp_import
from .contract_library import load_reduction
from .finite_qcp_terms import numeral
from .heap_encoding import Unsupported

_CALL = re.compile(r"(?<![\w.])(" + defs.ID + r")\s*\(")
_DECISIONS = {
    "Z.eq_dec": "==",
    "Z_ge_lt_dec": ">=",
    "Z_le_gt_dec": "<=",
    "Z_gt_le_dec": ">",
    "Z_lt_ge_dec": "<",
}
_PRIMITIVES = set(_DECISIONS) | {"length", "Z", "List"}
_COMPARE = {"=": "==", "<>": "!=", "<=": "<=", ">=": ">=", ">": ">", "<": "<"}
_TESTS = {op + "?": printed for op, printed in _COMPARE.items() if op != "<>"}


def _list_patterns(command):
    """Alpha-rename primed cons binders into the reducer's identifier syntax."""
    match = re.search(r"\|\s*([\w']+)\s*::\s*([\w']+)\s*=>", command)
    if match:
        prefix, branch = command[: match.start()], command[match.start() :]
        for i, name in enumerate(match.groups()):
            if "'" in name:
                fresh = f"tespec_pure_pattern_{i}"
                defs.require(
                    fresh not in command and re.fullmatch(defs.ID + "'+", name),
                    "invalid_pure_pattern",
                )
                branch = re.sub(
                    r"(?<![\w'])" + re.escape(name) + r"(?![\w'])", fresh, branch
                )
        command = prefix + branch
    return command


def prepare_pure(commands, imports, opaque):
    """Adapt checked declarations to the shared Z/list/Assertion grammar."""
    result = []
    list_notation = False
    defs.require(not _PRIMITIVES.intersection(opaque), "shadowed_pure_primitive")
    std = {"Coq.Init.Datatypes", "Coq.micromega.Lia"}
    if "Import naive_C_Rules" in commands and "Local Open Scope sac" in commands:
        # Same scope as the layout loader. No address operations are made
        # available here, and addr-typed definitions remain opaque.
        std.update({"Permutation", "String", "compcert.lib.Integers"})
    for command in commands:
        if "Require Import " in command:
            for name in std.intersection(core._coq_required_modules(command + ".")):
                imports[name] = ()
        if command == "Import ListNotations":
            list_notation = True
        if command == "Export naive_C_Rules":
            command = "Import naive_C_Rules"
        if command == "Local Open Scope string":
            command = "Local Open Scope string_scope"
        if command.startswith(("Definition ", "Fixpoint ")):
            # Prop results follow the ordinary inferred-result path. The
            # consumer checks Boolean vs Z when translating the full formula.
            command = re.sub(
                r"^((?:Definition|Fixpoint) \w+(?:\s*\([^()]*\))*)\s*:\s*Prop\s*:=",
                r"\1 :=",
                command,
            )
            command = _list_patterns(command)
            if list_notation:
                command = re.sub(r"\|\s*\[\]\s*=>", "| nil =>", command)
                command = re.sub(r"\[(" + defs.ID + r")\]", r"(cons \1 nil)", command)
        result.append(command)
    return ".\n".join(result) + ".\n"


class _Pure(defs.Reduction):
    def term(self, text, env, depth):
        self.budget(depth)
        defs.require(not _PRIMITIVES.intersection(env), "shadowed_pure_primitive")
        defs.require(not self.defs.keys() & env.keys(), "shadowed_pure_definition")
        t = defs.unparen(text)
        value = self._term(t, env, depth)
        defs.require(len(value) <= 16384, "pure_expression_budget")
        return value

    def _term(self, t, env, depth):
        def sub(s):
            return self.term(s, env, depth + 1)

        def scalar(s):
            v = sub(s)
            defs.require(isinstance(v, str), "noninteger_arithmetic")
            return v

        if t.startswith("let "):
            binding = defs.split_operator(t[4:], " in ")
            defs.require(binding, "invalid_pure_let")
            pair = defs.split_operator(binding[0], " := ")
            defs.require(
                pair
                and re.fullmatch(defs.ID, pair[0])
                and pair[0] != "_"
                and pair[0] not in env
                and pair[0] not in defs.RESERVED
                and pair[0] not in self.defs,
                "invalid_pure_binder",
            )
            return self.term(binding[1], {**env, pair[0]: sub(pair[1])}, depth + 1)
        if t.startswith("if "):
            cond = defs.split_operator(t[3:], " then ")
            arms = cond and defs.split_operator(cond[1], " else ")
            defs.require(cond and arms, "invalid_pure_conditional")
            parts = defs._application_parts(defs.unparen(cond[0]))
            defs.require(
                len(parts) == 3 and "if" not in defs._application_parts(arms[0]),
                "unsupported_pure_condition",
            )
            if parts[0] in _DECISIONS:
                op = _DECISIONS[parts[0]]
                guard = f"({scalar(parts[1])} {op} {scalar(parts[2])})"
            else:
                defs.require(parts[1] in _TESTS, "unsupported_pure_condition")
                guard = f"({scalar(parts[0])} {_TESTS[parts[1]]} {scalar(parts[2])})"
            yes, no = map(sub, arms)

            def choice(a, b):
                return f"(({a}) if {guard} else ({b}))"

            if isinstance(yes, str) and isinstance(no, str):
                return choice(yes, no)
            defs.require(
                isinstance(yes, tuple)
                and isinstance(no, tuple)
                and len(yes) == len(no),
                "unequal_conditional_list_shapes",
            )
            return tuple(qcp_import.scalar(choice(x, y)) for x, y in zip(yes, no))

        parts = defs._application_parts(t)
        # A trailing, unparenthesized binder could consume the rest of
        # the expression, including operators that look top-level here.
        defs.require(
            not {"let", "match", "if", "fun", "forall", "exists", "%"}.intersection(
                parts
            ),
            "unsupported_pure_scope",
        )
        if "::" in parts:
            pair = defs.split_operator(t, " :: ")
            defs.require(pair, "unsupported_cons")
            xs = sub(pair[1])
            defs.require(isinstance(xs, tuple) and len(xs) < 512, "unsupported_cons")
            return (scalar(pair[0]),) + xs
        # Rocq arithmetic is left-associative, application binds tighter.
        for operators in (_COMPARE, {"+", "-"}, {"*", "÷"}):
            positions = [i for i, part in enumerate(parts) if part in operators]
            if not positions:
                continue
            i = positions[-1]
            defs.require(
                0 < i < len(parts) - 1
                and (operators is not _COMPARE or len(positions) == 1),
                "invalid_pure_operator",
            )
            op = parts[i]
            a, b = scalar(" ".join(parts[:i])), scalar(" ".join(parts[i + 1 :]))
            if op == "÷":
                # Z.quot truncates toward zero. The downstream quotient
                # primitive expects a positive literal denominator.
                n = numeral(b)
                if n == 0:
                    return "0"
                return ("-" if n < 0 else "") + f"(({a}) / {abs(n)})"
            return f"({a} {_COMPARE.get(op, op)} {b})"
        if len(parts) == 2 and parts[0] == "Z.of_nat":
            call = defs._application_parts(defs.unparen(parts[1]))
            defs.require(
                len(call) == 2 and call[0] in {"length", "List.length"},
                "unsupported_natural_conversion",
            )
            sequence = sub(call[1])
            defs.require(isinstance(sequence, tuple), "nonfinite_list")
            return str(len(sequence))
        return super().term(t, env, depth)


def lower_pure(text, numbers, lists, modules, source, config, record):
    """Evaluate visible calls only, substituting bindings inside their arguments."""
    if not modules:
        return text
    (part,) = qcp_import.assertion_parts(text)
    # In SEP a helper can supply a cell value or predicate argument.
    # Its outermost operation is always a spatial predicate.
    spatial = qcp_import.split_top(part["spatial"], ";")
    calls = {m[1] for m in _CALL.finditer(part["pure"])}
    calls.update(
        m[1] for atom in spatial for m in _CALL.finditer(atom.partition("(")[2])
    )
    if not calls - defs.RESERVED:
        return text
    context = {}
    try:
        loaded = load_reduction(modules, source, config, context, {}, pure=True)
    except Unsupported as exc:
        # The native finite-term interpreter remains responsible for calls
        # outside this fragment. No partial definition environment is used.
        record["pure_context_error"] = str(exc)
        return text
    helpers = {
        k
        for k in loaded.visible
        if loaded.defs[k].result not in {"opaque", "Assertion"}
    }
    if not calls.intersection(helpers):
        return text
    defs.require(not _PRIMITIVES.intersection(loaded.defs), "shadowed_pure_primitive")
    locals_ = set(qcp_import.existential_names(part))
    bound = numbers.keys() | lists.keys()
    defs.require(
        not (bound & locals_ or (bound | locals_) & helpers), "shadowed_pure_binder"
    )
    defs.require(
        not re.search(r"\b(?:forall|exists)\b", part["pure"]), "nested_pure_binder"
    )
    red = _Pure(loaded.defs, {}, loaded.visible)
    subst = {k: f"({v})" for k, v in numbers.items()}
    subst.update(
        {
            k: defs.native_list(list(map(str, v)))
            for k, v in lists.items()
            if v is not None
        }
    )

    def rewrite(section, start=0):
        result = []
        pos = 0
        for match in _CALL.finditer(section, start):
            if match.start() < pos or match[1] not in helpers:
                continue
            result.append(section[pos : match.start()])
            _, pos = core._consume_balanced(section, match.end() - 1, "(", ")")
            call = re.sub(
                r"\b[A-Za-z_]\w*\b",
                lambda m: subst.get(m[0], m[0]),
                section[match.start() : pos],
            )
            result.append(defs.lower_native_helpers(red, call))
        return "".join(result) + section[pos:]

    try:
        pure = rewrite(part["pure"])
        cells = part["spatial"]
        if any(_CALL.search(atom.partition("(")[2]) for atom in spatial):
            cells = "; ".join(rewrite(atom, atom.find("(") + 1) for atom in spatial)
    except (core.JobError, RecursionError) as exc:
        raise Unsupported("invalid_pure_application") from exc
    hashes = record.setdefault("definitions", {})
    for name, digest in context["definitions"].items():
        defs.require(
            hashes.setdefault(name, digest) == digest,
            "definition_dependency_hash_mismatch",
        )
    record["pure_context"] = context["definition_context"]
    record["pure_expanded"] = sorted(set(record.get("pure_expanded", ())) | red.used)
    return (
        text[: part.start("pure")]
        + pure
        + text[part.end("pure") : part.start("spatial")]
        + cells
        + text[part.end("spatial") :]
    )
