"""Read scalar sequences and construct checked heap permutations at either boundary.

A sequence read proposes a logical witness. A separating entailment still has
to account for every slot exactly once, including its type and contents.
"""


def slot_tactics(sorts):
    return _SLOTS.replace(
        "SLOT_SORTS",
        "\n".join(
            f"    | naive_C_Rules.store_{name} =>\n"
            f"        lazymatch type of sizeof_{name} with _ = ?stride =>\n"
            "          slot_sequence cells store base 0%Z stride (@nil Z) finish end"
            for name in sorts
        ),
    )


_SLOTS = r"""
(* Both symbolic displacements and absolute addresses denote slots.
   The order of conjuncts need not be the order of addresses. Look up
   consecutive indices relative to a common base, stopping at the first gap.
   A short or ill-typed prefix still has to pass the spatial check. *)
Ltac slot_sequence heap cell base ix stride xs finish :=
  let next v :=
      let i := eval vm_compute in (ix + 1)%Z in
      slot_sequence heap cell base i stride (v :: xs) finish in
  first [
    match heap with
    | context [cell (base + ?i * sizeof_front_end_type _)%Z ?v] =>
      is_ground i; let k := eval vm_compute in i in constr_eq ix k;
      next v
    | context [cell (base + ?off)%Z ?v] =>
      is_ground off; let k := eval vm_compute in off in
      let want := eval vm_compute in (ix * stride)%Z in constr_eq want k;
      next v
    | context [cell base ?v] => constr_eq ix 0%Z; next v
    | context [cell ?a ?v] =>
      is_ground base; is_ground a;
      let expected := eval vm_compute in (base + ix * stride)%Z in
      let addr := eval vm_compute in a in constr_eq expected addr; next v
    end
  | let values := eval cbv [List.rev List.app] in (List.rev xs) in finish values ].

(* Only commute the suffix up to the requested cell. Keep the rest in
   its previous order, so later extractions can normally use reflexivity. *)
Lemma tespec_extract : forall x y want remain, y |-- want ** remain ->
  x ** y |-- want ** (x ** remain).
Proof.
  intros x y want remain H.
  eapply derivable1_trans; [apply derivable1_sepcon_mono; [reflexivity | exact H]|].
  eapply derivable1_trans; [apply derivable1_sepcon_assoc1|].
  eapply derivable1_trans; [|apply tespec_assoc].
  apply derivable1_sepcon_mono; [apply derivable1_sepcon_comm|reflexivity].
Qed.
Lemma tespec_take : forall h want r tail,
  h |-- want ** r -> r |-- tail -> h |-- want ** tail.
Proof.
  intros h want r tail H K.
  eapply derivable1_trans; [exact H|].
  apply derivable1_sepcon_mono; [reflexivity | exact K].
Qed.
Ltac take_cell :=
  lazymatch goal with
  | |- (_ ** _) ** _ |-- _ => apply tespec_l; take_cell
  | |- ?x ** ?tail |-- ?x ** _ => apply derivable1_refl
  | |- _ ** _ |-- _ => eapply tespec_extract; take_cell
  end.

(* Probe a hidden list with a singleton. The marker is only a search
   hint. The original body is checked with the proposed sequence. *)
Ltac sequence_witness cells k finish :=
  let probe := eval cbv beta iota zeta in (k ((-1)%Z :: nil)%list) in
  match probe with
  | context [?store ?base (-1)%Z] =>
    is_ground base;
    lazymatch store with
SLOT_SORTS
    end
  end.
"""
