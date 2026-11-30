"""Certified constructor-directed rules for list-indexed separation predicates."""

import re

from .rocq_predicates import _ID, _qcp_logic_type


def finite_segment_search(clauses, module, name, *, first_id, projection_id):
    """Demand-driven search over a guarded, list-indexed spatial definition.

    Only the selected constructor equation rewrites a resource. Reading a
    field triggers one cons step; an unknown model never creates a new node.
    A right-side empty model requires the endpoint equality, and retains it
    as a subgoal. The reverse direction is checked for the actual predicate.
    """
    base = next((item for item in clauses if item[2].pattern == "nil"), None)
    if len(clauses) != 2 or base is None:
        return [], [], ""
    step = next(item for item in clauses if item is not base)
    empty, cell = base[2], step[2]
    if (empty.type_parameters or empty.existentials or
            not re.fullmatch(rf"{_ID}\s*::\s*{_ID}", cell.pattern) or
            len(cell.constructor_parameters) != 2):
        return [], [], ""
    guards = [q for q, _, pure in empty.atoms if pure]
    if len(guards) != 1 or any(c != "emp" for _, c, pure in empty.atoms if not pure):
        return [], [], ""
    eq = re.fullmatch(rf"({_ID}) == ({_ID})", guards[0])
    params = empty.formal_parameters
    if not eq or not set(eq.groups()) <= set(params) - {empty.scrutinee}:
        return [], [], ""
    first, end = eq.groups()
    if not any(pure and q in (f"{first} != {end}", f"{end} != {first}")
               for q, _, pure in cell.atoms):
        return [], [], ""
    head, tail = cell.constructor_parameters
    recursive = [q for q, _, pure in cell.atoms if not pure and q.startswith(cell.predicate + "(")]
    if len(recursive) != 1:
        return [], [], ""
    args = recursive[0][len(cell.predicate) + 1:-1].split(", ")
    if len(args) != len(params) or args[params.index(cell.scrutinee)] != tail:
        return [], [], ""
    # Both patterns bind only declared formals and constructor arguments.
    # A right-side store is a trigger only; its value remains a proof goal.
    fields = []
    for q, _, pure in cell.atoms:
        m = re.fullmatch(rf"store\((field_addr\(({_ID}), {_ID}, {_ID}\)), ([^,]+), (.+)\)", q)
        if not pure and m and m[2] in params:
            fields.append(m)
    if not fields:
        return [], [], ""
    unknown = cell.predicate + "(" + ", ".join("?" + p for p in params) + ")"
    nil = empty.constructor_expression
    if not nil or not cell.constructor_expression:
        return [], [], ""
    rules = []
    def rule(patterns, actions):
        rules.append(f"id : {first_id + len(rules)}\npriority : core(0)\n"
                     + patterns + "\naction : " + "; ".join(actions) + ";\n")
    rule(f"right : {unknown} at 0\ncheck : infer({guards[0]});",
         ["right_erase(0)", f"right_add({empty.scrutinee} == {nil})", f"right_add({guards[0]})"])
    rule(f"left : {base[0]} at 0", ["left_erase(0)", f"left_add({guards[0]})"])
    actions = ["left_erase(0)"]
    actions.extend(f"left_exist_add({n} : {_qcp_logic_type(t, ())})"
                   for n, t in zip(cell.existentials, cell.existential_types))
    actions.extend(f"left_add({q})" for q, _, _ in cell.atoms if q)
    witness = "tespec_field_value"
    while witness in (*params, *cell.constructor_parameters, *cell.existentials):
        witness += "_"
    cons = cell.constructor_expression
    cons = re.sub(rf"(?<=[(,])(\s*)({_ID})(?=[,)])", r"\1?\2", cons)
    for field in fields:
        trigger = f"\nright : store({field[1]}, {field[3]}, ?{witness}) at 1"
        rule("left : " + step[0] + " at 0" + trigger, actions)
        for eqn in (f"{cell.scrutinee} == {cons}", f"{cons} == {cell.scrutinee}"):
            rule(f"left : {unknown} at 0\n       ({eqn}) at 2" + trigger, actions)
    # When a goal model is still unknown, take its head and next pointer
    # from two distinct owned fields. Re-emit both cells and every guard on
    # the right. Only the tail is an existential search variable.
    if len(cell.existentials) == 1 and len(fields) == 2:
        link, = cell.existentials
        patterns, bound = [], set()
        for field in fields:
            addr, owner, ty, value = field.groups()
            if value not in (head, link) or owner != first or value in bound:
                break
            address = addr.replace("(" + owner + ",", "(" + ("?" if owner not in bound else "") + owner + ",", 1)
            bound.update((owner, value))
            patterns.append(f"store({address}, {ty}, ?{value}) at {len(patterns)+1}")
        if len(patterns) == 2 and {head, link} <= bound:
            goal = cell.predicate + "(" + ", ".join(p if p in bound else "?" + p for p in params) + ")"
            rule("left : " + "\n       ".join(patterns) +
                 f"\nright : {goal} at 0\ncheck : infer({first} != {end});",
                 ["right_erase(0)", f"right_exist_add({tail})",
                  f"right_add({empty.scrutinee} == {cell.constructor_expression})",
                  *(f"right_add({q})" for q, _, _ in cell.atoms if q)])
    pred = module + "." + (empty.coq_predicate or name)
    model = empty.scrutinee
    proof = f"""Lemma {name}_equal_endpoints : forall {' '.join(params)},
  {first} = {end} -> {pred} {' '.join(params)} = (“ {model} = {empty.pattern_coq} ” && emp).
Proof. intros {' '.join(params)} Hboundary; destruct {model};
  unfold {pred} at 1; apply functional_extensionality; intro heap;
  apply propositional_extensionality;
  cbv beta iota zeta delta [andp exp coq_prop]; intuition congruence.
Qed.
"""
    extras = []
    # A separated field in a predicate and the same field in a framed cell
    # cannot share its base. Keep both resources and all constructor witnesses.
    used = set(params + cell.constructor_parameters + cell.existentials)
    if used & {"tespec_other", "tespec_value", "tespec_heap", "tespec_a"}:
        return rules, extras, proof
    # A single occupied field suffices to separate two bases. Generating the
    # same fact for every field also pairs unrelated pointer-sized stack slots.
    projected_bases = set()
    for i, field in enumerate(sorted(fields, key=lambda f: f[3] == "PTR(void)")):
        base_var = field[2]
        field_parts = re.fullmatch(rf"field_addr\({_ID}, ({_ID}), ({_ID})\)", field[1])
        kind = {"I32": ("Int", "dup_store_int"), "PTR(void)": ("Ptr", "dup_store_ptr")}.get(field[3])
        if base_var in projected_bases or not kind or not field_parts:
            continue
        tag, member = field_parts.groups()
        typ, conflict = kind
        addr = f'&(tespec_other # "{tag}" ->ₛ "{member}")'
        original = f'&({base_var} # "{tag}" ->ₛ "{member}")'
        value = field[4]
        if value not in used or not all(t == "Z" for t in cell.existential_types):
            continue
        projected_bases.add(base_var)
        external = f"store(field_addr(?tespec_other, {tag}, {member}), {field[3]}, ?tespec_value)"
        for pattern in (f"store(field_addr(?{base_var}, {tag}, {member}), {field[3]}, ?tespec_a)", step[0]):
            extras.append((f"left : {pattern} at 0\n       {external} at 1",
                           f"{base_var} != tespec_other"))
        predicate_lhs = pred + step[1][len(cell.coq_predicate or name):]
        store = f"({addr} # {typ} |-> tespec_value)"
        intros = "Intros " + " ".join(cell.existentials) + "." if cell.existentials else "Intros."
        replaced = re.sub(rf"\b{base_var}\b", "tespec_other", predicate_lhs)
        proof += f"""
Lemma {name}_cells_apart_{i} : forall {base_var} tespec_other tespec_a tespec_value tespec_heap,
  (({original} # {typ} |-> tespec_a) ** {store}) tespec_heap -> {base_var} <> tespec_other.
Proof. intros * H ->. exact ({conflict} _ _ _ _ H). Qed.
Lemma {name}_folded_apart_{i} : forall {' '.join(cell.parameters)} tespec_other tespec_value tespec_heap,
  ({predicate_lhs} ** {store}) tespec_heap -> {base_var} <> tespec_other.
Proof. intros * H ->. revert tespec_heap H.
  change (({replaced} ** {store}) |-- “ False ”).
  rewrite {name}_branch_{clauses.index(step)}. {intros}
  sep_apply ({conflict} ({addr}) {value if value != base_var else 'tespec_other'} tespec_value). entailer!.
Qed.
"""
    projections = [
        f"id : {projection_id+i}\npriority : tespec_checked_guards(2)\n{pattern}\n"
        f"check : absense({fact});\naction : left_add({fact});\n"
        for i, (pattern, fact) in enumerate(extras)
    ]
    return rules, projections, proof


def snoc_inversions(lengths, first_id):
    """Invert a singleton suffix at ground list lengths present in a test.

    Constructor elements remain pattern variables. The match on two left
    facts retains the binding and replaces just the append equality.
    """
    rules = []
    def spine(items):
        result = "nil{Z}()"
        for item in reversed(items):
            result = f"cons{{Z}}({item},{result})"
        return result
    for n in sorted(lengths):
        items = ["item" + str(i) for i in range(n)]
        concrete = spine(["?" + v for v in items])
        suffix = "app{Z}(?prefix,cons{Z}(?last,nil{Z}()))"
        actions = (f"left_add(prefix == {spine(items[:-1])}); left_add(last == {items[-1]});"
                   if n else "left_add(0 != 0);")
        for left, right in [(concrete, suffix), (suffix, concrete)]:
            patterns = [f"({left} == {right}) at 0"]
            for binding in (f"(?model == {concrete})", f"({concrete} == ?model)"):
                target = "model == " + suffix if left == concrete else suffix + " == model"
                patterns.append(f"{binding} at 1\n       ({target}) at 0")
            for pattern in patterns:
                rules.append(f"id : {first_id + len(rules)}\npriority : tespec_checked_guards(0)\n"
                             f"left : {pattern}\naction : left_erase(0); {actions}\n")
    return rules


SNOC_EQUATIONS = """
Definition tespec_list_append := @Coq.Init.Datatypes.app.
Lemma tespec_snoc_nonempty : forall (p : list Z) x,
  @nil Z <> List.app p (cons x nil).
Proof. intros [|h t] x; discriminate. Qed.
Lemma tespec_snoc_injective : forall (p q : list Z) x y,
  List.app p (cons x nil) = List.app q (cons y nil) <-> p = q /\\ x = y.
Proof. intros; split; [apply app_inj_tail | intros [-> ->]; reflexivity]. Qed.
"""
