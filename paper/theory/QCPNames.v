From Coq Require Import String List ZArith Morphisms.
Require Import DecisionCore QCPTranslation.
Import ListNotations.
Local Open Scope Z_scope.

(* The nearest lexical binder comes first. Even a dead disjunct must
   resolve every name before the guard can be compiled. *)
Fixpoint seek (x : string) (ns : list string) : option (slot (length ns)) :=
  match ns as ys return option (slot (length ys)) with
  | [] => None
  | y :: ys => if String.eqb x y then Some First else option_map Next (seek x ys)
  end.

Fixpoint read_name (x : string) (ns : list string) :
    values (length ns) -> option Z :=
  match ns as ys return values (length ys) -> option Z with
  | [] => fun _ => None
  | y :: ys => fun v => if String.eqb x y then Some (v First)
                         else read_name x ys (fun i => v (Next i))
  end.

Lemma seek_spec x ns v :
  option_map v (seek x ns) = read_name x ns v.
Proof.
  induction ns as [|y ns IH]; cbn; [reflexivity|].
  destruct (String.eqb x y); [reflexivity|].
  rewrite <- (IH (fun i => v (Next i))). now destruct (seek x ns).
Qed.

Inductive expr :=
| Num (z : Z) | Name (x : string)
| Sum (l r : expr) | Multiple (z : Z) (a : expr).
Inductive predicate :=
| Pure (b : bool) | Le (a b : expr) | EqZ (a b : expr)
| Conj (a b : predicate) | Disj (a b : predicate) | Neg (a : predicate).

Definition lift2 {A B} (f : A -> A -> B) (x y : option A) :=
  match x,y with Some a,Some b => Some (f a b) | _,_ => None end.

Section Scope.
  Variables args ghosts locals : list string.
  Local Notation na := (length args).
  Local Notation nw := (length ghosts).
  Local Notation n := (length locals).
  Local Notation T := (term na nw n).
  Local Notation P := (condition na nw n).

  Definition resolve (x : string) : option T :=
    match seek x locals with
    | Some i => Some (Local na nw n i)
    | None =>
      match seek x ghosts with
      | Some i => Some (WithVar na nw n i)
      | None => option_map (Argument na nw n) (seek x args)
      end
    end.

  Fixpoint scope t : option T :=
    match t with
    | Num z => Some (Numeral na nw n z)
    | Name x => resolve x
    | Sum a b => lift2 (Plus na nw n) (scope a) (scope b)
    | Multiple k a => option_map (Times na nw n k) (scope a)
    end.

  Fixpoint check p : option P :=
    match p with
    | Pure b => Some (Truth na nw n b)
    | Le a b => lift2 (AtMost na nw n) (scope a) (scope b)
    | EqZ a b => lift2 (Equal na nw n) (scope a) (scope b)
    | Conj a b => lift2 (Both na nw n) (check a) (check b)
    | Disj a b => lift2 (Either na nw n) (check a) (check b)
    | Neg a => option_map (Opposite na nw n) (check a)
    end.

  Fixpoint operands_of ts : option (list T) :=
    match ts with
    | [] => Some []
    | t :: rest =>
      match scope t, operands_of rest with
      | Some u, Some us => Some (u :: us) | _,_ => None
      end
    end.

  Variables (np nq : nat) (s : state na nw np nq) (l : values n).

  Definition lookup x :=
    match read_name x locals l with
    | Some v => v
    | None =>
      match read_name x ghosts (logical _ _ _ _ s) with
      | Some v => v
      | None =>
        match read_name x args (arguments _ _ _ _ s) with
        | Some v => v | None => 0 (* unreachable for checked syntax *)
        end
      end
    end.

  Fixpoint interpret t :=
    match t with
    | Num z => z | Name x => lookup x
    | Sum a b => interpret a + interpret b
    | Multiple k a => k * interpret a
    end.

  Fixpoint holds p : Prop :=
    match p with
    | Pure b => b = true | Le a b => interpret a <= interpret b
    | EqZ a b => interpret a = interpret b
    | Conj a b => holds a /\ holds b | Disj a b => holds a \/ holds b
    | Neg a => ~ holds a
    end.

  Lemma scope_spec t u :
    scope t = Some u -> denote _ _ _ _ s l u = interpret t.
  Proof.
    revert u. induction t; cbn; intros u H.
    - inversion H. reflexivity.
    - unfold resolve in H. unfold lookup. rewrite <- !seek_spec.
      destruct (seek x locals); [inversion H; reflexivity|].
      destruct (seek x ghosts); [inversion H; reflexivity|].
      destruct (seek x args); inversion H. reflexivity.
    - destruct (scope t1), (scope t2); inversion H. cbn.
      now rewrite (IHt1 _ eq_refl), (IHt2 _ eq_refl).
    - destruct (scope t); inversion H. cbn. now rewrite (IHt _ eq_refl).
  Qed.

  Lemma check_spec p q :
    check p = Some q -> (satisfies _ _ _ _ s l q <-> holds p).
  Proof.
    revert q. induction p; cbn; intros q H.
    - inversion H. reflexivity.
    - destruct (scope a) eqn:Ha, (scope b) eqn:Hb; inversion H. cbn.
      now rewrite (scope_spec _ _ Ha), (scope_spec _ _ Hb).
    - destruct (scope a) eqn:Ha, (scope b) eqn:Hb; inversion H. cbn.
      now rewrite (scope_spec _ _ Ha), (scope_spec _ _ Hb).
    - destruct (check p1), (check p2); inversion H. cbn.
      now rewrite (IHp1 _ eq_refl), (IHp2 _ eq_refl).
    - destruct (check p1), (check p2); inversion H. cbn.
      now rewrite (IHp1 _ eq_refl), (IHp2 _ eq_refl).
    - destruct (check p); inversion H. cbn. now rewrite (IHp _ eq_refl).
  Qed.

  Lemma operands_spec ts us :
    operands_of ts = Some us -> map (denote _ _ _ _ s l) us = map interpret ts.
  Proof.
    revert us. induction ts as [|t ts IH]; cbn; intros us H.
    - inversion H. reflexivity.
    - destruct (scope t) eqn:Ht, (operands_of ts); inversion H.
      cbn. now rewrite (scope_spec _ _ Ht), (IH _ eq_refl).
  Qed.

  (* Direct equivalence between named satisfaction and the affine guard. *)
  Theorem named_guard {Op} (ops : operations Op) (o : Op)
      p q ts us x rho (loc : slot n -> nat) :
    check p = Some q -> operands_of ts = Some us ->
    represents _ _ _ _ s x -> (forall i, nth (loc i) x 0 = l i) ->
    (eval rho x (lower_assertion ops na nw loc
      (@Build_assertion Op na nw n q o us)) = true <->
     holds p /\ meaning ops o (map interpret ts) []).
  Proof.
    intros Hq Hu Hs Hl. rewrite (@lower_assertion_correct Op ops _ _ _ _ s x Hs rho _ loc l Hl).
    unfold models, payload. cbn. now rewrite (check_spec _ _ Hq), (operands_spec _ _ Hu).
  Qed.
End Scope.
Require Import QCPSpatial QCPInstantiation.
Local Open Scope string_scope.

(* A closed corollary for named scalar contracts, including arbitrary
   With bindings. Result types and argument ranges are explicit guards. *)
Section Scalar.
  Variables args ghosts : list string.
  Variables pre post : predicate.
  Local Notation na := (length args).
  Local Notation nw := (length ghosts).

  Definition elaborate : option (@contract op na nw 0 0) :=
    match QCPNames.check args ghosts [] pre,
          QCPNames.check args ghosts ["__return"] post with
    | Some i, Some o =>
        Some (@Build_contract op na nw 0 0
          [precondition i Emp []] [postcondition o Emp []])
    | _,_ => None
    end.

  Definition named_pair (bs : list (binding na nw)) :=
    exists s : state na nw 0 0,
      Forall (matches _ _ _ _ s) bs /\
      holds args ghosts [] 0 0 s (before _ _ _ _ s) pre /\
      holds args ghosts ["__return"] 0 0 s (after1 _ _ _ _ s) post /\
      holds args ghosts ["__return"] 0 0 s (after2 _ _ _ _ s) post /\
      after1 _ _ _ _ s First <> after2 _ _ _ _ s First.

  Theorem named_pair_correct c bs :
    elaborate = Some c ->
    (QCPInstantiation.check bs c (two true false) = Found <-> named_pair bs).
  Proof.
    unfold elaborate.
    destruct (QCPNames.check args ghosts [] pre) as [i|] eqn:Hi; [|discriminate].
    destruct (QCPNames.check args ghosts ["__return"] post) as [o|] eqn:Ho; [|discriminate].
    intro H. inversion H; subst c.
    rewrite (proj1 (proj2 (proj2 (QCPInstantiation.check_spec bs _ _)))).
    unfold witness, possible, named_pair. apply Morphisms_Prop.ex_iff_morphism. intro s.
    rewrite <- (QCPNames.check_spec args ghosts [] 0 0 s (before _ _ _ _ s) _ _ Hi),
            <- (QCPNames.check_spec args ghosts ["__return"] 0 0 s (after1 _ _ _ _ s) _ _ Ho),
            <- (QCPNames.check_spec args ghosts ["__return"] 0 0 s (after2 _ _ _ _ s) _ _ Ho).
    cbn [requested two requires ensures In].
    split.
    - intros [B [ [a [[<-|[]] [I _]]] [b [d [[<-|[]] [[<-|[]] [[L _] [[R _] D]]]]]]]].
      destruct D as [h [k [_ [_ [[_ D]|[D _]]]]]]; [|discriminate].
      repeat split; assumption.
    - intros [B [I [L [R D]]]]. split; [exact B|].
      split.
      + eexists. split; [left; reflexivity|]. split; [exact I|].
        exists (fun _ => None). intro; reflexivity.
      + do 2 eexists. split; [left; reflexivity|]. split; [left; reflexivity|].
        split; [split; [exact L|exists (fun _ => None); intro; reflexivity]|].
        split; [split; [exact R|exists (fun _ => None); intro; reflexivity]|].
        exists (fun _ => None), (fun _ => None).
        split; [intro; reflexivity|]. split; [intro; reflexivity|]. left. now split.
  Qed.
End Scalar.

Example shadowing :
  resolve ["n"] ["n"] ["n"] "n" = Some (@Local 1 1 1 First).
Proof. reflexivity. Qed.

Example reject_unbound :
  QCPNames.check [] [] [] (Disj (Pure true) (Le (Name "n") (Num 0))) = None.
Proof. reflexivity. Qed.

Example result_unavailable_at_entry :
  elaborate ["x"] [] (EqZ (Name "__return") (Name "x")) (Pure true) = None.
Proof. reflexivity. Qed.
