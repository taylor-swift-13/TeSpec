From Coq Require Import List ZArith.
Require Import AffineDecision.
Import ListNotations.
Local Open Scope Z_scope.

Example empty : decide [] = true.
Proof. vm_compute. reflexivity. Qed.

Example constant_gap : decide [([], -1)] = false.
Proof. vm_compute. reflexivity. Qed.

Example parity_gap : decide [([2],1); ([-2],-1)] = false.
Proof. vm_compute. reflexivity. Qed.

Example different_widths :
  decide [([1],-2); ([0;-1],-5); ([-1;1],7)] = true.
Proof. vm_compute. reflexivity. Qed.

Example large_offset :
  decide [([1],-123456789123456789); ([-1],123456789123456789)] = true.
Proof. vm_compute. reflexivity. Qed.

Example inconsistent :
  decide [([1],-123456789123456789); ([-1],123456789123456788)] = false.
Proof. vm_compute. reflexivity. Qed.

Require Import DecisionCore.

Example half_integer : run (And (Le ([2], 1)) (Le ([-2], -1))) = Some false.
Proof. vm_compute. reflexivity. Qed.
Example negative_atom : run (Not (Le ([1], 0))) = Some true.
Proof. vm_compute. reflexivity. Qed.
Example strict_admission :
  run (Or (Constant true) (Residual 4)) = None.
Proof. vm_compute. reflexivity. Qed.
Example signed_division :
  run (divmod_graph (literal (-7)) 3 (literal (-3)) (literal 2)) = Some true.
Proof. vm_compute. reflexivity. Qed.
Definition on := Constant true.
Definition off := Constant false.
Definition a := Build_alternative 0 on on.
Definition b := Build_alternative 1 on on.
(* Two exits with identical guards can have different final bytes. *)
Definition byte (u : alternative) : Z :=
  match observation_slot u with O => 42 | _ => 43 end.
Definition cross := Two (fun u v => Constant (negb (byte u =? byte v))).
Example different_branches :
  answer [Build_path on [a;b]] cross = Some true.
Proof. vm_compute. reflexivity. Qed.
Example different_entries :
  answer [Build_path on [a];Build_path on [b]] cross = Some false.
Proof. vm_compute. reflexivity. Qed.
Example missing_entry :
  answer [Build_path (Residual 3) []] cross = None.
Proof. vm_compute. reflexivity. Qed.
Example entry_only :
  answer [Build_path on []] Entry = Some true.
Proof. vm_compute. reflexivity. Qed.
Example absent_exit :
  answer [Build_path on []] (Member (fun _ => on)) = Some false.
Proof. vm_compute. reflexivity. Qed.

Example vacuous : classify [Build_path off [a]] cross = Invalid.
Proof. vm_compute. reflexivity. Qed.
Example no_pair : classify [Build_path on [a]] cross = Excluded.
Proof. vm_compute. reflexivity. Qed.
Example pair : classify [Build_path on [a;b]] cross = Found.
Proof. vm_compute. reflexivity. Qed.
Example no_coverage : classify [Build_path (Residual 1) []] cross = Outside.
Proof. vm_compute. reflexivity. Qed.
