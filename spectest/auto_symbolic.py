"""Proof search on symbolic heaps, independent of the execution strategy.

All witnesses are proposals for the original entailment. The list split and
constructor search bounds restrict the tactics, never the hypotheses.
"""


def _fields():
    # Ltac's goal dispatch needs one arm per payload field. The arity and
    # the terms come from the heap, including symbolic values.
    arms = []
    for count in range(1, 9):
        names = [f"field_{i}" for i in range(count)]
        pattern = " :: ".join([*("?" + name for name in names), "nil"])
        values = " | ".join(f"exact {name}" for name in names)
        arms.append(
            f"| {pattern} => constructor 2; "
            f"try (lazymatch goal with |- T => constructor 1 end); [{values}]"
        )
    return "lazymatch values with " + " ".join(arms) + " end"


SYMBOLIC = r"""
(* Derive facts from the current symbolic state. None of these rewrites
   instantiate a universally quantified output without a proof. *)
Ltac empty_equations :=
  repeat match goal with
  | H : nil = ?a ++ ?b |- _ =>
      symmetry in H; apply List.app_eq_nil in H; destruct H; normalize_context
  | H : ?a ++ ?b = nil |- _ =>
      apply List.app_eq_nil in H; destruct H; normalize_context
  | H : List.rev ?a = nil |- _ =>
      apply (f_equal (@List.rev _)) in H; rewrite List.rev_involutive in H;
      cbn [List.rev] in H; normalize_context
  | H : Coq.Sorting.Permutation.Permutation nil ?a |- _ =>
      apply Coq.Sorting.Permutation.Permutation_nil in H; normalize_context
  end.

(* Read the ordered scalar payload directly from the antecedent. Pointer
   fields are checked separately by matching addresses in the folded heap. *)
Ltac payload concrete heap tail :=
  lazymatch heap with
  | ?l ** ?r => let rest := payload concrete r tail in payload concrete l rest
  | naive_C_Rules.store_int ?a ?v =>
    lazymatch concrete with
    | true => lazymatch a with Z.pos _ => constr:((v :: tail)%list) | _ => tail end
    | false => constr:((v :: tail)%list)
    end
  | _ => tail
  end.
(* Match constructor arguments by equality, then recover existential
   addresses from pointer cells. The final entailment checks all frames. *)
Ltac align_fields :=
 repeat match goal with
 | |- ?l |-- ?r =>
   match r with context [naive_C_Rules.store_ptr ?a ?v] =>
     is_evar v;
     match l with context [naive_C_Rules.store_ptr a ?w] => unify v w end
   end
 end.
Ltac unpack_node :=
 lazymatch goal with
 | |- ?pred ?p ?t |-- @naive_C_Rules.exp ?T _ =>
    let U := type of t in unify U T; is_var t;
    destruct t; cbn [pred]; Intros; try contradiction;
    repeat match goal with |- @naive_C_Rules.exp ?A ?b |-- _ => let u:=fresh in Intros u end;
    repeat (apply naive_C_Rules.exp_exp_right; eexists);
    match goal with |- context [@eq T ?x ?y] => unify x y end;
    align_fields; entailer!
 end.
Ltac pack_node :=
 lazymatch goal with
 | |- ?heap |-- @naive_C_Rules.exp ?T _ =>
    let values := payload true heap (@nil Z) in
    let node := constr:(ltac:(FIELDS) : T) in Exists node;
    lazymatch goal with |- _ |-- ?a && (?b ** ?pred ?p node) => cbn [pred] end;
    slots; repeat pointer_witness; entailer!; try discriminate; try lia;
    unfold naive_C_Rules.derivable1, naive_C_Rules.truep; intros; exact Coq.Init.Logic.I
 end.
Ltac rebuild_payload :=
  try entailer!;
  lazymatch goal with
  | |- ?l |-- _ =>
    let values := payload false l (@nil Z) in
    lazymatch values with
    | _ :: _ =>
      unfold_head; slots;
      lazymatch goal with
      | |- _ |-- @naive_C_Rules.exp (list Z) _ =>
        Exists values; unfold_head; slots; repeat pointer_witness; entailer!;
        first [reflexivity | assumption | discriminate | lia]
      | |- _ |-- @naive_C_Rules.exp ?T _ =>
        let node := constr:(ltac:(
          FIELDS) : T) in
        Exists node;
        lazymatch goal with |- ?lhs |-- ?a && ?b =>
          let r := eval red in b in change (lhs |-- a && r)
        end;
        slots; repeat pointer_witness; entailer!;
        first [solve [lia] | clear; relation_fact]
      end
    end
  end.

(* Use a relational contract on a proposed input only when each of its
   premises can be discharged. Keep the original heap and output witnesses. *)
Ltac apply_relation :=
  match goal with
  | H : ?P |- _ =>
    let Q := eval hnf in P in
    lazymatch Q with
    | forall _ : list ?T, _ =>
      let K := fresh in pose proof (H (@nil T)) as K;
      repeat lazymatch type of K with
      | ?p -> _ => specialize (K ltac:(first [assumption | solve [bound_pure]]))
      end;
      let rec extract F :=
        let ty := type of F in let pair := eval hnf in ty in
        lazymatch pair with
        | _ /\ _ => let G := fresh in destruct F as [F G]; extract F; extract G
        | _ => idtac
        end in
      extract K;
      match goal with
      | u : list _, v : list _ |- _ =>
        Exists u v; entailer!;
        first [assumption | reflexivity |
          hnf; intros; change (Zlength (@nil _)) with 0%Z in *; lia]
      end
    end
  end.

(* A fixed one-element concatenation has two possible splits. After
   checking both, reduce finite relations and split only proven ranges. *)
Ltac finite_relation :=
  repeat match goal with
  | H : ?P |- _ => let Q := eval hnf in P in
                   lazymatch Q with _ /\ _ => destruct H end
  end;
  try match goal with
  | H : (0 <= ?v)%Z, K : (?v <= 1)%Z |- _ =>
    is_var v; destruct (Z.eq_dec v 0); [subst | replace v with 1%Z in * by lia]
  end;
  cbv beta iota zeta delta -[Z.eq_dec Z.mul Z.add Z.gt Z.of_nat] in *;
  repeat match goal with H : context [Z.eq_dec ?x ?y] |- _ =>
    destruct (Z.eq_dec x y); subst
  end; first [lia | congruence].
Ltac split_singleton :=
  match goal with
  | H : ?x :: nil = ?a ++ ?b |- _ =>
    is_var a; is_var b;
    let xs := constr:((x :: nil)%list) in
    let hd := fresh in let tl := fresh in
    destruct a as [|hd [|tl a]]; cbn [List.app] in H; try discriminate;
    inversion H; subst;
    try change (Zlength (@nil _)) with 0%Z in *;
    try change (Zlength (_ :: nil)) with 1%Z in *;
    try solve [lia];
    first [solve [Exists x xs (@nil Z); entailer!; vm_compute; auto]
          | solve [entailer!; finite_relation]]
  end.
Ltac symbolic_goal :=
  lazymatch goal with
  | |- _ \/ _ => first [solve [left; symbolic_goal] | right; symbolic_goal]
  | |- forall _, _ => intros; symbolic_goal
  | |- _ |-- _ =>
    normalize_context;
    first [solve [progress empty_equations;
                  first [discriminate | contradiction | solve [cbn; entailer!] | observed_return]]
          | solve [unpack_node] | solve [pack_node]
          | solve [rebuild_payload] | solve [apply_relation] | split_singleton]
  end.
""".replace("FIELDS", _fields())
