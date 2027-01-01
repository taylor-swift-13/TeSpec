"""Witnesses for partitions of a sequence in a separation entailment.

Infer one cut from a typed interval on the requested side. Source contents
can be closed or symbolic. A join uses adjacent owned intervals, never
numeric adjacency alone. Rocq checks the cut, cells, pure facts and frame
on the same branch. No fresh VC, axiom or program-specific hint is needed.
"""
from .qcp_import import ARRAYS

# A measured run of a relation is only a witness for the existential.
# Prove universally quantified guards by finite elimination only if their
# hypotheses entail the interval cover. Inversion must close every case.
OBSERVED_FACTS = r"""
Ltac observation_guard :=
  hnf; repeat split; intros;
  repeat match goal with H : _ /\ _ |- _ => destruct H end;
  try lia; try reflexivity; repeat fixed_integer;
  first [solve [vm_compute; easy | constructor]
        | match goal with H : ?P |- _ =>
            solve [inversion H; subst; simpl in *; first [contradiction | lia]]
          end].
Ltac observation_premise :=
 first [solve [assumption | reflexivity | lia] | solve [observation_guard] | bound_pure].
Ltac entry_fact ::=
 first [solve [observation_guard] | solve [apply_visible observation_premise] | bound_pure].
"""

# Projection retains the source predicate. Bounds recovered from its proof
# also justify the changes of coordinates at a join or a subinterval.
_RELATIONS = r"""
Ltac interval_projection :=
 match goal with H : ?P |- _ =>
  let Q := eval hnf in P in
  lazymatch Q with
  | _ /\ _ => first [exact (proj1 H) | exact (proj2 H)]
  end
 end.
Ltac interval_length :=
  let learn prf x :=
    lazymatch x with
    | @eq Z _ _ =>
       lazymatch x with context [Zlength _] => idtac end;
       tryif match goal with _ : x |- _ => idtac end then fail else
       let L := fresh in pose proof prf as L
    end in
  let rec dive prf t n :=
    lazymatch n with
    | O => fail
    | S ?k =>
       lazymatch t with
       | ?X /\ ?Y =>
          first [let m := constr:(proj1 prf) in learn m X |
            let m := constr:(proj2 prf) in dive m Y k]
       | _ => learn prf t
       end
    end in
  match goal with
  | H : ?P |- _ =>
    let Q := eval hnf in P in
    lazymatch Q with _ /\ _ => dive H Q 12%nat end
  end.
Ltac interval_instantiate :=
 match goal with
 | H : forall k : Z, _ -> _ |- context [Znth ?i _ _] =>
    let R := fresh in pose proof (H i ltac:(lia)) as R; lia
 end.
Ltac interval_read :=
 intros;
 repeat match goal with H : _ /\ _ |- _ => destruct H end;
 repeat first [rewrite Znth_sublist0 by lia
              |rewrite Znth_sublist by lia
              |rewrite Zlength_sublist by lia
              |rewrite Zlength_app];
 first [solve [lia|interval_instantiate] |
   lazymatch goal with |-context[Znth ?i (?x ++ ?y) _]=>
      destruct (Z_lt_ge_dec i (Zlength x));
       [rewrite !app_Znth1 by lia | rewrite !app_Znth2 by lia;
        rewrite !Znth_sublist by lia;
        match goal with |-context[Znth ?k _ _]=>replace k with i by lia end];
      first [solve [lia | interval_instantiate] | split; interval_instantiate]
   end].
Ltac interval_relation :=
  first [solve [assumption | reflexivity | lia | interval_projection | interval_instantiate]
        |repeat interval_length;
         first [solve [interval_read]
         |solve [imported_step]
         |solve [match goal with |- context [sublist ?i ?j ?l] =>
           replace (sublist i j l) with (sublist i (Zlength l) l)
               by (f_equal; lia); imported_step end]]].
"""

_CLOSED = r"""
Ltac interval_conjuncts :=
 repeat match goal with H : ?P |- _ =>
   lazymatch P with _ /\ _ => destruct H | _ =>
    let p := eval hnf in P in
    lazymatch p with _ /\ _ => change p in H; destruct H end end end.
Ltac interval_leaf :=
 first [solve [assumption | reflexivity | lia | finite_permutation]
       | solve [match goal with |- context[Zlength ?l] => is_ground l;
             let n := eval vm_compute in (Zlength l) in change (Zlength l) with n; lia end]
       | solve [split_index; first [lia | vm_compute; easy | reflexivity]]].
Ltac closed_interval :=
 let rec go fuel :=
 first [interval_leaf | lazymatch fuel with
   | S ?d => hnf; lazymatch goal with
     | |- ex _ => exists 0%Z; go d
     | |- _ /\ _ => split; go d
     | |- forall _, _ => intros; interval_conjuncts; go d
     end end] in
 repeat split; intros; interval_conjuncts; go 7%nat.
"""

# Try the same cut in its two representations. If the destination is a
# pair of slices, keep the original word as their shared witness. If the
# remainder is observed cell by cell, compute the requested prefix and
# leave ArraySimplify to justify every individual address.
_PARTITION = r"""
Ltac partition_ARRAY :=
 lazymatch goal with |- ?lhs |-- ?rhs =>
   first [
    match lhs with context [ARRAY.full ?p ?sz ?xs] =>
     match rhs with context [ARRAY.seg p 0%Z ?n _] =>
       first [
         match rhs with context [ARRAY.seg p n sz _] =>
           Exists xs;
           sep_apply (ARRAY.full_split_to_seg p n sz xs ltac:(lia));
           entailer!; interval_relation
         end
        | is_ground n; is_ground xs;
          let v := eval vm_compute in xs in
          cut_target v;
          let w := eval vm_compute in (sublist 0 n v) in
          cut_target w; change xs with v; Exists w;
          ARRAY.ArraySimplify; entailer!; closed_interval]
     end
    end
   | match lhs with context [ARRAY.seg ?p 0%Z ?n ?xs] =>
       match lhs with context [ARRAY.seg p n ?sz ?ys] =>
        match rhs with context [ARRAY.full p sz _] =>
         sep_apply (ARRAY.seg_merge_to_full p 0 n sz xs ys ltac:(lia));
         repeat first [rewrite Z.mul_0_l | rewrite Z.add_0_r | rewrite Z.sub_0_r];
         Exists (xs ++ ys)%list; entailer!; interval_relation
        end
       end
     end]
 end.
"""


def intervals(bodies):
    """Emit tactics only for array interfaces actually mentioned by these roots."""
    used, targets = set(), set()
    for root, body in bodies.items():
        for array in ARRAYS:
            if array + ".seg " in body and ("sublist " in body or
                    (array + ".full " in body and "EX " in body)):
                used.add(array)
                targets.add(root)
    if not targets:
        return "", targets
    rules = ["solve [partition_" + a + "]" for a in sorted(used)]
    rules.append("solve [entailer!; interval_relation]")
    definitions = "".join(_PARTITION.replace("ARRAY", a) for a in sorted(used))
    return _RELATIONS + _CLOSED + definitions + r"""
Ltac interval_arm := intros; first [""" + " | ".join(rules) + r"""].
Ltac interval_views :=
 lazymatch goal with
 | |- _ \/ _ => first [solve [right; interval_arm] | left; interval_arm]
 | _ => interval_arm
 end.
""", targets
