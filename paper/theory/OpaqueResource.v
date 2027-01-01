(* A transfer rule consumes an existing resource. Satisfying every transfer
   rule need not supply a resource at entry. The empty interpretation below
   is the predicate False on every heap, distinct from the empty heap. *)
From Coq Require Import List.
Import ListNotations.

Section OpaqueResource.
  Context {Heap Key : Type}.
  Variable join : Heap -> Heap -> Heap -> Prop.
  Local Notation Pred := (Heap -> Prop).
  Let star (P Q : Pred) (h : Heap) :=
    exists a b, join a b h /\ P a /\ Q b.
  Let entails (P Q : Pred) := forall h, P h -> Q h.
  Let bottom : Pred := fun _ => False.

  (* Fix one address map. The payload predicate is arbitrary. *)
  Variable payload : Key -> Pred.
  Definition transfers (whole : Pred) (rest : list Key -> Pred) :=
    (forall k, entails whole (star (rest [k]) (payload k))) /\
    (forall k, entails (star (rest [k]) (payload k)) whole) /\
    (forall ks k, ~ In k ks ->
       entails (rest ks) (star (rest (k :: ks)) (payload k))) /\
    (forall ks k,
       entails (star (rest (k :: ks)) (payload k)) (rest ks)) /\
    (forall k, entails (star (payload k) whole) (star (payload k) (rest [k]))).

  Lemma empty_transfers : transfers bottom (fun _ => bottom).
  Proof.
    unfold transfers, entails, star, bottom.
    repeat split; intros; first [contradiction |
      destruct H as (? & ? & _ & A & B); contradiction].
  Qed.

  (* A precondition can quantify over bindings and own any additional cells.
     Demanding a subheap in the opaque resource is the only restriction. *)
  Context {Binding : Type}.
  Variable pre : Pred -> Binding -> Pred.
  Hypothesis demands : forall R b h, pre R b h -> exists part, R part.

  Theorem transfers_do_not_admit :
    ~ (forall R S, transfers R S -> exists b, ~ entails (pre R b) bottom).
  Proof.
    intro admit_all.
    destruct (admit_all _ _ empty_transfers) as [b live].
    apply live. intros h H.
    destruct (demands _ _ _ H) as [part impossible]. exact impossible.
  Qed.
End OpaqueResource.
