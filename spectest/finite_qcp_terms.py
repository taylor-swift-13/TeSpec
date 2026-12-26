"""Exact reductions of finite QCP builtin lists and guarded integer quantifiers.

Unknown functions and unbounded/ambiguous quantified syntax are rejected. This is
not a general Coq interpreter or a user-defined predicate unfolding mechanism.
"""
import ast
from contextvars import ContextVar
from math import gcd
import re
from .heap_encoding import Unsupported, Expressions, integer, boolean
import z3


# Domain libraries can shadow short prelude names. Enable these operations
# only for verified, unextended QCP contexts in the automatic route.
prelude_terms = ContextVar("prelude_terms", default=False)


def normalize_builtin_type_arguments(text):
    """Accept the native printer's explicit integer type argument syntax only."""
    text=re.sub(r'(?<![\w.])nil\s*\{\s*Z(?:_1)?\s*\}', 'nil(Z_1)', text)
    return re.sub(
        r'(?<![\w.])(cons|repeat_Z|app|rev|Zlength|Znth|replace_Znth|sublist)\s*\{\s*Z(?:_1)?\s*\}\s*\(',
        lambda m: m[1]+'(Z_1, ', text)


def normalize_diagnostic_arithmetic(text):
    """Convert the printer's %% token to a typed Rocq Z.rem operation."""
    if "__fsm_qcp_rem" in text or "@" in text:
        raise Unsupported("reserved_diagnostic_arithmetic")
    if "%%" not in text:
        return text
    # Matrix multiplication shares multiplicative precedence and has no
    # meaning in the diagnostic grammar. Use it only as an AST placeholder.
    placeholder = re.sub(r"(?<!%)%%(?!%)", "@", text)
    try:
        root = ast.parse(placeholder, mode="eval")
    except SyntaxError as exc:
        raise Unsupported("finite_term_syntax:" + text[:100]) from exc

    class Remainder(ast.NodeTransformer):
        def visit_BinOp(self, node):
            node = self.generic_visit(node)
            if isinstance(node.op, ast.MatMult):
                return ast.Call(ast.Name("__fsm_qcp_rem", ast.Load()), [node.left, node.right], [])
            return node

    return ast.unparse(Remainder().visit(root))


class NeedsInteger(Unsupported):
    """Identify exactly which free symbols prevented finite elaboration."""

    def __init__(self, reason, names):
        self.names = frozenset(names)
        super().__init__(reason)


def numeral(text, *, reason="nonconcrete_finite_bound"):
    expr = Expressions()
    value = z3.simplify(integer(expr.parse(text)))
    if not z3.is_int_value(value):
        raise NeedsInteger(reason, expr.variables)
    return value.as_long()


def reduce_term(text,lists=None):
    lists=lists or {}
    if "__fsm_abs" in text or "__fsm_qcp_quot" in text:raise Unsupported("reserved_identifier")
    if prelude_terms.get():
        # Both the element and row operations reduce on explicit constructors.
        # Preserve nested AST lists until the typed scalar/row consumer.
        text = re.sub(r'(?<![\w.])(nil|cons|Znth|Zlength)\s*\{\s*list\(Z\s*\)\s*\}',
                      r'\1{Z}', text)
    text=normalize_builtin_type_arguments(text)
    text=text.replace('&&',' and ').replace('||',' or ')
    text=normalize_diagnostic_arithmetic(re.sub(r'!(?!=)',' not ',text).strip())
    try:root=ast.parse(text,mode='eval')
    except SyntaxError as exc:raise Unsupported('finite_term_syntax:'+text[:100]) from exc

    class Reducer(ast.NodeTransformer):
        def visit_Name(self,node):
            if node.id in lists:
                return ast.List(elts=[ast.parse(v,mode='eval').body for v in lists[node.id]],ctx=ast.Load())
            return node

        def visit_BinOp(self, node):
            node = self.generic_visit(node)
            # The native Coq printer emits Z.quot (truncation towards zero).
            if isinstance(node.op, ast.Div):
                return ast.Call(ast.Name("__fsm_qcp_quot", ast.Load()), [node.left, node.right], [])
            return node

        def visit_Call(self,node):
            node=self.generic_visit(node)
            if node.keywords or not isinstance(node.func,ast.Name):raise Unsupported('unsupported_finite_function')
            name=node.func.id;args=node.args
            if name=='__fsm_qcp_rem':return node
            if name=='unsigned_last_nbits' and len(args)==2:
                # IntLib defines this operation as x mod (2 ^ width).
                width=numeral(ast.unparse(args[1]))
                if not 0<=width<=128:raise Unsupported('unsigned_bit_width_budget')
                return ast.BinOp(args[0],ast.Mod(),ast.Constant(2**width))
            def tag():
                if not args or not isinstance(args[0],ast.Name) or args[0].id!='Z_1':
                    raise Unsupported('noninteger_list_type')
            def seq(x):
                if not isinstance(x,ast.List):raise Unsupported('nonfinite_list')
                return x.elts
            if prelude_terms.get():
                if name == "Zgcd" and len(args) == 2:
                    return ast.Constant(gcd(*(numeral(ast.unparse(a)) for a in args)))
                if name == "Zabs" and len(args) == 1:
                    return ast.Call(ast.Name("__fsm_abs", ast.Load()), args, [])
                if name == "sublist" and len(args) == 4:
                    tag()
                    # Positional.v uses skipn lo (firstn hi xs).
                    lo, hi = (max(0, numeral(ast.unparse(a))) for a in args[1:3])
                    return ast.List(elts=seq(args[3])[:hi][lo:], ctx=ast.Load())
                if name == "rev" and len(args) == 2:
                    tag()
                    return ast.List(elts=seq(args[1])[::-1], ctx=ast.Load())
                if name in ("Znth", "replace_Znth") and len(args) == 4:
                    tag()
                    read = name == "Znth"
                    index = args[1]
                    values = list(seq(args[2 if read else 3]))
                    other = args[3 if read else 2]
                    # Both operations use Z.to_nat. A nonpositive
                    # position selects slot zero. An oversized update
                    # leaves the sequence unchanged.
                    n = z3.simplify(integer(Expressions().parse(ast.unparse(index))))
                    if z3.is_int_value(n):
                        pos = max(0, n.as_long())
                        if read:
                            return values[pos] if pos < len(values) else other
                        if pos < len(values):
                            values[pos] = other
                    else:
                        # A row can have a different length on each arm.
                        # Let the shared finite partitioner split its index.
                        if any(isinstance(v, ast.List) for v in [*values, other]):
                            raise Unsupported("nonconcrete_finite_bound")
                        if len(values) > 128:
                            raise Unsupported("symbolic_index_budget")
                        for pos in reversed(range(len(values))):
                            test = ast.Compare(index, [ast.LtE() if pos == 0 else ast.Eq()], [ast.Constant(pos)])
                            if read:
                                other = ast.IfExp(test, values[pos], other)
                            else:
                                values[pos] = ast.IfExp(test, other, values[pos])
                        if read:
                            return other
                    return ast.List(elts=values, ctx=ast.Load())
                if name == "zeros" and len(args) == 1:
                    n = max(0, numeral(ast.unparse(args[0])))
                    if n > 512:
                        raise Unsupported("list_budget")
                    return ast.List(elts=[ast.Constant(0)] * n, ctx=ast.Load())
                if name == "sum" and len(args) == 1:
                    total = ast.Constant(0)
                    for value in reversed(seq(args[0])):
                        total = ast.BinOp(value, ast.Add(), total)
                    return total
            if name=='nil' and len(args)==1:tag();return ast.List(elts=[],ctx=ast.Load())
            if name=='cons' and len(args)==3:
                tag();tail=seq(args[2])
                if len(tail)>=512:raise Unsupported('list_budget')
                return ast.List(elts=[args[1]]+tail,ctx=ast.Load())
            if name=='repeat_Z' and len(args)==3:
                tag();n=max(0,numeral(ast.unparse(args[2])))
                if n>512:raise Unsupported('list_budget')
                return ast.List(elts=[args[1]]*n,ctx=ast.Load())
            if name=='app' and len(args)==3:
                tag();values=seq(args[1])+seq(args[2])
                if len(values)>512:raise Unsupported('list_budget')
                return ast.List(elts=values,ctx=ast.Load())
            if name=='Zlength' and len(args)==2:
                tag();return ast.Constant(len(seq(args[1])))
            if name=='Znth' and len(args)==4:
                tag();index=numeral(ast.unparse(args[1]));values=seq(args[2])
                return values[index] if 0<=index<len(values) else args[3]
            raise Unsupported('unsupported_finite_function:'+name)

        def visit_Compare(self, node):
            node = self.generic_visit(node)
            if len(node.ops) == 1 and isinstance(node.ops[0], (ast.Eq, ast.NotEq)):
                a, b = node.left, node.comparators[0]
                if isinstance(a, ast.List) and isinstance(b, ast.List):
                    if len(a.elts) != len(b.elts) or not a.elts:
                        result = ast.Constant(len(a.elts) == len(b.elts))
                    else:
                        pairs = [ast.Compare(x, [ast.Eq()], [y]) for x, y in zip(a.elts, b.elts)]
                        result = pairs[0] if len(pairs) == 1 else ast.BoolOp(ast.And(), pairs)
                    return ast.UnaryOp(ast.Not(), result) if isinstance(node.ops[0], ast.NotEq) else result
            return node

        def visit_Subscript(self,node):
            node=self.generic_visit(node)
            if not isinstance(node.value,ast.List):raise Unsupported('nonfinite_list_index')
            index=numeral(ast.unparse(node.slice));values=node.value.elts
            # The printer omits a default value; don't guess out-of-range behavior.
            if not 0<=index<len(values):raise Unsupported('out_of_bounds_list_index')
            return values[index]

    try:root=ast.fix_missing_locations(Reducer().visit(root))
    except RecursionError as exc:raise Unsupported('finite_term_depth') from exc
    return root.body


def list_values(text,lists=None):
    root=reduce_term(text,lists)
    if not isinstance(root,ast.List):raise Unsupported('nonfinite_list')
    values=[]
    for element in root.elts:
        text=ast.unparse(element);v=z3.simplify(integer(Expressions().parse(text)))
        values.append(str(v.as_long()) if z3.is_int_value(v) else text)
    return values


def pure_terms(text,lists=None):
    m=re.fullmatch(r'forall\s+(\d+),\s*(.*)',text.strip(),re.S)
    if m:
        body=m[2]
        if body.count('->')!=1:raise Unsupported('unsupported_quantifier_shape')
        guard,consequence=body.split('->')
        # Explicit finite interval only; no inferred bounds or weakened guards.
        g=re.fullmatch(r'\s*(.+?)\s*<=\s*([A-Za-z_]\w*)\s*&&\s*\2\s*(<=|<)\s*(.+?)\s*',guard,re.S)
        if not g or not g[2].endswith('_'+m[1]):raise Unsupported('unsupported_quantifier_guard')
        binder_uses=set(re.findall(r'\b[A-Za-z_]\w*_'+m[1]+r'\b',body))
        if binder_uses!={g[2]}:raise Unsupported('ambiguous_quantifier_binder')
        lo=numeral(ast.unparse(reduce_term(g[1],lists)))
        hi=numeral(ast.unparse(reduce_term(g[4],lists)))+(g[3]=='<=')
        if hi-lo>128:raise Unsupported('quantifier_expansion_budget')
        answers=[]
        for i in range(lo,hi):
            instance=re.sub(r'\b'+re.escape(g[2])+r'\b',f'({i})',consequence)
            answers.extend(pure_terms(instance,lists))
        return answers
    root=reduce_term(text,lists);expression=ast.unparse(root)
    value=z3.simplify(boolean(Expressions().parse(expression)))
    if z3.is_true(value):return ['True']
    if z3.is_false(value):return ['False']
    return [expression]


def materialize_list_binders(names,pure,whole_text):
    lists={};new_names=list(names)
    for prop in pure:
        prop=normalize_builtin_type_arguments(prop)
        m=re.fullmatch(r'Zlength\(Z_1,\s*([A-Za-z_]\w*)\)\s*==\s*(.+)',prop.strip())
        if not m or m[1] not in names:continue
        n=numeral(m[2])
        if not 0<=n<=128:raise Unsupported('existential_list_length_budget')
        name=m[1]
        if name in lists:
            # Multiple constraints are retained; inconsistent lengths are handled
            # by the normalized pure equalities, not erased.
            continue
        values=[f'qcp_list_{name}_{i}' for i in range(n)]
        if any(re.search(r'\b'+re.escape(v)+r'\b',whole_text) for v in values):
            raise Unsupported('generated_binder_collision')
        lists[name]=values;new_names.remove(name);new_names.extend(values)
    return new_names,lists
