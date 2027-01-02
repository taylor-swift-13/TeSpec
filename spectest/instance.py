"""Propose concrete inputs from Require. Proposals still need an entry check."""

from __future__ import annotations

import ast
import operator
import re
from dataclasses import replace

from .errors import JobError

MAX_LIST = 64
_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}
_CONSTANTS = {
    "INT_MAX": 2**31 - 1,
    "INT_MIN": -(2**31),
    "UINT_MAX": 2**32 - 1,
    "NULL": 0,
    "CHAR_MAX": 127,
    "CHAR_MIN": -128,
}


class NoInstance(Exception):
    """The bounded generator could not supply a fully bound candidate."""


def _parts(text, separator):
    """Split only at the current assertion level, outside strings/callbacks."""
    start = depth = 0
    for token in re.finditer(r'"(?:\\.|[^"\\])*"|[(){}\[\]]|&&|\|\||<=>|=>', text):
        op = token[0]
        if op in ("(", "{", "["):
            depth += 1
        elif op in (")", "}", "]"):
            depth -= 1
        elif not depth and op == separator:
            yield text[start : token.start()]
            start = token.end()
    yield text[start:]


def _range(decl, pointer, bits):
    if pointer:
        return 0, 2**bits - 1
    if re.search(r"\b(?:float|double|struct|union)\b|\(\s*\*", decl):
        raise NoInstance("unsupported C argument type: " + decl)
    width = (
        8
        if re.search(r"\bchar\b", decl)
        else 16
        if re.search(r"\bshort\b", decl)
        else (64 if re.search(r"\blong\s+long\b", decl) else 32)
    )
    if re.search(r"\b(?:_Bool|bool)\b", decl):
        return 0, 1
    if re.search(r"\bunsigned\b", decl):
        return 0, 2**width - 1
    return -(2 ** (width - 1)), 2 ** (width - 1) - 1


def _integer(value):
    if type(value) is int:
        return value
    if isinstance(value, str) and re.fullmatch(r"-?\d+", value):
        return int(value)
    raise JobError(
        "automatic binding accepts fixed integer or integer-list inputs only"
    )


def _structured_value(ty, signatures, dimensions=()):
    """Build a bounded ground term. Extern functions supply types, never axioms."""
    from .core import _list_element_type, _split_top_level, _strip_outer_parentheses

    fuel = 2048

    def build(kind, sizes, path, seed):
        nonlocal fuel
        fuel -= 1
        if fuel < 0 or len(path) >= 12:
            raise NoInstance("structured input exceeds the term budget")
        kind = _strip_outer_parentheses(kind)
        if kind in ("Z", "int", "nat"):
            return seed
        if kind == "bool":
            return False
        if "->" in kind or kind in ("Assertion", "Prop"):
            raise NoInstance(f"no closed value for {kind}")
        product = _split_top_level(kind, "*")
        if len(product) > 1 and "pair" in signatures:
            left = " * ".join(product[:-1])
            return {
                "ctor": "pair",
                "args": [
                    build(left, (), path + (kind,), seed),
                    build(product[-1], (), path + (kind,), seed + 1),
                ],
            }
        item = _list_element_type(kind)
        if item and len(product) == 1:
            count = sizes[0] if sizes else (0 if kind in path else 1)
            if not 0 <= count <= MAX_LIST:
                raise NoInstance("generated list dimension out of range")
            row = path and _list_element_type(path[-1]) and item == "Z"
            values = [
                build(item, sizes[1:], path + (kind,), i % 2 if row else seed + i)
                for i in range(count)
            ]
            # Nested constructor arguments have no expected type at serialization.
            return (
                {"type": kind, "value": values}
                if path and not _list_element_type(path[-1])
                else values
            )
        producers = getattr(signatures, "producers", {}).get(kind, ())
        # Prefer a nonempty constructor, then bottom out on repeated types.
        for name, args in sorted(producers, key=lambda p: -len(p[1])):
            if kind in path and args:
                continue
            try:
                terms = [
                    build(arg, (), path + (kind,), seed + j)
                    for j, arg in enumerate(args)
                ]
            except NoInstance:
                if fuel < 0:
                    raise
                continue
            return {"ctor": name, "args": terms}
        raise NoInstance(f"no finite constructor found for {kind}")

    return build(ty, dimensions, (), 1)


def _lambda(ty, args, body):
    term = "".join(f"fun _ : {arg} => " for arg in args) + body
    return {"type": ty, "rocq": f"({term})"}


def _arrow_type(name, body, require, signatures):
    """Specialize each Extern application in its own type-variable scope."""
    from .core import (
        _consume_balanced,
        _split_top_level,
        _strip_outer_parentheses,
        _with_analysis,
    )

    declared = _with_analysis(body, infer=False).values
    if declared.get(name):
        return declared[name]
    if re.search(r'\b(?:exists|forall|With)\b|\|=|"|//', require):
        return None
    types = set()
    for match in re.finditer(r"\b([A-Za-z_]\w*(?:::\w+)*)\s*\(", require):
        sig = signatures.get(match[1])
        if not sig:
            continue
        try:
            text, _ = _consume_balanced(require, match.end() - 1, "(", ")")
        except JobError:
            return None
        actuals = [_strip_outer_parentheses(t) for t in _split_top_level(text, ",")]
        if name not in actuals:
            continue
        if len(actuals) != len(sig):
            return None
        # Only direct, explicitly typed siblings pin a type parameter. A
        # same-spelled With parameter or a weak argument hint is insufficient.
        params = getattr(signatures, "parameters", {}).get(match[1], ())
        subst = {}
        for arg, formal in zip(actuals, sig):
            if not declared.get(arg):
                continue
            left, right = (re.findall(r"\w+|\S", _strip_outer_parentheses(t))
                           for t in (formal, declared[arg]))
            if len(left) != len(right):
                return None
            for a, b in zip(left, right):
                if (subst.setdefault(a, b) if a in params else a) != b:
                    return None
        for arg, formal in zip(actuals, sig):
            if arg == name:
                if any(v in params and v not in subst for v in re.findall(r"\w+", formal)):
                    return None
                types.add(re.sub(r"\w+", lambda m, env=subst: env.get(m[0], m[0]), formal))
    return types.pop() if len(types) == 1 else None


def _post_cell_witness(name, post):
    """Offer zero only when every occurrence is a direct, unshadowed typed slot."""
    from .core import _consume_balanced, _split_top_level, _strip_outer_parentheses

    if re.search(r'\b(?:exists|forall|With|Require)\b|\|=|"|//', post):
        return None
    kinds = []
    for match in re.finditer(r"(?<![\w:])data_at\s*\(", post):
        try:
            text, _ = _consume_balanced(post, match.end() - 1, "(", ")")
        except JobError:
            return None
        args = _split_top_level(text, ",")
        if len(args) == 3 and _strip_outer_parentheses(args[2]) == name:
            kinds.append(" ".join(args[1].split()))
    if len(set(kinds)) != 1 or len(kinds) != len(re.findall(rf"\b{re.escape(name)}\b", post)):
        return None
    kind = kinds[0]
    fp = {"float": "fp32", "double": "fp64", "long double": "fp128"}.get(kind)
    if fp:
        return {"type": fp, "qcp": f"{fp}(0.0)"}
    if re.fullmatch(r"(?:(?:un)?signed )?(?:char|short|int|long long)", kind):
        return 0
    return None


def _constant_function(ty, env):
    """Propose a closed lambda for a transparent, monomorphic function type."""
    from .auto_definitions import ID

    if ty not in env.function_sorts or ty not in env.exported:
        return None
    pattern = re.compile(rf"Definition {re.escape(ty)}\s*:\s*(?:Set|Type)\s*:=\s*(.+)")
    signatures = [m[1] for cmd in env.commands if (m := pattern.fullmatch(cmd))]
    if len(signatures) != 1:
        return None
    *domains, result = (s.strip() for s in signatures[0].split("->"))
    visible = {"Z"} | (env.types.keys() & env.exported)

    def sort(name):
        return env.aliases.get(name, name) if name in env.exported else name

    args = [sort(name) for name in domains]
    if not args or any(name not in visible for name in args):
        return None
    # A single nullary constructor gives a canonical *proposal*, not a
    # uniqueness claim. The original Require still has to admit this function.
    if m := re.fullmatch(rf"(option|list) ({ID})", result):
        item = sort(m[2])
        if item not in visible:
            return None
        ctor = {"option": "None", "list": "nil"}[m[1]]
        body = f"@{ctor} {item}"
    else:
        tags = env.types.get(sort(result), {})
        roots = [tag for tag, fields in tags.items() if not fields]
        if len(roots) != 1 or roots[0] not in env.exported:
            return None
        body = roots[0]
    return _lambda(ty, args, body)


def _libraries(context):
    """Resolve declarations in the same context as the observed call."""
    from .core import _source_coq_imports, qcp_annotations
    from .predicate_imports import _export_index, _normalized_commands, _provider

    signatures, path, config = context
    modules = _source_coq_imports(
        "\n".join(c[0] for c in qcp_annotations(signatures, include_line=True))
    )
    for module in modules:
        if module.startswith("Coq."):
            continue
        provider = _provider(module, path, config)
        if not provider or not provider[1]:
            raise JobError("unresolved logical import " + module)
        raw = provider[1].read_bytes()
        exports, _ = _export_index(raw)
        yield exports, _normalized_commands(raw)


def _function_candidates(unresolved, context):
    """Read only exported sort signatures. No theorem or equation is assumed."""
    from .auto_definitions import ID
    from .contract_inductive import Environment
    from .heap_encoding import Unsupported

    env = Environment()
    try:
        for exports, commands in _libraries(context):
            for cmd in commands:
                head = re.match(rf"(?:Definition|Inductive) ({ID})\s*(?::\s*(?:Set|Type)\s*)?:=", cmd)
                if head and head[1] in exports:
                    env.declare(cmd, ())
                    env.commands.append(cmd)
            env.exported.update(env.names)
    except (Unsupported, JobError, OSError, UnicodeError):
        return {}
    return {
        name: value for name, ty in unresolved.items()
        if (value := _constant_function(ty, env)) is not None
    }


def propose(
    source,
    signatures,
    function,
    case,
    bits,
    *,
    layout=None,
    trace=None,
    sample=None,
    partial=False,
    singleton=False,
    logic_context=None,
):
    from .core import (
        _c_parameters,
        _consume_balanced,
        _find_function_spec,
        _instantiate_spec_type_variables,
        _is_symbolic_binding,
        _list_element_type,
        _require_span,
        _split_top_level,
        _strip_outer_parentheses,
        _with_analysis,
    )

    try:
        import z3
    except ImportError as exc:
        raise JobError("binding inference requires z3-solver (install qcp-spectest)") from exc

    spec = _find_function_spec(source, function, case.spec)
    info = _with_analysis(spec.body, signatures)
    types = dict(case.types)
    for name, kind in info.types:
        if kind in (None, "*"):
            types.setdefault(name, "Z")
    generated = [name for name in types if name not in case.types]
    # A concrete heap fixes C storage, not erased type parameters. Use the
    # same proposed instantiation as for other partial inputs. It is recorded
    # in generated_inputs and must pass Require and the exact heap check.
    case = replace(case, types=types)
    body = _instantiate_spec_type_variables(spec.body, info.types, types)
    info = _with_analysis(body, signatures)
    start, end = _require_span(body)
    require = body[start:end]
    params = {p.name: p for p in _c_parameters(spec)}
    if case.memory is not None and any(
        k not in case.arguments or _is_symbolic_binding(case.arguments[k])
        for k in params
    ):
        raise JobError("a fixed memory binding requires complete args")
    for supplied, declared in [(case.arguments, params), (case.values, info.values)]:
        extra = supplied.keys() - declared.keys()
        if extra:
            raise JobError("unknown instance bindings: " + ", ".join(sorted(extra)))
    if info.types or params.keys() & info.values.keys():
        raise NoInstance("unresolved types or shadowed input names")
    # A private Z3 context also isolates parallel test jobs.
    ctx = z3.Context()
    opt = z3.Optimize(ctx=ctx)
    opt.set(timeout=750)
    length_hint = 3 if sample is None else max(0, sample)
    compact = sample == 0
    names, lengths, elements, defaults = {}, {}, {}, []
    explicit = {**case.arguments, **case.values}
    memory = None
    if case.memory is not None:
        from .concrete_memory import Memory, Unrepresentable

        memory = Memory.from_binding(bits, case.memory)
        missing = {k for k in info.values if k not in explicit or _is_symbolic_binding(explicit[k])}
        try:
            memory.project_global_arrays(source, require, params, info.values, missing)
        except Unrepresentable as exc:
            raise NoInstance(str(exc)) from exc
        # A measured list is not subject to the synthetic length budget.
        # Keep its origin visible and pin it before solving dependent hints.
        explicit.update(memory.bindings)
        generated.extend(memory.bindings)
    lists, indexed, literals, fp_hints = set(), set(), {}, {}
    if memory is not None:
        for key in missing - memory.bindings.keys():
            if "->" not in (info.values[key] or ""):
                continue
            arrow = _arrow_type(key, body, require, signatures)
            if not arrow:
                continue
            *args, result = _split_top_level(_strip_outer_parentheses(arrow), "->")
            leaf = {"Z": "0", "bool": "false", "nat": "O", "Assertion": "emp"}.get(result)
            if args and leaf and set(args) <= {"Z", "bool", "nat"}:
                literals[key] = _lambda(" -> ".join([*args, result]), args, leaf)
        # For a new higher-order candidate on an empty heap, prefer the
        # smallest sequence. Length constraints and observed cells take priority.
        if literals and not memory.cells and sample is None:
            length_hint = 0
    structured, shapes = {}, {}
    pointers = []
    addresses = set(
        re.findall(
            r"\b(?:\w+Array::\w+|data_at|undef_data_at|store(?:_\w+)?)\s*\(\s*(\w+)\s*,",
            require,
        )
    )
    addresses.update(re.findall(r"\*\s*\)\s*([A-Za-z_]\w*)\b", require))
    for i, name in enumerate([*params, *info.values]):
        fixed = name in explicit and not _is_symbolic_binding(explicit[name])
        if not fixed:
            generated.append(name)
        if name in params:
            p = params[name]
            if not (fixed and p.pointer_like) and re.search(
                r"\(\s*\*|\blong\s+double\b|\b__int128\b|\b_BitInt\b", p.declaration
            ):
                raise NoInstance(f"unsupported automatic C type: {p.declaration}")
            fp = re.search(r"\b(float|double)\b", p.declaration)
            if fp and not p.pointer_like:
                ty = "fp32" if fp[1] == "float" else "fp64"
                x = explicit[name] if fixed else float(i + 1)
                if type(x) not in (float, int) and not (
                    isinstance(x, str)
                    and re.fullmatch(
                        ty + r"\(\s*[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\s*\)",
                        x,
                    )
                ):
                    raise JobError(f"{name} requires a numeric {ty} value")
                literals[name] = x
                if not fixed:
                    # Small integer samples are exactly representable at both
                    # precisions. Only compare candidates, never approximate FP arithmetic.
                    hint = fp_hints[name] = z3.Int("fp_sample_" + name, ctx)
                    opt.add(hint >= -1024, hint <= 1024)
                    defaults.append(hint == i + 1)
                continue
            if (
                fixed
                and not p.pointer_like
                and re.search(r"\bstruct\s+", p.declaration)
            ):
                lo, hi = 0, 2**bits - 1
            else:
                lo, hi = _range(p.declaration, p.pointer_like, bits)
            default = (i + 1) * 4096 if p.pointer_like else 1
            if (compact and p.declaration.count("*") < 2) or (
                sample == -1 and not p.pointer_like
            ):
                default = 0
        else:
            ty = info.values[name]
            if name in literals:
                continue
            if (
                fixed
                and isinstance(explicit[name], dict)
                and ("qcp" in explicit[name] or "rocq" in explicit[name])
            ):
                continue
            # An observed entry carries no evidence for the domain of an
            # untyped ghost absent from Require. Inventing a Z here can make
            # a well-typed source fail to type-check after specialization.
            if (
                case.memory is not None
                and not fixed
                and ty is None
                and not re.search(rf"\b{re.escape(name)}\b", require)
            ):
                witness = _post_cell_witness(name, body[end:])
                if witness is not None:
                    literals[name] = witness
                    continue
                raise NoInstance(f"untyped With variable absent from Require: {name}")
            if ty == "option Z" and not fixed:
                some = re.search(
                    rf"\b{re.escape(name)}\s*==\s*Some\(\s*(-?\d+)\s*\)", require
                )
                literals[name] = (
                    {"ctor": "Some", "type_args": ["Z"], "args": [int(some[1])]}
                    if some
                    else {"ctor": "None", "type_args": ["Z"]}
                )
                continue
            item = _list_element_type(ty)
            if item and len(_split_top_level(ty, "*")) == 1:
                if fixed and (
                    not isinstance(explicit[name], list)
                    or any(isinstance(v, (list, dict)) for v in explicit[name])
                ):
                    # Keep QCP constructors verbatim. Only JSON lists provide SMT hints.
                    continue
                lists.add(name)
                lengths[name] = z3.Int("length_" + name, ctx)
                if item in ("Z", "int", "nat", "A"):
                    elements[name] = z3.Array(
                        "cells_" + name, z3.IntSort(ctx), z3.IntSort(ctx)
                    )
                elif not fixed:
                    structured[name] = ty
                if fixed:
                    seq = explicit[name]
                    opt.add(lengths[name] == len(seq))
                    if name in elements:
                        for idx, item in enumerate(seq):
                            opt.add(elements[name][idx] == _integer(item))
                else:
                    opt.add(lengths[name] >= 0, lengths[name] <= MAX_LIST)
                    opt.add_soft(lengths[name] == length_hint, weight=2)
                continue
            if ty not in (None, "Z", "int", "nat"):
                if fixed:
                    continue
                structured[name] = ty
                continue
            lo, hi = (0 if ty == "nat" else -(2**63)), 2**64 - 1
            if name in addresses:
                lo, hi = 0, 2**bits - 1
            default = (i + 1) * 4096 if name in addresses else i - len(params) + 1
        var = names[name] = z3.Int("input_" + name, ctx)
        if (name in params and params[name].pointer_like) or name in addresses:
            pointers.append(var)
            if not fixed:
                defaults.append(var % 4 == 0)
                if not compact:
                    defaults.append(var > 0)
        if fixed:
            value = _integer(explicit[name])
            if name in params and not lo <= value <= hi:
                raise JobError(f"C argument {name} is outside its type range")
            opt.add(var == value)
        else:
            opt.add(var >= lo, var <= hi)
            defaults.append(var == default)

    # A struct parameter is transported by the address of its private copy.
    # Use the captured fields in pure arithmetic, before choosing With values.
    fields, aliases, relations, lookups = {}, {}, [], []
    if memory is not None:
        from .record_values import projections

        if not generated:
            if trace is not None:
                trace["memory"] = memory
            return replace(case, spec=spec.name), generated
        fields = projections(layout, params, explicit, memory)

    def term(t):
        if fields and isinstance(t, (ast.Attribute, ast.Subscript)):
            path = ast.unparse(t)
            if path in fields:
                return z3.IntVal(fields[path][1], ctx)
        if isinstance(t, ast.Name):
            if t.id in names:
                return names[t.id]
            return z3.IntVal(_CONSTANTS[t.id], ctx)
        if isinstance(t, ast.Constant) and type(t.value) is int:
            return z3.IntVal(t.value, ctx)
        if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.USub):
            return -term(t.operand)
        if isinstance(t, ast.BinOp):
            return _OPS[type(t.op)](term(t.left), term(t.right))
        if isinstance(t, ast.Compare) and len(t.ops) == 1:
            return _OPS[type(t.ops[0])](term(t.left), term(t.comparators[0]))
        if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name):
            indexed.add(t.value.id)
            return elements[t.value.id][term(t.slice)]
        if isinstance(t, ast.Call) and isinstance(t.func, ast.Name):
            if (
                t.func.id in ("Zlength", "string_length")
                and len(t.args) == 1
                and isinstance(t.args[0], ast.Name)
            ):
                return lengths[t.args[0].id]
            if (
                t.func.id == "Znth"
                and len(t.args) == 3
                and isinstance(t.args[1], ast.Name)
            ):
                indexed.add(t.args[1].id)
                return elements[t.args[1].id][term(t.args[0])]
        raise ValueError

    def hints(expr, conjunct=True):
        # Never evaluate source text. Unknown predicates weaken proposals only;
        # the complete original expression is always checked by the executor.
        expr = _strip_outer_parentheses(expr)
        # Quantified witnesses are not C inputs. Only use the other
        # conjuncts when the binder cannot shadow a known free name.
        quantified = re.fullmatch(r"exists\s+([a-zA-Z_]\w*)\s*,(.*)", expr, re.DOTALL)
        if quantified and quantified[1] not in names.keys() | lengths.keys():
            return hints(quantified[2], conjunct)
        if re.match(r"(?:exists|forall)\b", expr) or (
            "=>" in expr
            and any(len(list(_parts(expr, op))) > 1 for op in ("=>", "<=>"))
        ):
            return z3.BoolVal(True, ctx)
        for op, combine in (("||", z3.Or), ("&&", z3.And)):
            parts = list(_parts(expr, op))
            if len(parts) > 1:
                return combine(*[hints(p, conjunct and op == "&&") for p in parts])
        try:
            node = ast.parse(" ".join(expr.split()), mode="eval").body
            if (
                memory is not None and logic_context is not None and conjunct
                and isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and not node.keywords and all(isinstance(x, ast.Name) for x in node.args)
            ):
                relations.append((node.func.id, tuple(x.id for x in node.args)))
            if (
                isinstance(node, ast.Compare)
                and len(node.ops) == 1
                and isinstance(node.left, ast.Name)
                and isinstance(node.comparators[0], ast.Name)
                and node.left.id in fp_hints
                and node.comparators[0].id in fp_hints
            ):
                return _OPS[type(node.ops[0])](
                    fp_hints[node.left.id], fp_hints[node.comparators[0].id]
                )
            if (
                memory is not None and conjunct and isinstance(node, ast.Compare)
                and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq)
                and any(isinstance(n, (ast.Subscript, ast.Call)) for n in (node.left, *node.comparators))
            ):
                lookups.append(node)
            result = term(node)
            if z3.is_bool(result):
                if (fields and conjunct and isinstance(node, ast.Compare)
                        and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq)):
                    left, right = node.left, node.comparators[0]
                    for var, projection in ((left, right), (right, left)):
                        if isinstance(var, ast.Name) and var.id in generated:
                            source = fields.get(ast.unparse(projection))
                            if source is not None:
                                aliases.setdefault(var.id, []).append(source[0])
                return result
        except (ValueError, KeyError, SyntaxError, TypeError, z3.Z3Exception):
            pass
        return z3.BoolVal(True, ctx)

    try:
        opt.add(hints(require))
    except RecursionError as exc:
        raise NoInstance("Require nesting exceeds the input generator limit") from exc
    # Builtin full arrays link their logical length to their storage extent.
    for match in re.finditer(r"\b\w+Array\d*::(full|full_shape)\s*\(", require):
        args, _ = _consume_balanced(require, match.end() - 1, "(", ")")
        parts = _split_top_level(args, ",")
        if match[1] == "full_shape":
            if len(parts) == 2 and parts[1] in names:
                opt.add_soft(names[parts[1]] == length_hint, weight=2)
            continue
        if sample is not None and len(parts) == 3:
            terminated = re.fullmatch(
                r"app\(\s*(\w+)\s*,\s*cons\(\s*0\s*,\s*nil\s*\)\s*\)", parts[-1].strip()
            )
            if terminated and terminated[1] in lengths:
                try:
                    dim = term(ast.parse(parts[1].strip(), mode="eval").body)
                    opt.add_soft(lengths[terminated[1]] + 1 == dim, weight=5)
                except (ValueError, KeyError, SyntaxError, TypeError, z3.Z3Exception):
                    pass
        if len(parts) < 3 or parts[-1] not in lengths:
            continue
        seq = parts[-1]
        try:
            dims = [term(ast.parse(p.strip(), mode="eval").body) for p in parts[1:-1]]
        except (ValueError, KeyError, SyntaxError, TypeError, z3.Z3Exception):
            continue
        if all(z3.is_int(d) for d in dims):
            opt.add_soft(lengths[seq] == dims[0], weight=4)
            shapes[seq] = dims[1:]
    for constraint in defaults:
        opt.add_soft(constraint)
    if len(pointers) > 1 and not compact:
        opt.add_soft(z3.Distinct(*pointers), weight=4)
    if singleton:
        if not lengths:
            raise NoInstance("no sequence to shrink")
        for name, size in lengths.items():
            if name in generated:
                opt.add(size == 1)
        for name, expr in names.items():
            if name in generated and name in params and not params[name].pointer_like:
                opt.add(expr >= 0, expr <= 1)
    if not generated:
        # Fully resolved binds must replay through the same heap check. A
        # fixed input never goes through Optimize or gets substituted.
        if trace is not None:
            from .concrete_memory import plan

            trace["memory"] = plan(
                require,
                params,
                case.arguments,
                info.values,
                signatures,
                layout,
                {k: _integer(explicit[k]) for k in names},
                {k: len(explicit[k]) for k in lengths},
                lambda k, i: _integer(explicit[k][i]),
                set(),
                bits,
            )
        return replace(case, spec=spec.name), generated
    result = opt.check()
    if result == z3.unknown:
        # A busy host can interrupt optimization before the first model.
        # Retry once with the same constraints, bounds and preferences.
        opt.set(timeout=1500)
        result = opt.check()
    if result == z3.unknown:
        raise NoInstance("Require optimizer inconclusive: " + opt.reason_unknown())
    if result != z3.sat:
        raise NoInstance("no candidate within the Require generator bounds")
    model = opt.model()

    def read(expr):
        return model.eval(expr, model_completion=True).as_long()

    def value(name):
        if name not in generated:
            return explicit[name]
        if name in fp_hints:
            return float(read(fp_hints[name]))
        if name in literals:
            return literals[name]
        if name in structured:
            dims = [read(lengths[name])] if name in lengths else []
            dims.extend(read(d) for d in shapes.get(name, ()))
            return _structured_value(structured[name], signatures, dims)
        if name not in lists:
            return read(names[name])
        length = read(lengths[name])
        if not 0 <= length <= MAX_LIST:
            raise NoInstance("generated list length out of range")
        if name not in indexed:
            return list(range(1, length + 1))
        return [read(elements[name][i]) for i in range(length)]

    args = {k: value(k) for k in params}
    from .concrete_memory import plan

    for name, sources in aliases.items():
        memory.bind(name, sources, value(name))

    def element(name, index):
        if name in explicit and name not in generated:
            seq = explicit[name]
            if not isinstance(seq, list) or index >= len(seq):
                raise KeyError("explicit sequence length")
            return _integer(seq[index])
        if name in indexed and name in elements:
            return read(elements[name][index])
        return index + 1 if sample is None else max(0, sample)

    heap = plan(
        require,
        params,
        args,
        info.values,
        signatures,
        layout,
        {k: read(v) for k, v in names.items()},
        {k: read(v) for k, v in lengths.items()},
        element,
        set(generated),
        bits,
        compact=compact,
        header_shape={1: "split", 2: "sentinel"}.get(sample, "endpoints"),
        memory=memory,
    )
    # Other logical inputs may depend on a projected cell, length or element.
    # Re-solve the pure hints with these observations pinned. They remain
    # proposals until QCP accepts the original Require on the very same heap.
    suggested = {}
    if memory is not None and set(generated) - heap.bindings.keys():
        facts = []
        for name, observed in heap.bindings.items():
            if name in names and type(observed) is int:
                facts.append(names[name] == observed)
            if name in lengths and isinstance(observed, list):
                facts.append(lengths[name] == len(observed))
                if name in elements:
                    facts.extend(
                        elements[name][i] == x
                        for i, x in enumerate(observed)
                        if type(x) is int
                    )
        if facts:
            opt.add(*facts)
            if opt.check() != z3.sat:
                raise NoInstance("could not reconcile Require with the observed heap")
            model = opt.model()
        # Join small per-relation tables on shared scalars, subject to the
        # same arithmetic and observations. No product of candidate tuples.
        missing = (set(generated) & names.keys()) - heap.bindings.keys()
        if missing and (relations or lookups):
            from .entry_witness import tables

            observed = heap.bindings | {
                k: v for k, v in explicit.items() if k not in generated
            }
            choices = []
            for rows in tables(
                _libraries(logic_context), relations, observed, missing, MAX_LIST,
                lookups=lookups,
            ):
                choices.append(z3.Or([
                    z3.And([names[k] == v for k, v in row.items()]) for row in rows
                ]))
            if any(not z3.is_true(model.eval(c)) for c in choices):
                opt.add(*choices)
                if opt.check() == z3.sat:
                    refined = opt.model()
                    suggested = {k: refined.eval(names[k]).as_long() for k in missing}
    if trace is not None:
        trace["memory"] = heap
    bindings = {}
    functions = None
    for k in info.values:
        try:
            bindings[k] = heap.bindings[k] if k in heap.bindings else value(k)
        except NoInstance:
            if case.memory is not None and logic_context is not None and k in generated:
                if functions is None:
                    functions = _function_candidates(info.values, logic_context)
                if k in functions:
                    bindings[k] = functions[k]
                    continue
            if not partial or trace is None:
                raise
            trace.setdefault("unresolved", []).append(k)
    # Propose terms only for missing logical inputs read from fixed memory.
    # Keep supplied values, including signed zero, exactly as provided.
    if memory is not None:
        for k in generated:
            if (
                k not in info.values
                or k in explicit
                or not isinstance(heap.bindings.get(k), list)
            ):
                continue
            elem = _list_element_type(info.values[k])
            if elem in ("fp32", "fp64"):
                from .ieee_witness import observed

                if witness := observed(heap, k, elem):
                    bindings[k] = witness
    if suggested:
        if trace is not None:
            trace["fallback"] = bindings
        bindings = bindings | suggested
    return replace(case, arguments=args, values=bindings, spec=spec.name), generated


def _effect_guards(calls, records):
    """Every deferred precondition and postcondition owns a distinct QCP VC."""
    pending, used = [], set()
    for call in calls:
        counts = [call.get(k) for k in ("consumed", "returned", "created")]
        if any(type(n) is not int or n < 0 for n in counts) or counts[1] > counts[0]:
            raise JobError("invalid external call resource counts")
        kind = call.get("validation")
        dual = kind in ("borrow+post", "require+post")
        if (
            kind not in ("local", "borrow", "require", "post", "borrow+post", "require+post")
            or ("guard_vc" in call) != (kind != "local")
            or ("post_guard_vc" in call) != dual
            or (kind in ("borrow", "borrow+post") and
                (not counts[0] or counts[0] != counts[1] or counts[2]))
        ):
            raise JobError("unbound external call obligation")
        for field in ("guard_vc", "post_guard_vc"):
            if field not in call:
                continue
            i = call[field]
            if (
                type(i) is not int
                or not 0 <= i < len(records)
                or i in used
                or records[i].get("kind") != "partial_solve"
            ):
                raise JobError("unbound external call obligation")
            # A pure call consumes no cells. Its deferred Require must
            # be the binding proposal VC, never an unrelated pure root.
            if (field == "guard_vc" and kind in ("require", "require+post")
                    and not counts[0] and records[i].get("binding_guard") is not True):
                raise JobError("unbound external call obligation")
            used.add(i)
            if records[i]["status"] != "VALID":
                pending.append(i)
    return pending


def check_observation(verdict, output, generated):
    """Never present a symbolic proof, bad input or cutoff as a concrete test."""
    import json

    if verdict.get("status") == "ERROR":
        return
    native = json.loads(output).get("spec_test") or {}
    record = native.get("instance")
    if (
        not isinstance(record, dict)
        or record.get("schema") != "sac-concrete-instance/v1"
    ):
        raise JobError("executor does not support checked concrete instances")

    def integer(v):
        if not isinstance(v, str) or not re.fullmatch(r"-?[0-9]{1,20}", v):
            raise JobError("invalid concrete scalar observation")
        return int(v)

    def scalar(v):
        if isinstance(v, str) and re.fullmatch(
            r"fp32:0x[0-9a-f]{8}|fp64:0x[0-9a-f]{16}|"
            r"fp128:round\([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\)",
            v,
        ):
            return v
        return integer(v)

    def memory(cells):
        if cells is None:
            return None
        if not isinstance(cells, list):
            raise JobError("invalid concrete memory observation")
        result = []
        for cell in cells:
            if (
                not isinstance(cell, dict)
                or not isinstance(cell.get("type"), str)
                or "value" not in cell
            ):
                raise JobError("invalid concrete memory cell")
            result.append(
                {
                    "address": integer(cell.get("address")),
                    "type": cell["type"],
                    "value": None if cell["value"] is None else scalar(cell["value"]),
                }
            )
        return result

    for k in ("entry_branch", "return_count"):
        if type(record.get(k)) is not int or record[k] < 0:
            raise JobError("invalid concrete execution count")
    before = memory(record.get("initial_memory"))
    after = memory(record.get("final_memory"))
    value = record.get("return_value")
    if isinstance(value, dict):
        from .record_values import returned

        value = returned(native.get("target_layout"), value, integer, scalar)
    elif value is not None:
        value = scalar(value)
    modular = verdict["execution_strategy"] == "modular"
    model = verdict["result_scope"] == "inline-with-concrete-models"
    if modular:
        if (
            record.get("entry_only") is not True
            or record["return_count"]
            or value is not None
            or after is not None
            or "external_calls" in record
            or verdict["result_scope"] != "contract-and-invariant-symbolic"
        ):
            raise JobError("expected an entry-only modular observation")
    elif "entry_only" in record:
        raise JobError("inline observation lacks a concrete exit")
    pending = []
    if model or "external_calls" in record:
        from collections import Counter

        calls = record.get("external_calls")
        events = native.get("abstraction_events", [])
        if (
            not isinstance(calls, list)
            or not calls
            or native.get("declaration_call_policy") != "checked-effects/v2"
            or any(
                not isinstance(c, dict)
                or not isinstance(c.get("function"), str)
                or not c["function"]
                or not isinstance(c.get("post"), str)
                or not c["post"]
                or "result" not in c
                for c in calls
            )
            or Counter(c["function"] for c in calls)
            != {
                e["function"]: e["count"]
                for e in events
                if e["kind"] == "concrete-model"
            }
            or model
            and any(
                e["kind"] in {"contract-use", "contract_state_symbolic"} for e in events
            )
        ):
            raise JobError("unbound external call observations")
        for c in calls:
            if c["result"] is not None:
                scalar(c["result"])
        pending = _effect_guards(calls, native["vc_results"])
    proposed = record.get("binding_proposals", 0)
    bindings = [i for i, vc in enumerate(native.get("vc_results", [])) if vc.get("binding_guard")]
    if (type(proposed) is not int or proposed < 0 or len(bindings) > proposed
            or (proposed and not verdict.get("call_vc"))):
        raise JobError("invalid call binding proposals")
    projected = "result_projections" in record
    cutoff = (projected or proposed) and (
        native.get("completed") is not True
        or verdict["execution_completed"] is not True
        or verdict["scope"] != "execution"
        or not any(vc["kind"] == "return" for vc in verdict["vc_results"])
    )
    if proposed and not cutoff:
        # The same Require can guard both a proposed logical argument and
        # the concrete effect. It is a single prerequisite of the path.
        if len(bindings) != proposed:
            raise JobError("unaccounted call binding proposal")
        for i in bindings:
            guard = native["vc_results"][i]
            if (guard["binding_guard"] is not True or guard["kind"] != "partial_solve"
                    or guard["status"] != "UNKNOWN" or not guard.get("proof_roots")):
                raise JobError("unbound call binding proposal")
            if i not in pending:
                pending.append(i)
    if projected and not cutoff:
        # Proposals describe a single deterministic observation on each
        # symbolic successor. They never count as concrete call models.
        projections = record["result_projections"]
        if not verdict.get("call_vc") or not isinstance(projections, list) or not projections:
            raise JobError("invalid result projections")
        records = native["vc_results"]
        used = {c[k] for c in record.get("external_calls", [])
                for k in ("guard_vc", "post_guard_vc") if k in c}
        used.update(bindings)
        for projection in projections:
            i = projection.get("guard_vc") if isinstance(projection, dict) else None
            if (type(i) is not int or i in used or not 0 <= i < len(records)
                    or records[i].get("kind") != "partial_solve"
                    or records[i]["status"] != "UNKNOWN"
                    or not records[i].get("proof_roots")
                    or not isinstance(projection.get("term"), str)
                    or not re.fullmatch(r"(?:[BZP]:[a-zA-Z_]\w*\([0-9,\[\]-]{1,4096}\)|[RN]:[a-zA-Z_]\w*\([0-9,\[\]-]*\?[0-9,\[\]-]*\))", projection["term"])):
                raise JobError("unbound result projection")
            if projection["term"].startswith(("P:", "N:")) and projection.get("value") not in ("0", "1"):
                raise JobError("invalid proposition answer")
            integer(projection.get("value"))
            pending.append(i)
            used.add(i)
    admitted = (
        verdict["precondition_result"] == "SAT"
        and record["entry_branch"] > 0
        and before is not None
        and verdict["scope"] == "execution"
        and (verdict["result_scope"] == "concrete-execution" or model)
        and verdict["execution_strategy"] == "inline"
        and (not native.get("limit_reason") or (
            native["limit_reason"] == "nonunique_concrete_return"
            and verdict["status"] == "CRASH" and verdict["reason"] == "invalid_safety_vc"
            and record["return_count"] == 0
        ))
    )
    complete = (
        admitted
        and verdict["execution_completed"] is True
        and record["return_count"] == 1
        and after is not None
        and "return_value" in record
        and any(v.get("kind") == "return" for v in verdict["vc_results"])
    )
    verdict["instance"] = {
        **record,
        "initial_memory": before,
        "final_memory": after,
        "complete": complete and not pending,
        "return_value": value,
    }
    if cutoff:
        # Aborted paths may have provisional diagnostics without printer
        # roots. They cannot be admitted for either proof or refutation.
        verdict["instance"]["complete"] = False
        verdict.update(status="UNKNOWN", overall="UNKNOWN", satisfied=None,
                       test_result="UNKNOWN",
                       reason=native.get("limit_reason") or "incomplete_symbolic_execution")
        return
    if pending:
        # A provisional exit can guide proof search. A downstream failure
        # is not a counterexample until this execution is feasible.
        if (complete or modular) and all(
            verdict["vc_results"][i]["status"] == "UNKNOWN"
            and verdict["vc_results"][i].get("proof_roots")
            for i in pending
        ):
            verdict["instance"]["pending_effect_vcs"] = pending
        if verdict["status"] in ("FAIL", "CRASH", "PASS") or verdict.get("test_result") == "FAIL":
            verdict.update(status="UNKNOWN", overall="UNKNOWN", satisfied=None,
                           test_result="UNKNOWN", reason="unverified_external_call")
    if (
        modular
        and verdict["precondition_result"] == "SAT"
        and record["entry_branch"] > 0
        and before is not None
    ):
        # The caller can have a symbolic continuation. No observed return
        # or final heap is implied by admitting the selected entry.
        verdict["instance"]["entry_confirmed"] = True
        return
    # A checked call can stop at a false precondition before returning.
    # Keep the failure without claiming to have observed the caller's exit.
    failed_call = (
        not modular and record["entry_branch"] > 0 and before is not None
        and verdict["precondition_result"] == "SAT" and verdict["scope"] == "execution"
        and not native.get("limit_reason") and verdict.get("call_vc")
        and verdict["status"] == "FAIL" and verdict.get("reason") == "invalid_path_vc"
        and not any(e["kind"] == "contract_state_symbolic"
                    for e in native.get("abstraction_events", []))
        and any(vc.get("kind") == "callee-require" and vc.get("status") == "INVALID"
                for vc in verdict["vc_results"])
    )
    if complete or failed_call or (admitted and verdict["status"] == "CRASH"):
        return
    status = "UNKNOWN"
    reason = native.get("limit_reason") or "incomplete_concrete_execution"
    if verdict["precondition_result"] == "UNSAT":
        status = "UNKNOWN" if generated else "INVALID"
        reason = (
            "generated_candidate_rejected" if generated else "bindings_violate_require"
        )
    verdict.update(
        status=status,
        overall=status,
        reason=reason,
        satisfied=None,
        test_result="UNKNOWN" if status == "UNKNOWN" else None,
    )


def execution_bind(result):
    """Export just the visible transition of a checked inline report.

    A With valuation used to run the program is deliberately absent here.
    The caller must re-use the source, function, spec and layout of the job.
    """
    from .concrete_memory import Memory

    trace = result.get("instance") or {}
    if (
        trace.get("schema") != "sac-concrete-instance/v1"
        or trace.get("complete") is not True
        or trace.get("entry_only")
        or result.get("execution_strategy") != "inline"
        or result.get("execution_completed") is not True
        or trace.get("return_count") != 1
        or "return_value" not in trace
        or not isinstance(trace.get("initial_memory"), list)
        or not isinstance(trace.get("final_memory"), list)
    ):
        raise NoInstance("incomplete_execution")
    if result.get("architecture_bits") != 32 or result.get("type_bindings"):
        raise NoInstance("unsupported_execution_layout_or_types")

    try:
        before = Memory.observed_cells(trace["initial_memory"])
        after = Memory.observed_cells(trace["final_memory"])
    except JobError as error:
        raise NoInstance("duplicate_observation") from error
    value = trace["return_value"]
    scalars = [value, *result["arguments"].values(), *(c["value"] for c in before + after)]
    if any(x is not None and type(x) is not int for x in scalars):
        raise NoInstance("non_integer_execution")
    return {
        "id": result["id"],
        "check": "execution",
        "args": dict(result["arguments"]),
        "memory": before,
        "outcome": {"return": value, "memory": after},
        **({"spec": result["spec"]} if result.get("spec") else {}),
    }
