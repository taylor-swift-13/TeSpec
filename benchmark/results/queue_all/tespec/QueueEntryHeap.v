From Coq Require Import ZArith List String Lia.
From SimpleC.SL Require Import SeparationLogic.
Require Import Logic.LogicGenerator.demo932.Interface.
Require Import TeSpecLayout_d1c59a348ff8eb1de0484185.
Require Import GeneratedLayout.
Import naive_C_Rules.
Local Open Scope string_scope.
Local Open Scope sac.
Local Open Scope Z_scope.
Import GeneratedLayout.AddressNotations.
Lemma fixture_0_1 : ((&(8448 # "int_queueCell" ->ₛ "first") # Int |-> (-1)) ** (&(8448 # "int_queueCell" ->ₛ "next") # Ptr |-> 12288)) |-- CNQueueAux 8448 12288 (cons (-1) (@nil Z)).
Proof. etransitivity; [|apply (guarded_cons 8448 12288 (-1) (@nil Z) 12288); lia].
  cbn [CNQueueAux]. entailer!. Qed.
Lemma fixture_0_0 : ((&(8192 # "int_queueCell" ->ₛ "first") # Int |-> (2)) ** (&(8192 # "int_queueCell" ->ₛ "next") # Ptr |-> 8448)) ** ((&(8448 # "int_queueCell" ->ₛ "first") # Int |-> (-1)) ** (&(8448 # "int_queueCell" ->ₛ "next") # Ptr |-> 12288)) |-- CNQueueAux 8192 12288 (cons (2) (cons (-1) (@nil Z))).
Proof. etransitivity; [|apply (guarded_cons 8192 12288 (2) (cons (-1) (@nil Z)) 8448); lia].
  sep_apply fixture_0_1. entailer!. Qed.
Lemma fixture_1_2 : ((&(8704 # "int_queueCell" ->ₛ "first") # Int |-> (-2147483648)) ** (&(8704 # "int_queueCell" ->ₛ "next") # Ptr |-> 12288)) |-- CNQueueAux 8704 12288 (cons (-2147483648) (@nil Z)).
Proof. etransitivity; [|apply (guarded_cons 8704 12288 (-2147483648) (@nil Z) 12288); lia].
  cbn [CNQueueAux]. entailer!. Qed.
Lemma fixture_1_1 : ((&(8448 # "int_queueCell" ->ₛ "first") # Int |-> (0)) ** (&(8448 # "int_queueCell" ->ₛ "next") # Ptr |-> 8704)) ** ((&(8704 # "int_queueCell" ->ₛ "first") # Int |-> (-2147483648)) ** (&(8704 # "int_queueCell" ->ₛ "next") # Ptr |-> 12288)) |-- CNQueueAux 8448 12288 (cons (0) (cons (-2147483648) (@nil Z))).
Proof. etransitivity; [|apply (guarded_cons 8448 12288 (0) (cons (-2147483648) (@nil Z)) 8704); lia].
  sep_apply fixture_1_2. entailer!. Qed.
Lemma fixture_1_0 : ((&(8192 # "int_queueCell" ->ₛ "first") # Int |-> (2147483647)) ** (&(8192 # "int_queueCell" ->ₛ "next") # Ptr |-> 8448)) ** (((&(8448 # "int_queueCell" ->ₛ "first") # Int |-> (0)) ** (&(8448 # "int_queueCell" ->ₛ "next") # Ptr |-> 8704)) ** ((&(8704 # "int_queueCell" ->ₛ "first") # Int |-> (-2147483648)) ** (&(8704 # "int_queueCell" ->ₛ "next") # Ptr |-> 12288))) |-- CNQueueAux 8192 12288 (cons (2147483647) (cons (0) (cons (-2147483648) (@nil Z)))).
Proof. etransitivity; [|apply (guarded_cons 8192 12288 (2147483647) (cons (0) (cons (-2147483648) (@nil Z))) 8448); lia].
  rewrite fixture_1_1. entailer!. Qed.
