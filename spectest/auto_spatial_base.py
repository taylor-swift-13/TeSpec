"""Prove that a hidden recursive resource can only be in its base case.

For each index of R, keep its value from the goal and universally quantify
the other indices.  The candidate invariant is R indices model |-- R
indices base.  Induction can rule out a recursive branch when the base
conditions on a child contradict its parent's guards.  The base assertion
still has to entail the requested empty heap.
"""

BASE_TACTICS = r"""
Definition tespec_for_index {A : Type} (P : A -> Prop) := forall a, P a.

Ltac quantify_index T k :=
  let i := fresh "idx" in
  refine (@tespec_for_index T _); intro i; k i.

Ltac vary_indices f k :=
  lazymatch f with
  | ?g ?a =>
    let T := type of a in
    vary_indices g ltac:(fun h => quantify_index T ltac:(fun i => k constr:(h i)))
  | _ => k f
  end.

Ltac exclude_recursive_case :=
  cbn; Intros;
  repeat lazymatch goal with
  | |- ?body |-- _ =>
    lazymatch body with
    | context [@naive_C_Rules.exp _ _] => let z := fresh in Intros z
    end
  end;
  match goal with
  | IH : forall _, _ |- _ => sep_apply IH; cbn; Intros; contradiction
  | _ => contradiction
  end.

Ltac prove_base_only head suffix T :=
  (* A nullary first constructor supplies the candidate base. *)
  let base := constr:(ltac:(constructor 1) : T) in
  let P := constr:(ltac:(
    quantify_index T ltac:(fun model =>
      vary_indices head ltac:(fun g =>
        suffix g ltac:(fun r => exact (r model |-- r base))))) : Prop) in
  let Q := eval cbv beta delta [tespec_for_index] in P in
  let K := fresh in
  assert (K : Q) by
    (let x := fresh in intro x; induction x; intros;
     first [solve [apply derivable1_refl] | solve [exclude_recursive_case]]);
  eapply derivable1_trans; [apply K | cbn; entailer!].

Ltac empty_model :=
  (* Try each argument once, rebuilding its suffix with fresh indices. *)
  let rec freeze f suffix T :=
    lazymatch f with
    | ?g ?a =>
      first [solve [prove_base_only g ltac:(fun h k => suffix constr:(h a) k) T]
            | let U := type of a in
              freeze g ltac:(fun h k =>
                quantify_index U ltac:(fun i => suffix constr:(h i) k)) T]
    end in
  try lazymatch goal with |- _ \/ _ => right end;
  intros; normalize_context;
  lazymatch goal with
  | |- ?lhs |-- ?rhs =>
    lazymatch rhs with TT && emp => idtac | emp => idtac end;
    let rel := eval red in lhs in
    lazymatch rel with
    | @naive_C_Rules.exp ?T _ =>
      change (rel |-- rhs);
      let x := fresh in Intros x;
      lazymatch goal with
      | |- ?f x |-- _ => freeze f ltac:(fun g k => k g) T
      end
    end
  end.
"""
