"""Concrete models of every disjunct of a supported original modular parent.

Ground C address expressions are shared uninterpreted constants. Candidate
layouts are checked for type, alignment and separation; those checks restrict
the countermodel search, rather than adding axioms to the original obligation.
"""
import hashlib
import re
import time
from pathlib import Path

import z3

from .auto_definitions import (
    Branch, ID, RESERVED, TYPES, Reduction, definitions_for, frozen_bytes,
    require, split_operator, unparen, write_branch,
)
from .auto_frame_evidence import _array_with_default
from .auto_parent_evidence import _PARENT_RUNTIME, _ExactAssertions
from .certificates import strip_comments
from .core import JobError, _C_COMMENT_PATTERN, _consume_balanced, _function_specs
from .rocq_predicates import _application_parts
from tools.finite_spatial_smt import qcp_import as qcp
from tools.finite_spatial_smt.finite_spatial_smt import Unsupported, encode, type_info

# These definitions bind the builtin array modules to the same byte stores as
# the diagnostic encoder. No user-defined predicate is recognized by its name.
_ARRAY_RUNTIME = {
    "ArrayLib.v": "61ea8eae89d837d37c249abe59d313354369a7579f57b71ab9e56b0459273480",
    "ArrayLibCore.v": "d1c3f069fd9c3602ce52178014b929b5706d890835ba6573a3510ccccaa67535",
}


def _code(text):
    return re.sub(_C_COMMENT_PATTERN, lambda m: "\n" * m[0].count("\n"), text, flags=re.S)


def _objects(case, function, source, bits):
    """A checked straight-line, acyclic, parameterless entry fragment.

    This only gates execution reachability. The original parent and its guards
    supply the actual values; C array initializer values are never assumed.
    """
    from pycparser import c_ast, c_parser, plyparser

    directories = [Path(case["generated_source"]).parent]
    args = case.get("command", [])
    for i, arg in enumerate(args):
        if arg == "-I" and i + 1 < len(args):
            directories.append(Path(args[i + 1]))
        elif arg.startswith("-I") and len(arg) > 2:
            directories.append(Path(arg[2:]))
    directories.append(Path(case["vc"]["qcip_root"]) / "QCP_examples/QCP_demos_human")
    includes = re.findall(r'(?m)^\s*#\s*include\s*"([^"\n]+)"\s*$', source)
    for name in includes:
        header = next((d / name for d in directories if (d / name).is_file()), None)
        # This fragment permits annotation-only C headers. A macro, typedef or
        # function body cannot silently disappear during source parsing.
        require(header is not None and not _code(header.read_text()).strip(),
                "non_annotation_c_header")
    text = re.sub(r'(?m)^\s*#\s*include\s*"[^"\n]+"[^\S\n]*$', "", _code(source))
    require("#" not in text, "unsupported_c_preprocessor")
    try:
        tree = c_parser.CParser().parse(text)
    except plyparser.ParseError as error:
        raise Unsupported("unsupported_c_fragment") from error
    functions = {}
    declared = set()
    for node in tree.ext:
        if isinstance(node, c_ast.FuncDef):
            require(node.decl.name not in functions, "duplicate_c_function")
            functions[node.decl.name] = node
            declared.add(node.decl.name)
        else:
            require(isinstance(node, c_ast.Decl) and isinstance(node.type, c_ast.FuncDecl),
                    "unsupported_c_global")
            declared.add(node.name)
    require(function in functions, "missing_c_function")
    selected = functions[function]
    params = selected.decl.type.args
    require(params is None or (len(params.params) == 1
            and isinstance(params.params[0], c_ast.Typename)
            and isinstance(params.params[0].type, c_ast.TypeDecl)
            and isinstance(params.params[0].type.type, c_ast.IdentifierType)
            and params.params[0].type.type.names == ["void"]), "entry_parameters_require_binding_bridge")
    allowed = {
        "FuncDef", "Decl", "FuncDecl", "ParamList", "Typename", "TypeDecl",
        "IdentifierType", "PtrDecl", "ArrayDecl", "Compound", "InitList",
        "ArrayRef", "ID", "Constant", "BinaryOp", "UnaryOp", "Assignment",
        "FuncCall", "ExprList", "Return", "EmptyStatement", "Cast",
    }
    calls = {}
    def object_type(node):
        if isinstance(node, c_ast.PtrDecl):
            # Aggregate pointers are not aggregate by-value objects, but their
            # pointed type still must belong to this elementary C fragment.
            object_type(node.type)
            return bits // 8, bits // 8
        if isinstance(node, c_ast.ArrayDecl):
            require(isinstance(node.dim, c_ast.Constant) and node.dim.type == "int",
                    "nonconstant_c_array")
            count = int(node.dim.value, 0)
            require(0 < count <= 128, "c_array_budget")
            width, align = object_type(node.type)
            require(width * count <= 512, "c_object_budget")
            return width * count, align
        require(isinstance(node, c_ast.TypeDecl) and isinstance(node.type, c_ast.IdentifierType),
                "unsupported_c_object")
        names = node.type.names
        types = {
            ("int",): "i32", ("signed",): "i32", ("signed", "int"): "i32",
            ("unsigned",): "u32", ("unsigned", "int"): "u32",
            ("char",): "i8", ("signed", "char"): "i8", ("unsigned", "char"): "u8",
            ("short",): "i16", ("short", "int"): "i16",
            ("unsigned", "short"): "u16", ("unsigned", "short", "int"): "u16",
            ("long", "long"): "i64", ("long", "long", "int"): "i64",
            ("unsigned", "long", "long"): "u64",
            ("unsigned", "long", "long", "int"): "u64",
        }
        require(tuple(names) in types, "unsupported_c_scalar")
        info = type_info(types[tuple(names)], bits)
        return info.size, info.alignment
    objects = {}
    for name, fn in functions.items():
        uses = set()
        locals_ = set()
        def visit(node):
            require(type(node).__name__ in allowed, "unwitnessed_c_control_flow_or_type")
            if isinstance(node, c_ast.Compound):
                require(node is fn.body, "nested_c_scope")
            if isinstance(node, c_ast.FuncCall):
                require(isinstance(node.name, c_ast.ID) and node.name.name in declared,
                        "unbound_or_indirect_c_call")
                require(_function_specs(source, node.name.name), "unbound_c_contract")
                uses.add(node.name.name)
            if isinstance(node, c_ast.BinaryOp):
                require(node.op not in ("&&", "||"), "short_circuit_c_path")
            if isinstance(node, c_ast.Constant):
                require(node.type != "string", "unsupported_c_string")
            if isinstance(node, c_ast.Decl) and not isinstance(node.type, c_ast.FuncDecl):
                require(not node.storage and node.name not in locals_, "ambiguous_c_object")
                locals_.add(node.name)
                shape = object_type(node.type)
                if name == function:
                    objects[node.name] = shape
            for _, child in node.children():
                visit(child)
        visit(fn.body)
        calls[name] = uses & functions.keys()
    pending = calls
    while pending:
        leaves = {n for n, children in pending.items() if not children}
        require(leaves, "recursive_c_path")
        pending = {n: children - leaves for n, children in pending.items() if n not in leaves}
    require(len(objects) <= 128, "c_object_count_budget")
    return objects


def _texts(goal, root, layout):
    name = root.removeprefix("proof_of_")
    clean = strip_comments(goal)
    prefix = clean.split("Definition " + name + " :=", 1)[0]
    commands = [" ".join(c.split()) for c in re.split(r"\.(?=\s|$)", prefix) if c.strip()]
    require(commands[:4] == [
        "From SimpleC.Verification Require Import VCPrelude",
        "Import " + layout["memory_rules"], "Local Open Scope sac", "Local Open Scope Z_scope",
    ], "unbound_original_notation")
    for prior in commands[4:]:
        decl = re.match(r"Definition (\w+)\s*:=", prior)
        require(decl and decl[1] not in RESERVED | set(qcp.ARRAYS)
                | {"unsigned_last_nbits"}, "unbound_original_command")
    bodies = re.findall(r"^Definition\s+" + re.escape(name) + r"\s*:=\s*(.*?)\.(?=\s|$)",
                        clean, re.M | re.S)
    require(len(bodies) == 1, "unbound_original_parent")
    arms = re.split(r"(?m)^\)\s*\\/\s*\(\s*$", bodies[0].strip())
    require(2 <= len(arms) <= 16 and arms[0].startswith("(") and arms[-1].endswith(")"),
            "unsupported_original_parent")
    arms[0], arms[-1] = arms[0][1:], arms[-1][:-1]
    result = []
    for arm in arms:
        arm = unparen(arm)
        require(arm.startswith("forall ") and r"\/" not in arm, "unsupported_original_arm")
        pair = split_operator(arm[7:], ",")
        require(pair is not None, "missing_original_binders")
        result.append(pair)
    return result


class _OriginalAssertions(_ExactAssertions):
    def __init__(self, layout, objects, addresses):
        super().__init__(layout, None)
        self.objects = objects
        self.addresses = addresses

    def term(self, text, env, depth):
        text = unparen(text)
        local = re.fullmatch(r'&\(\s*"(' + ID + r'_spec_\d+)"\s*\)', text)
        if local:
            name = re.fullmatch(r"(" + ID + r")_spec_\d+", local[1])[1]
            require(name in self.objects, "unbound_original_local_address")
            if local[1] not in self.addresses:
                self.addresses[local[1]] = ("tespec_parent_addr_" + str(len(self.addresses)), name)
            return self.addresses[local[1]][0]
        return super().term(text, env, depth)

    def formula(self, text, env, depth, lists=frozenset()):
        text = unparen(text)
        if text.startswith("EX ") or any(split_operator(text, op, stop_at_binder=True)
                                         for op in ("&&", "**", "||")):
            return Reduction.formula(self, text, env, depth, lists)
        cell = re.fullmatch(r"(.+?)\s*#\s*(" + "|".join(TYPES) + r")\s*\|->\s*(.+)", text)
        if cell:
            address = self.term(cell[1], env, depth + 1)
            owner = next((name for symbol, name in self.addresses.values() if symbol == address), None)
            require(owner is not None, "resource_without_c_object_bridge")
            width = type_info(qcp.scalar_type(TYPES[cell[2]]), self.layout["architecture_bits"]).size
            require(width <= self.objects[owner][0], "cell_outside_c_object")
            if cell[3].strip() == "_":
                atom = f"has_permission({address}, {TYPES[cell[2]]})"
            else:
                value = self.term(cell[3], env, depth + 1)
                require(isinstance(value, str), "noninteger_original_cell")
                atom = f"store({address}, {value}, {TYPES[cell[2]]})"
            return [Branch([], [atom], [], True)]
        parts = _application_parts(text)
        if parts and "." in parts[0] and parts[0].split(".")[0] in qcp.ARRAYS:
            values = [self.term(t, env, depth + 1) for t in parts[1:]]
            def native(value):
                if isinstance(value, str):
                    return value
                result = "nil{Z_1}"
                for item in reversed(value):
                    result = f"cons{{Z_1}}({item}, {result})"
                return result
            atom = parts[0] + " (" + ", ".join(native(v) for v in values) + ")"
            # Validate arity, exact list length and every builtin operation
            # with the existing importer; unsupported methods stay unknown.
            parsed = qcp.spatial(atom)
            owner = next((name for symbol, name in self.addresses.values() if symbol == values[0]), None)
            require(owner is not None, "array_without_c_object_bridge")
            for resource in parsed if isinstance(parsed, list) else [parsed]:
                width = type_info(resource["type"], self.layout["architecture_bits"]).size
                start = resource.get("start", 0)
                require(start >= 0 and (start + resource["length"]) * width <= self.objects[owner][0],
                        "array_outside_c_object")
            return [Branch([], [atom], [], True)]
        return super().formula(text, env, depth, lists)


def _binders(header):
    result = []
    names = set()
    while header:
        binder, end = _consume_balanced(header, 0, "(", ")")
        header = header[end:].strip()
        symbol, colon, annotation = binder.partition(":")
        symbol, annotation = symbol.strip(), annotation.strip()
        require(colon and re.fullmatch(ID, symbol) and symbol not in names
                and symbol not in RESERVED and not symbol.startswith(("tespec_", "__fsm_")),
                "unsupported_original_binder")
        names.add(symbol)
        if annotation == "Z":
            kind = "Z"
        elif re.fullmatch(r"\(?@?list\s+Z\)?", annotation):
            kind = "list Z"
        else:
            require(re.fullmatch(r"PreH\d+", symbol), "unsupported_original_guard")
            kind = "guard"
        result.append((symbol, kind, annotation))
    return result


def _hints(text, names, lengths):
    text = unparen(text)
    for op in ("&&", "**", "||"):
        split = split_operator(text, op)
        if split:
            for child in split:
                _hints(child, names, lengths)
            return
    parts = _application_parts(text)
    if len(parts) == 4 and parts[0] in {m + ".full" for m in qcp.ARRAYS}:
        name, length = unparen(parts[3]), unparen(parts[2])
        if name in names and re.fullmatch(r"\d{1,3}", length):
            n = int(length)
            require(n <= 128, "parent_list_budget")
            require(name not in lengths or lengths[name] == n, "inconsistent_parent_list_lengths")
            lengths[name] = n


def refute_original_parent(case, function, goal, root, kind, timeout_ms):
    """Return only a replayed countermodel of every original disjunct.

    Each disjunct may use its own heap. Common scalar/list witnesses and ground
    address terms are shared, which is a sufficient, conservative restriction.
    """
    started = time.monotonic()
    def remaining():
        return max(0, int(timeout_ms - 1000 * (time.monotonic() - started)))
    try:
        require(kind == "entailment" and case.get("execution_strategy") == "modular"
                and case.get("scope") == "execution" and case.get("execution_completed") is True
                and case.get("precondition_result") == "SAT"
                and case.get("phases", {}).get("safety") == "PASS", "unsupported_execution_context")
        records = case["vc_results"]
        owners = [i for i, r in enumerate(records) if root.removeprefix("proof_of_") in {n.removeprefix("proof_of_") for n in r.get("proof_roots", [])}]
        require(len(owners) == 1 and records[owners[0]]["status"] == "INVALID"
                and all(r["status"] == "VALID" for r in records[:owners[0]]),
                "unwitnessed_execution_prefix")
        vc = case["vc"]
        require(hashlib.sha256(goal.encode()).hexdigest() == vc["immutable_sha256"]["goal"],
                "original_goal_changed")
        defs, layout, _ = definitions_for(case)
        require(not defs and layout["architecture_bits"] == 32 and layout["memory_rules"] == "naive_C_Rules",
                "unsupported_original_environment")
        lib = Path(vc["qcip_root"]) / "SeparationLogic/SeparationLogic"
        for filename, digest in (_PARENT_RUNTIME | _ARRAY_RUNTIME).items():
            frozen_bytes(lib / filename, digest)
        source = frozen_bytes(case["generated_source"], case["generated_source_sha256"]).decode()
        entry_specs = _function_specs(source, function)
        require(len(entry_specs) == 1
                and re.fullmatch(r"\s*Require\s+emp\s+Ensure\b.*", entry_specs[0].body, re.S)
                and not case.get("arguments") and not case.get("bindings")
                and not case.get("type_bindings"), "entry_inputs_require_binding_bridge")
        objects = _objects(case, function, source, layout["architecture_bits"])
        record = records[owners[0]]
        native_locals = {}
        for side in ("path", "goal"):
            for part in qcp.assertion_parts(record[side]):
                for name, (value, _) in qcp.local_bindings(part).items():
                    match = re.fullmatch(re.escape(name) + r"_(\d+)_addr", value)
                    require(match is not None, "unsupported_native_local_identity")
                    identity = name + "_spec_" + match[1]
                    require(name not in native_locals or native_locals[name] == identity,
                            "ambiguous_native_local_scope")
                    native_locals[name] = identity
        arms = _texts(goal, root, layout)
        binders = [_binders(header) for header, _ in arms]
        signature = [(name, kind) for name, kind, _ in binders[0] if kind != "guard"]
        require(all([(name, kind) for name, kind, _ in b if kind != "guard"] == signature for b in binders),
                "incompatible_parent_binders")
        list_names = {n for n, k in signature if k == "list Z"}
        lengths = {}
        for _, formula in arms:
            _hints(formula, list_names, lengths)
        env = {n: n for n, k in signature if k == "Z"}
        for index, name in enumerate(sorted(list_names)):
            env[name] = tuple(f"tespec_parent_list_{index}_{i}" for i in range(lengths.get(name, 0)))
        addresses = {}
        encoded = []
        ir_layout = {k: layout[k] for k in ("architecture_bits", "byte_order", "memory_rules")}
        for (_, formula), bs in zip(arms, binders):
            red = _OriginalAssertions(layout, objects, addresses)
            sides = split_operator(formula, "|--")
            require(sides is not None, "expected_original_entailment")
            left, = red.formula(sides[0], env, 0)
            require(left.exact, "nonexact_original_antecedent")
            left.pure.extend(red.prop(t, env, 0) for _, k, t in bs if k == "guard")
            pre, = qcp.assertions(write_branch(left))
            red.post = True
            right = red.formula(sides[1], env, 0)
            require(right and all(b.exact for b in right), "nonexact_original_consequent")
            post = qcp.assertions("".join(write_branch(b) for b in right))
            def footprint(branch):
                result = set()
                for atom in branch["spatial"]:
                    width = type_info(atom["type"], layout["architecture_bits"]).size
                    start = atom.get("start", 0) * width
                    count = atom.get("length", 1) * width
                    result.update((atom["address"], offset) for offset in range(start, start + count))
                return result
            # Missing local resources could be supplied by an erased caller
            # frame. This value-countermodel rule requires the exact same
            # named object footprint in every consequent alternative.
            require(all(footprint(pre) == footprint(branch) for branch in post),
                    "parent_value_countermodel_requires_same_object_footprint")
            encoded.append(encode({"layout": ir_layout, "mode": "exact", "pre": [pre], "post": post}))
        require(all(native_locals.get(name) == term for term, (_, name) in addresses.items()),
                "original_native_local_identity_mismatch")
        solver = z3.Solver()
        witnesses, variables = [], {}
        for index, enc in enumerate(encoded):
            private = [enc.owned, enc.initialized, enc.memory, *enc.witnesses.values()]
            subst = [(v, z3.FreshConst(v.sort(), f"parent_model_{index}")) for v in private]
            solver.add(z3.substitute(enc.query, *subst))
            variables.update(enc.variables)
            witnesses.append((enc, subst))
        # Choose a layout compatible with real elementary C objects. These
        # constraints narrow an EXISTENTIAL countermodel search, never the
        # premises of a positive proof or the original VC.
        slots = []
        for term, (symbol, name) in addresses.items():
            var = next((e.variables[symbol] for e in encoded if symbol in e.variables), None)
            require(var is not None, "unbound_address_symbol")
            width, alignment = objects[name]
            solver.add(var > 0, var + width <= 2 ** 32, var % alignment == 0)
            slots.append((term, var, width))
        require(len({name for _, name in addresses.values()}) == len(addresses),
                "ambiguous_local_scope")
        for i, (_, a, width_a) in enumerate(slots):
            for _, b, width_b in slots[:i]:
                solver.add(z3.Or(a + width_a <= b, b + width_b <= a))
        require(remaining() > 0, "parent_model_timeout")
        solver.set(timeout=max(1, remaining() // 2))
        require(solver.check() == z3.sat, "no_complete_parent_countermodel")
        model = solver.model()
        def integer(expression):
            return model.eval(expression, model_completion=True).as_long()
        replay = z3.Solver()
        replay.add(*solver.assertions())
        for var in variables.values():
            replay.add(var == integer(var))
        heaps = []
        for enc, subst in witnesses:
            owned, init, memory = [p[1] for p in subst[:3]]
            locations = sorted({integer(z3.substitute(a, *subst)) for a in enc.pre_addresses})
            heap = [[a, integer(z3.Select(memory, a)),
                     z3.is_true(model.eval(z3.Select(init, a), model_completion=True))]
                    for a in locations]
            replay.add(owned == _array_with_default(z3.BoolVal(False), ((a, z3.BoolVal(True)) for a in locations)))
            replay.add(init == _array_with_default(z3.BoolVal(False), ((a, z3.BoolVal(v)) for a, _, v in heap)))
            replay.add(memory == _array_with_default(z3.IntVal(0), ((a, z3.IntVal(v)) for a, v, _ in heap)))
            for original, renamed in subst[3:]:
                replay.add(renamed == integer(renamed))
            heaps.append(heap)
        require(remaining() > 0, "parent_model_replay_timeout")
        replay.set(timeout=remaining())
        require(replay.check() == z3.sat, "parent_countermodel_not_replayed")
        return {"root": root, "method": "original_parent_finite_model", "certificate": "NOT_CHECKED",
                "goal_sha256": vc["immutable_sha256"]["goal"],
                "scope": "original_parent_in_supported_memory_model",
                "bindings": {name: integer(v) for name, v in variables.items()},
                "list_witnesses": {name: [integer(variables[x]) if x in variables else None for x in env[name]]
                                   for name in list_names},
                "address_terms": {term: {"symbol": symbol, "c_object": name}
                                  for term, (symbol, name) in addresses.items()},
                "heaps": heaps, "all_original_disjuncts": len(arms),
                "solver_result": "sat", "concrete_replay_result": "sat",
                "smt2": solver.to_smt2(), "replay_smt2": replay.to_smt2(),
                "wall_seconds": time.monotonic() - started}
    except (Unsupported, JobError, OSError, KeyError, TypeError, ValueError, ImportError,
            RecursionError, z3.Z3Exception):
        return None
