From Coq Require Import List ZArith.
Require Import p094_skjkasdkd.
Import ListNotations.
Local Open Scope Z_scope.
Ltac contains_factor rel :=
  unfold rel; intros H; decompose [and ex] H;
  match goal with
  | E : ?s = _ |- List.In ?n ?s =>
      rewrite E; repeat rewrite in_app_iff; simpl; tauto
  end.
Ltac by_reduction := vm_compute; intuition discriminate.

Require Import GroundIntervals.

Require Import GroundRelations OutputWitnesses.

Example observed_0 : (list_int_range [0; 3; 2; 1; 3; 5; 7; 4; 5; 5; 5; 2; 181; 32; 4; 32; 3; 2; 32; 324; 4; 3]).
Proof. check_interval list_int_range. Qed.
Print Assumptions observed_0.

Example observed_1 : (problem_94_pre [0; 3; 2; 1; 3; 5; 7; 4; 5; 5; 5; 2; 181; 32; 4; 32; 3; 2; 32; 324; 4; 3]).
Proof. solve [relation_closure]. Qed.
Print Assumptions observed_1.

Example observed_2 : ~ (problem_94_spec [0; 3; 2; 1; 3; 5; 7; 4; 5; 5; 5; 2; 181; 32; 4; 32; 3; 2; 32; 324; 4; 3] 7).
Proof. solve [deny_observation]. Qed.
Print Assumptions observed_2.

Example observed_3 : (list_int_range [0; 724; 32; 71; 99; 32; 6; 0; 5; 91; 83; 0; 5; 6]).
Proof. check_interval list_int_range. Qed.
Print Assumptions observed_3.

Example observed_4 : (problem_94_pre [0; 724; 32; 71; 99; 32; 6; 0; 5; 91; 83; 0; 5; 6]).
Proof. solve [relation_closure]. Qed.
Print Assumptions observed_4.

Example observed_5 : (problem_94_spec [0; 724; 32; 71; 99; 32; 6; 0; 5; 91; 83; 0; 5; 6] 11).
Proof. solve [prove_observation]. Qed.
Print Assumptions observed_5.
