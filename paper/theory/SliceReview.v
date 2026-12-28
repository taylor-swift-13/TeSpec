(* The two examples from the supplied problem statement. Inputs and
   outputs are ASCII lists. Their visible representations include NUL. *)
From Coq Require Import List ZArith Lia.
From AUXLib Require Import ListLib.
From SimpleC.EE.LLM_bench.Algorithms.manacher Require Import manacher_lib.
From SimpleC.StdLib Require Import string_lib.
Import ListNotations.
Set Implicit Arguments.
Local Open Scope Z_scope.
Local Open Scope list_scope.

Definition babad := [98; 97; 98; 97; 100].
Definition cbbd := [99; 98; 98; 100].
Definition bab := [98; 97; 98].
Definition aba := [97; 98; 97].
Definition bb := [98; 98].

Definition admissible s :=
  valid_string s /\ AlnumString s /\ 1 <= string_length s <= 1000.

Lemma alnum_valid s : AlnumString s -> valid_string s.
Proof.
  intros H. split; intros i I; specialize (H i I); unfold AlnumCode in H; lia.
Qed.

Ltac positions i :=
  let D := fresh in
  assert (i = 0 \/ i = 1 \/ i = 2 \/ i = 3 \/ i = 4) as D by lia;
  destruct D as [->|[->|[->|[->| ->]]]]; try lia.

Theorem example_inputs : admissible babad /\ admissible cbbd.
Proof.
  assert (B : AlnumString babad).
  { intros i I. change (0 <= i < 5) in I. positions i; vm_compute; intuition congruence. }
  assert (C : AlnumString cbbd).
  { intros i I. change (0 <= i < 4) in I. positions i; vm_compute; intuition congruence. }
  split; split; try (apply alnum_valid; assumption).
  all: split; [assumption|vm_compute; intuition congruence].
Qed.

(* For a segment at least as long as the supplied answer, even its
   endpoint equality leaves only the possible maximizing offsets. *)
Ltac endpoints l n size target :=
  intros [L [D [B H]]] M;
  change (l + n <= size) in B;
  specialize (H 0 ltac:(lia));
  let E := fresh in
    assert (n = target \/ n = target + 1 \/ n = target + 2) as E by lia;
    destruct E as [->|[->| ->]];
    assert (l = 0 \/ l = 1 \/ l = 2) as E by lia;
    destruct E as [->|[->| ->]]; try lia; discriminate H.

Lemma babad_bound l n :
  PalindromeSegment babad l n -> 3 <= n -> n = 3 /\ (l = 0 \/ l = 1).
Proof. endpoints l n 5 3. Qed.

Lemma cbbd_bound l n :
  PalindromeSegment cbbd l n -> 2 <= n -> n = 2 /\ l = 1.
Proof. endpoints l n 4 2. Qed.

Ltac segment :=
  unfold PalindromeSegment; repeat split; try (vm_compute; congruence);
  intros i I; positions i; reflexivity.

Theorem babad_results out n :
  LongestPalindromeResult babad out n <->
  n = 3 /\ (out = bab \/ out = aba).
Proof.
  assert (P : PalindromeSegment babad 0 3) by segment.
  assert (Q : PalindromeSegment babad 1 3) by segment.
  assert (U : forall i k, PalindromeSegment babad i k -> k <= 3).
  { intros i k H. destruct (Z_le_gt_dec k 3); [assumption|].
    destruct (babad_bound H ltac:(lia)). lia. }
  split.
  - intros [_ [i [E [H M]]]].
    destruct (babad_bound H (M _ _ P)) as [-> [->| ->]]; subst out;
      split; try reflexivity; [left|right]; reflexivity.
  - intros [-> [->| ->]]; split; try reflexivity.
    + exists 0. split; [reflexivity|auto].
    + exists 1. split; [reflexivity|auto].
Qed.

Theorem cbbd_results out n :
  LongestPalindromeResult cbbd out n <-> n = 2 /\ out = bb.
Proof.
  assert (P : PalindromeSegment cbbd 1 2) by segment.
  split.
  - intros [_ [i [E [H M]]]].
    destruct (cbbd_bound H (M _ _ P)) as [-> ->]. subst out. now split.
  - intros [-> ->]. split; [reflexivity|]. exists 1. split; [reflexivity|].
    split; [exact P|]. intros i k H. destruct (Z_le_gt_dec k 2); [assumption|].
    destruct (cbbd_bound H ltac:(lia)). lia.
Qed.

Theorem distinct_buffers :
  LongestPalindromeResult babad bab 3 /\ LongestPalindromeResult babad aba 3 /\
  c_string bab <> c_string aba.
Proof.
  rewrite !babad_results. split; [auto|]. split; [auto|discriminate].
Qed.

Theorem shorter_rejected :
  PalindromeSegment babad 0 1 /\ ~ LongestPalindromeResult babad [98] 1.
Proof.
  split; [segment|]. rewrite babad_results. lia.
Qed.
