structure Str_Literal =
struct

fun map f [] = []
  | map f (x :: xs) = f x :: map f xs; (* deliberate clone not relying on List._ module *)

fun check_ascii (k : IntInf.int) =
  if 0 <= k andalso k < 128
  then k
  else raise Fail "Non-ASCII character in literal";

val char_of_ascii = Char.chr o IntInf.toInt o check_ascii;

val ascii_of_char = check_ascii o IntInf.fromInt o Char.ord;

val literal_of_asciis = String.implode o map char_of_ascii;

val asciis_of_literal = map ascii_of_char o String.explode;

end;

structure MDP_Certificate_Checker : sig
  type nat
  type num
  type char
  val nat_of_integer : IntInf.int -> nat
  datatype int = Int_of_integer of IntInf.int
  type rat_pair
  val integer_of_int : int -> IntInf.int
  type rat
  type real
  val one_int : int
  datatype enat = Enat of nat | Infinity_enat
  type ereal
  type ennreal
  val infinity_ennreala : ennreal
  type ('a, 'b) sum
  type imdp
  datatype cert_code =
    Cert_pmax of
      ennreal Vector.vector * enat Vector.vector * ennreal Vector.vector
    | Cert_pmin of
        ennreal Vector.vector * enat Vector.vector * ennreal Vector.vector
    | Cert_rmax of
        ennreal Vector.vector * enat Vector.vector * ennreal Vector.vector *
          enat Vector.vector
    | Cert_rmin of
        ennreal Vector.vector * enat Vector.vector * ennreal Vector.vector *
          enat Vector.vector
  type imdp_reach
  type check_cert_error
  type check_cert_result
  type cert_result
  datatype 'a result = Result of 'a | Error of string list
  val ennreal : real -> ennreal
  val fract_to_real : int -> int -> real
  val check_certificate : imdp_reach -> cert_code -> cert_result
  val real_nonneg : real -> bool
  val convert_cert :
    (nat * (nat * ((nat * real) list * real))) list ->
      nat list * cert_code -> (imdp_reach * cert_code) result
  val elim_cert_result :
    cert_result result -> (check_cert_result result -> unit) -> unit
  val real_of_int_code : int -> real
  val show_cert_result : check_cert_result result -> string
  val parse_certificate : string -> string -> (imdp_reach * cert_code) result
  val certificate_checker : string -> string -> cert_result result
  val certificate_checker_parsed :
    (nat * (nat * ((nat * real) list * real))) list ->
      nat list * cert_code -> cert_result result
end = struct

datatype nat = Nat of IntInf.int;

fun integer_of_nat (Nat x) = x;

fun equal_nata m n = (((integer_of_nat m) : IntInf.int) = (integer_of_nat n));

type 'a equal = {equal : 'a -> 'a -> bool};
val equal = #equal : 'a equal -> 'a -> 'a -> bool;

val equal_nat = {equal = equal_nata} : nat equal;

fun apsnd f (x, y) = (x, f y);

datatype num = One | Bit0 of num | Bit1 of num;

fun divmod_integer k l =
  (if ((k : IntInf.int) = (0 : IntInf.int))
    then ((0 : IntInf.int), (0 : IntInf.int))
    else (if IntInf.< ((0 : IntInf.int), l)
           then (if IntInf.< ((0 : IntInf.int), k)
                  then IntInf.divMod (IntInf.abs k, IntInf.abs l)
                  else let
                         val (r, s) =
                           IntInf.divMod (IntInf.abs k, IntInf.abs l);
                       in
                         (if ((s : IntInf.int) = (0 : IntInf.int))
                           then (IntInf.~ r, (0 : IntInf.int))
                           else (IntInf.- (IntInf.~ r, (1 : IntInf.int)),
                                  IntInf.- (l, s)))
                       end)
           else (if ((l : IntInf.int) = (0 : IntInf.int))
                  then ((0 : IntInf.int), k)
                  else apsnd IntInf.~
                         (if IntInf.< (k, (0 : IntInf.int))
                           then IntInf.divMod (IntInf.abs k, IntInf.abs l)
                           else let
                                  val (r, s) =
                                    IntInf.divMod (IntInf.abs k, IntInf.abs l);
                                in
                                  (if ((s : IntInf.int) = (0 : IntInf.int))
                                    then (IntInf.~ r, (0 : IntInf.int))
                                    else (IntInf.- (IntInf.~
              r, (1 : IntInf.int)),
   IntInf.- (IntInf.~ l, s)))
                                end))));

fun snd (x1, x2) = x2;

fun modulo_integer k l = snd (divmod_integer k l);

fun modulo_nat m n = Nat (modulo_integer (integer_of_nat m) (integer_of_nat n));

fun fst (x1, x2) = x1;

fun divide_integer k l = fst (divmod_integer k l);

fun divide_nat m n = Nat (divide_integer (integer_of_nat m) (integer_of_nat n));

datatype char = Chr of IntInf.int;

val char_0x39 : char = Chr (57 : IntInf.int);

val char_0x38 : char = Chr (56 : IntInf.int);

val char_0x37 : char = Chr (55 : IntInf.int);

val char_0x36 : char = Chr (54 : IntInf.int);

val char_0x35 : char = Chr (53 : IntInf.int);

val char_0x34 : char = Chr (52 : IntInf.int);

val char_0x33 : char = Chr (51 : IntInf.int);

val char_0x32 : char = Chr (50 : IntInf.int);

val char_0x31 : char = Chr (49 : IntInf.int);

val char_0x30 : char = Chr (48 : IntInf.int);

type 'a ord = {less_eq : 'a -> 'a -> bool, less : 'a -> 'a -> bool};
val less_eq = #less_eq : 'a ord -> 'a -> 'a -> bool;
val less = #less : 'a ord -> 'a -> 'a -> bool;

fun max A_ a b = (if less_eq A_ a b then b else a);

val ord_integer =
  {less_eq = (fn a => fn b => IntInf.<= (a, b)),
    less = (fn a => fn b => IntInf.< (a, b))}
  : IntInf.int ord;

fun nat_of_integer k = Nat (max ord_integer (0 : IntInf.int) k);

val zero_nat : nat = Nat (0 : IntInf.int);

val one_nat : nat = Nat (1 : IntInf.int);

fun string_of_digit n =
  (if equal_nata n zero_nat then [char_0x30]
    else (if equal_nata n one_nat then [char_0x31]
           else (if equal_nata n (nat_of_integer (2 : IntInf.int))
                  then [char_0x32]
                  else (if equal_nata n (nat_of_integer (3 : IntInf.int))
                         then [char_0x33]
                         else (if equal_nata n (nat_of_integer (4 : IntInf.int))
                                then [char_0x34]
                                else (if equal_nata n
   (nat_of_integer (5 : IntInf.int))
                                       then [char_0x35]
                                       else (if equal_nata n
          (nat_of_integer (6 : IntInf.int))
      then [char_0x36]
      else (if equal_nata n (nat_of_integer (7 : IntInf.int)) then [char_0x37]
             else (if equal_nata n (nat_of_integer (8 : IntInf.int))
                    then [char_0x38] else [char_0x39])))))))));

fun less_nat m n = IntInf.< (integer_of_nat m, integer_of_nat n);

fun shows_string x = (fn a => x @ a);

fun showsp_nat p n =
  (if less_nat n (nat_of_integer (10 : IntInf.int))
    then shows_string (string_of_digit n)
    else showsp_nat p (divide_nat n (nat_of_integer (10 : IntInf.int))) o
           shows_string
             (string_of_digit
               (modulo_nat n (nat_of_integer (10 : IntInf.int)))));

fun shows_prec_nat x = showsp_nat x;

val char_0x5D : char = Chr (93 : IntInf.int);

val char_0x5B : char = Chr (91 : IntInf.int);

val char_0x2C : char = Chr (44 : IntInf.int);

val char_0x20 : char = Chr (32 : IntInf.int);

fun shows_sep s sep [] = shows_string []
  | shows_sep s sep [x] = s x
  | shows_sep s sep (x :: v :: va) = s x o sep o shows_sep s sep (v :: va);

fun null [] = true
  | null (x :: xs) = false;

fun shows_list_gen showsx e l s r xs =
  (if null xs then shows_string e
    else shows_string l o shows_sep showsx (shows_string s) xs o
           shows_string r);

fun showsp_list s p xs =
  shows_list_gen (s zero_nat) [char_0x5B, char_0x5D] [char_0x5B]
    [char_0x2C, char_0x20] [char_0x5D] xs;

fun shows_list_nat x = showsp_list shows_prec_nat zero_nat x;

type 'a show =
  {shows_prec : nat -> 'a -> char list -> char list,
    shows_list : 'a list -> char list -> char list};
val shows_prec = #shows_prec : 'a show -> nat -> 'a -> char list -> char list;
val shows_list = #shows_list : 'a show -> 'a list -> char list -> char list;

val show_nat = {shows_prec = shows_prec_nat, shows_list = shows_list_nat} :
  nat show;

datatype int = Int_of_integer of IntInf.int;

datatype rat_pair = Abs_rat_pair of (int * int);

fun rep_rat_pair (Abs_rat_pair x) = x;

fun integer_of_int (Int_of_integer k) = k;

fun times_int k l =
  Int_of_integer (IntInf.* (integer_of_int k, integer_of_int l));

fun plus_int k l =
  Int_of_integer (IntInf.+ (integer_of_int k, integer_of_int l));

fun add_rat_pair xb xc =
  Abs_rat_pair
    (let
       val (n1, d1) = rep_rat_pair xb;
     in
       (fn (n2, d2) =>
         (plus_int (times_int n1 d2) (times_int n2 d1), times_int d1 d2))
     end
      (rep_rat_pair xc));

datatype rat = Frct of rat_pair;

fun plus_rat (Frct a) (Frct b) = Frct (add_rat_pair a b);

datatype real = Ratreal of rat;

fun plus_reala (Ratreal x) (Ratreal y) = Ratreal (plus_rat x y);

type 'a plus = {plus : 'a -> 'a -> 'a};
val plus = #plus : 'a plus -> 'a -> 'a -> 'a;

val plus_real = {plus = plus_reala} : real plus;

val zero_int : int = Int_of_integer (0 : IntInf.int);

val one_int : int = Int_of_integer (1 : IntInf.int);

val zero_rat_pair : rat_pair = Abs_rat_pair (zero_int, one_int);

val zero_rat : rat = Frct zero_rat_pair;

val zero_reala : real = Ratreal zero_rat;

type 'a zero = {zero : 'a};
val zero = #zero : 'a zero -> 'a;

val zero_real = {zero = zero_reala} : real zero;

type 'a semigroup_add = {plus_semigroup_add : 'a plus};
val plus_semigroup_add = #plus_semigroup_add : 'a semigroup_add -> 'a plus;

type 'a monoid_add =
  {semigroup_add_monoid_add : 'a semigroup_add, zero_monoid_add : 'a zero};
val semigroup_add_monoid_add = #semigroup_add_monoid_add :
  'a monoid_add -> 'a semigroup_add;
val zero_monoid_add = #zero_monoid_add : 'a monoid_add -> 'a zero;

val semigroup_add_real = {plus_semigroup_add = plus_real} : real semigroup_add;

val monoid_add_real =
  {semigroup_add_monoid_add = semigroup_add_real, zero_monoid_add = zero_real} :
  real monoid_add;

fun integer_of_char (Chr x) = x;

fun equal_chara c d =
  (((integer_of_char c) : IntInf.int) = (integer_of_char d));

val equal_char = {equal = equal_chara} : char equal;

fun shows_prec_char p c = (fn a => c :: a);

fun shows_list_char cs = shows_string cs;

val show_char = {shows_prec = shows_prec_char, shows_list = shows_list_char} :
  char show;

fun less_eq_char c d = IntInf.<= (integer_of_char c, integer_of_char d);

fun less_char c d = IntInf.< (integer_of_char c, integer_of_char d);

val ord_char = {less_eq = less_eq_char, less = less_char} : char ord;

type 'a preorder = {ord_preorder : 'a ord};
val ord_preorder = #ord_preorder : 'a preorder -> 'a ord;

type 'a order = {preorder_order : 'a preorder};
val preorder_order = #preorder_order : 'a order -> 'a preorder;

val preorder_char = {ord_preorder = ord_char} : char preorder;

val order_char = {preorder_order = preorder_char} : char order;

type 'a linorder = {order_linorder : 'a order};
val order_linorder = #order_linorder : 'a linorder -> 'a order;

val linorder_char = {order_linorder = order_char} : char linorder;

datatype enat = Enat of nat | Infinity_enat;

fun equal_enata (Enat nat) Infinity_enat = false
  | equal_enata Infinity_enat (Enat nat) = false
  | equal_enata (Enat nata) (Enat nat) = equal_nata nata nat
  | equal_enata Infinity_enat Infinity_enat = true;

val equal_enat = {equal = equal_enata} : enat equal;

val one_enata : enat = Enat one_nat;

type 'a one = {one : 'a};
val one = #one : 'a one -> 'a;

val one_enat = {one = one_enata} : enat one;

fun plus_nat m n = Nat (IntInf.+ (integer_of_nat m, integer_of_nat n));

fun plus_enata q Infinity_enat = Infinity_enat
  | plus_enata Infinity_enat q = Infinity_enat
  | plus_enata (Enat m) (Enat n) = Enat (plus_nat m n);

val plus_enat = {plus = plus_enata} : enat plus;

val zero_enata : enat = Enat zero_nat;

val zero_enat = {zero = zero_enata} : enat zero;

fun less_eq_nat m n = IntInf.<= (integer_of_nat m, integer_of_nat n);

fun less_eq_enat Infinity_enat (Enat n) = false
  | less_eq_enat q Infinity_enat = true
  | less_eq_enat (Enat m) (Enat n) = less_eq_nat m n;

fun less_enat Infinity_enat q = false
  | less_enat (Enat m) Infinity_enat = true
  | less_enat (Enat m) (Enat n) = less_nat m n;

val ord_enat = {less_eq = less_eq_enat, less = less_enat} : enat ord;

type 'a zero_neq_one = {one_zero_neq_one : 'a one, zero_zero_neq_one : 'a zero};
val one_zero_neq_one = #one_zero_neq_one : 'a zero_neq_one -> 'a one;
val zero_zero_neq_one = #zero_zero_neq_one : 'a zero_neq_one -> 'a zero;

val zero_neq_one_enat =
  {one_zero_neq_one = one_enat, zero_zero_neq_one = zero_enat} :
  enat zero_neq_one;

type 'a infinity = {infinity : 'a};
val infinity = #infinity : 'a infinity -> 'a;

val infinity_enat = {infinity = Infinity_enat} : enat infinity;

fun equal_int k l = (((integer_of_int k) : IntInf.int) = (integer_of_int l));

fun rat_pair_eq xa xc =
  let
    val (n1, d1) = rep_rat_pair xa;
  in
    (fn (n2, d2) => equal_int (times_int n1 d2) (times_int n2 d1))
  end
    (rep_rat_pair xc);

fun equal_rat (Frct x) (Frct y) = rat_pair_eq x y;

fun equal_real (Ratreal x) (Ratreal y) = equal_rat x y;

datatype ereal = Ereal of real | PInfty | MInfty;

fun equal_ereal PInfty MInfty = false
  | equal_ereal MInfty PInfty = false
  | equal_ereal (Ereal x1) MInfty = false
  | equal_ereal MInfty (Ereal x1) = false
  | equal_ereal (Ereal x1) PInfty = false
  | equal_ereal PInfty (Ereal x1) = false
  | equal_ereal (Ereal x1) (Ereal y1) = equal_real x1 y1
  | equal_ereal MInfty MInfty = true
  | equal_ereal PInfty PInfty = true;

fun less_int k l = IntInf.< (integer_of_int k, integer_of_int l);

fun rat_pair_less xa xc =
  let
    val (a, b) = rep_rat_pair xa;
  in
    (fn (c, d) =>
      let
        val da = times_int b d;
      in
        less_int (times_int (times_int a d) da) (times_int (times_int c b) da)
      end)
  end
    (rep_rat_pair xc);

fun less_rat (Frct x) (Frct y) = rat_pair_less x y;

fun less_real (Ratreal x) (Ratreal y) = less_rat x y;

fun less_ereal (Ereal x) (Ereal y) = less_real x y
  | less_ereal PInfty a = false
  | less_ereal a MInfty = false
  | less_ereal (Ereal x) PInfty = true
  | less_ereal MInfty (Ereal r) = true
  | less_ereal MInfty PInfty = true;

fun less_eq_ereal x y = less_ereal x y orelse equal_ereal x y;

val ord_ereal = {less_eq = less_eq_ereal, less = less_ereal} : ereal ord;

datatype ennreal = E2ennreal of ereal;

fun enn2ereal (E2ennreal x) = x;

fun equal_ennreala x y = equal_ereal (enn2ereal x) (enn2ereal y);

val equal_ennreal = {equal = equal_ennreala} : ennreal equal;

val one_rat_pair : rat_pair = Abs_rat_pair (one_int, one_int);

val one_rat : rat = Frct one_rat_pair;

val one_real : real = Ratreal one_rat;

val one_ereal : ereal = Ereal one_real;

val one_ennreala : ennreal = E2ennreal one_ereal;

val one_ennreal = {one = one_ennreala} : ennreal one;

fun plus_ereal (Ereal r) (Ereal p) = Ereal (plus_reala r p)
  | plus_ereal PInfty a = PInfty
  | plus_ereal a PInfty = PInfty
  | plus_ereal (Ereal r) MInfty = MInfty
  | plus_ereal MInfty (Ereal p) = MInfty
  | plus_ereal MInfty MInfty = MInfty;

fun plus_ennreala xb xc = E2ennreal (plus_ereal (enn2ereal xb) (enn2ereal xc));

val plus_ennreal = {plus = plus_ennreala} : ennreal plus;

val zero_ereal : ereal = Ereal zero_reala;

val zero_ennreala : ennreal = E2ennreal zero_ereal;

val zero_ennreal = {zero = zero_ennreala} : ennreal zero;

fun mul_rat_pair xb xc =
  Abs_rat_pair
    (let
       val (n1, d1) = rep_rat_pair xb;
     in
       (fn (n2, d2) => (times_int n1 n2, times_int d1 d2))
     end
      (rep_rat_pair xc));

fun times_rat (Frct a) (Frct b) = Frct (mul_rat_pair a b);

fun times_real (Ratreal x) (Ratreal y) = Ratreal (times_rat x y);

fun times_ereal (Ereal r) (Ereal p) = Ereal (times_real r p)
  | times_ereal (Ereal r) PInfty =
    (if equal_real r zero_reala then zero_ereal
      else (if less_real zero_reala r then PInfty else MInfty))
  | times_ereal PInfty (Ereal r) =
    (if equal_real r zero_reala then zero_ereal
      else (if less_real zero_reala r then PInfty else MInfty))
  | times_ereal (Ereal r) MInfty =
    (if equal_real r zero_reala then zero_ereal
      else (if less_real zero_reala r then MInfty else PInfty))
  | times_ereal MInfty (Ereal r) =
    (if equal_real r zero_reala then zero_ereal
      else (if less_real zero_reala r then MInfty else PInfty))
  | times_ereal PInfty PInfty = PInfty
  | times_ereal MInfty PInfty = MInfty
  | times_ereal PInfty MInfty = MInfty
  | times_ereal MInfty MInfty = PInfty;

fun times_ennreala xb xc =
  E2ennreal (times_ereal (enn2ereal xb) (enn2ereal xc));

type 'a times = {times : 'a -> 'a -> 'a};
val times = #times : 'a times -> 'a -> 'a -> 'a;

val times_ennreal = {times = times_ennreala} : ennreal times;

fun less_eq_ennreal xa xc = less_eq_ereal (enn2ereal xa) (enn2ereal xc);

fun less_ennreal xa xc = less_ereal (enn2ereal xa) (enn2ereal xc);

val ord_ennreal = {less_eq = less_eq_ennreal, less = less_ennreal} :
  ennreal ord;

val semigroup_add_ennreal = {plus_semigroup_add = plus_ennreal} :
  ennreal semigroup_add;

val monoid_add_ennreal =
  {semigroup_add_monoid_add = semigroup_add_ennreal,
    zero_monoid_add = zero_ennreal}
  : ennreal monoid_add;

val top_ereal : ereal = PInfty;

val top_ennreal : ennreal = E2ennreal top_ereal;

val infinity_ennreala : ennreal = top_ennreal;

val infinity_ennreal = {infinity = infinity_ennreala} : ennreal infinity;

datatype ('a, 'b) sum = Inl of 'a | Inr of 'b;

datatype imdp =
  Abs_imdp of (((nat * real) list * real) Vector.vector) Vector.vector;

datatype cert_code =
  Cert_pmax of
    ennreal Vector.vector * enat Vector.vector * ennreal Vector.vector
  | Cert_pmin of
      ennreal Vector.vector * enat Vector.vector * ennreal Vector.vector
  | Cert_rmax of
      ennreal Vector.vector * enat Vector.vector * ennreal Vector.vector *
        enat Vector.vector
  | Cert_rmin of
      ennreal Vector.vector * enat Vector.vector * ennreal Vector.vector *
        enat Vector.vector;

datatype imdp_reach = Abs_imdp_reach of (imdp * bool Vector.vector);

datatype check_cert_error = T_Invalid | Prob_Invalid | Ranking_Invalid |
  Bellman_Invalid | Err;

datatype check_cert_result = CertValid | CertInvalid of check_cert_error;

datatype cert_result = Abs_cert_result of check_cert_result;

datatype 'a result = Result of 'a | Error of string list;

datatype 'a imdp_result = Valid of 'a | EmptyActSet | SuccessorOutOfBounds |
  NegativeProbability | NegativeReward | ProbabilitySumNotOne |
  DuplicateSuccessor | EmptyStateSet;

datatype imdp_reach_result_x_x_bool_iarray_imdp_prod_result =
  Abs_imdp_reach_result_x_x_bool_iarray_imdp_prod_result of
    (imdp * bool Vector.vector) result;

datatype
  imdp_imdp_result_x_x_real_real_nat_prod_list_prod_iarray_iarray_imdp_result =
  Abs_imdp_imdp_result_x_x_real_real_nat_prod_list_prod_iarray_iarray_imdp_result
    of ((((nat * real) list * real) Vector.vector) Vector.vector) imdp_result;

fun id x = (fn xa => xa) x;

fun eq A_ a b = equal A_ a b;

fun suc n = plus_nat n one_nat;

fun fold f (x :: xs) s = fold f xs (f x s)
  | fold f [] s = s;

fun rev xs = fold (fn a => fn b => a :: b) xs [];

fun upt i j = (if less_nat i j then i :: upt (suc i) j else []);

fun minus_nat m n =
  Nat (max ord_integer (0 : IntInf.int)
        (IntInf.- (integer_of_nat m, integer_of_nat n)));

fun take n [] = []
  | take n (x :: xs) =
    (if equal_nata n zero_nat then [] else x :: take (minus_nat n one_nat) xs);

fun sub asa n =
  case (asa, integer_of_nat n) of (arr, i) => Vector.sub (arr, IntInf.toInt i);

fun foldr f [] = id
  | foldr f (x :: xs) = f x o foldr f xs;

val char_0x0D : char = Chr (13 : IntInf.int);

val char_0x0A : char = Chr (10 : IntInf.int);

val char_0x09 : char = Chr (9 : IntInf.int);

fun repeat_aux acc p str =
  (case p str of Inl _ => Inr (rev acc, str)
    | Inr (res, a) => repeat_aux (res :: acc) p a);

fun repeat p l = repeat_aux [] p l;

fun shows_prec_list A_ p xs = shows_list A_ xs;

fun get_tokens x = (fn ll => Inr (ll, ll)) x;

val char_0x78 : char = Chr (120 : IntInf.int);

val char_0x75 : char = Chr (117 : IntInf.int);

val char_0x74 : char = Chr (116 : IntInf.int);

val char_0x70 : char = Chr (112 : IntInf.int);

val char_0x6F : char = Chr (111 : IntInf.int);

val char_0x6E : char = Chr (110 : IntInf.int);

val char_0x69 : char = Chr (105 : IntInf.int);

val char_0x67 : char = Chr (103 : IntInf.int);

val char_0x66 : char = Chr (102 : IntInf.int);

val char_0x65 : char = Chr (101 : IntInf.int);

val char_0x64 : char = Chr (100 : IntInf.int);

val char_0x63 : char = Chr (99 : IntInf.int);

val char_0x62 : char = Chr (98 : IntInf.int);

val char_0x3A : char = Chr (58 : IntInf.int);

fun error_aux e = (fn _ => Inl e);

fun bind m f = (case m of Inl a => Inl a | Inr a => f a);

fun bindb m f = (fn ts => bind (m ts) (fn (a, b) => f a b));

val char_0x27 : char = Chr (39 : IntInf.int);

fun shows_quote s =
  shows_prec_char zero_nat char_0x27 o s o shows_prec_char zero_nat char_0x27;

fun err_expecting_aux A_ msg =
  bindb get_tokens
    (fn ts =>
      error_aux
        (fn _ =>
          shows_string
            [char_0x65, char_0x78, char_0x70, char_0x65, char_0x63, char_0x74,
              char_0x69, char_0x6E, char_0x67, char_0x20] o
            msg () o
            shows_string
              [char_0x2C, char_0x20, char_0x62, char_0x75, char_0x74, char_0x20,
                char_0x66, char_0x6F, char_0x75, char_0x6E, char_0x64,
                char_0x3A, char_0x20] o
            shows_quote
              (shows_prec_list A_ zero_nat
                (take (nat_of_integer (100 : IntInf.int)) ts))));

val char_0x4F : char = Chr (79 : IntInf.int);

fun return x = (fn ts => Inr (x, ts));

val char_0x72 : char = Chr (114 : IntInf.int);

val char_0x6D : char = Chr (109 : IntInf.int);

val char_0x45 : char = Chr (69 : IntInf.int);

fun get ll =
  (case ll
    of [] =>
      Inl (fn _ =>
            shows_string
              [char_0x45, char_0x78, char_0x70, char_0x65, char_0x63, char_0x74,
                char_0x69, char_0x6E, char_0x67, char_0x20, char_0x6D,
                char_0x6F, char_0x72, char_0x65, char_0x20, char_0x69,
                char_0x6E, char_0x70, char_0x75, char_0x74])
    | x :: xs => Inr (x, xs));

fun member A_ [] y = false
  | member A_ (x :: xs) y = eq A_ x y orelse member A_ xs y;

fun any (A1_, A2_) ts =
  bindb get
    (fn t =>
      (if member A1_ ts t then return t
        else err_expecting_aux A2_
               (fn _ =>
                 shows_string
                   [char_0x4F, char_0x6E, char_0x65, char_0x20, char_0x6F,
                     char_0x66, char_0x20] o
                   shows_prec_list A2_ zero_nat ts)));

fun lx_ws x =
  repeat
    (any (equal_char, show_char) [char_0x20, char_0x0A, char_0x09, char_0x0D])
    x;

fun uminus_int k = Int_of_integer (IntInf.~ (integer_of_int k));

val char_0x2D : char = Chr (45 : IntInf.int);

fun sum_join (Inl x) = x
  | sum_join (Inr x) = x;

fun int_of_nat n = Int_of_integer (integer_of_nat n);

val char_0x79 : char = Chr (121 : IntInf.int);

val char_0x6C : char = Chr (108 : IntInf.int);

val char_0x61 : char = Chr (97 : IntInf.int);

val char_0x7C : char = Chr (124 : IntInf.int);

fun catch_error m f = (case m of Inl a => f a | Inr a => Inr a);

fun alt p1 p2 l =
  catch_error (bind (p1 l) (fn (r, la) => Inr (Inl r, la)))
    (fn e1 =>
      catch_error (bind (p2 l) (fn (r, la) => Inr (Inr r, la)))
        (fn e2 =>
          Inl (fn _ =>
                e1 () o
                  shows_prec_list show_char zero_nat
                    [char_0x0A, char_0x20, char_0x20, char_0x7C, char_0x20] o
                  e2 ())));

fun exactly (A1_, A2_) ts =
  bindb (alt (foldr
               (fn t => fn p =>
                 bindb get
                   (fn x =>
                     (if eq A1_ x t then bindb p (fn xa => return (x :: xa))
                       else error_aux (fn _ => id))))
               ts (return []))
          (err_expecting_aux A2_
            (fn _ =>
              shows_string
                [char_0x45, char_0x78, char_0x61, char_0x63, char_0x74,
                  char_0x6C, char_0x79, char_0x20] o
                shows_prec_list A2_ zero_nat ts)))
    (fn x => return (sum_join x));

val char_0x6B : char = Chr (107 : IntInf.int);

val char_0x54 : char = Chr (84 : IntInf.int);

fun range (A1_, A2_) a b =
  bindb get
    (fn x =>
      (if less_eq ((ord_preorder o preorder_order o order_linorder) A1_) a
            x andalso
            less_eq ((ord_preorder o preorder_order o order_linorder) A1_) x b
        then return x
        else err_expecting_aux A2_
               (fn _ =>
                 shows_string
                   [char_0x54, char_0x6F, char_0x6B, char_0x65, char_0x6E,
                     char_0x20, char_0x69, char_0x6E, char_0x20, char_0x72,
                     char_0x61, char_0x6E, char_0x67, char_0x65, char_0x20] o
                   shows_prec A2_ zero_nat a o
                   shows_string [char_0x20, char_0x2D, char_0x20] o
                   shows_prec A2_ zero_nat b)));

fun lx_digit x = range (linorder_char, show_char) char_0x30 char_0x39 x;

fun map f [] = []
  | map f (x21 :: x22) = f x21 :: map f x22;

fun implode cs = Str_Literal.literal_of_asciis (map integer_of_char cs);

fun lx_nat x =
  bindb lx_digit
    (fn xa =>
      bindb (repeat lx_digit)
        (fn xaa =>
          return
            (nat_of_integer
              ((Option.valOf (IntInf.fromString (implode (xa :: xaa))))))))
    x;

fun lx_int x =
  bindb (alt (bindb (exactly (equal_char, show_char) [char_0x2D])
               (fn _ =>
                 bindb lx_nat (fn xa => return ((uminus_int o int_of_nat) xa))))
          (bindb lx_nat (fn xa => return (int_of_nat xa))))
    (fn xa => return (sum_join xa)) x;

fun hd (x21 :: x22) = x21;

fun list_ex p [] = false
  | list_ex p (x :: xs) = p x orelse list_ex p xs;

fun length asa = nat_of_integer (IntInf.fromInt (Vector.length asa));

fun of_fun f n =
  case (integer_of_nat n,
         f o nat_of_integer) of (n, f) => Vector.tabulate (IntInf.toInt n, fn i => f ((IntInf.fromInt i)));

fun distinct A_ [] = true
  | distinct A_ (x :: xs) = not (member A_ xs x) andalso distinct A_ xs;

val char_0x2F : char = Chr (47 : IntInf.int);

fun to_rat_pair xb xc =
  Abs_rat_pair
    (if equal_int xc zero_int then (zero_int, one_int) else (xb, xc));

fun lx_rat l =
  bindb lx_int
    (fn x =>
      bindb (alt (bindb (exactly (equal_char, show_char) [char_0x2F])
                   (fn _ => lx_int))
              (return one_int))
        (fn xa => return (Ratreal (Frct (to_rat_pair x (sum_join xa))))))
    l;

fun rew x = lx_rat x;

fun prob x = lx_rat x;

fun rep_imdp (Abs_imdp x) = x;

fun imdp_S mdp = length mdp;

fun mdp_S xa = imdp_S (rep_imdp xa);

val char_0x29 : char = Chr (41 : IntInf.int);

val char_0x23 : char = Chr (35 : IntInf.int);

fun except (A1_, A2_) ts =
  bindb get
    (fn t =>
      (if member A1_ ts t
        then err_expecting_aux A2_
               (fn _ =>
                 shows_string
                   [char_0x4F, char_0x6E, char_0x65, char_0x20, char_0x6F,
                     char_0x66, char_0x20] o
                   shows_prec_list A2_ zero_nat ts)
        else return t));

fun comment x =
  bindb (exactly (equal_char, show_char) [char_0x23])
    (fn _ =>
      bindb (repeat (except (equal_char, show_char) [char_0x0A]))
        (fn _ =>
          bindb (alt (exactly (equal_char, show_char) [char_0x0A])
                  (return [char_0x0A]))
            (fn xa => return (sum_join xa))))
    x;

fun lx_wsa x =
  repeat
    (alt comment
      (any (equal_char, show_char)
        [char_0x20, char_0x0A, char_0x09, char_0x0D]))
    x;

fun paren_close x =
  bindb lx_wsa (fn _ => exactly (equal_char, show_char) [char_0x29]) x;

val char_0x28 : char = Chr (40 : IntInf.int);

fun paren_open x =
  bindb lx_wsa (fn _ => exactly (equal_char, show_char) [char_0x28]) x;

fun state x = lx_nat x;

fun transition x =
  bindb lx_wsa
    (fn _ =>
      bindb paren_open
        (fn _ =>
          bindb lx_wsa
            (fn _ =>
              bindb state
                (fn a =>
                  bindb lx_wsa
                    (fn _ =>
                      bindb prob
                        (fn xa =>
                          bindb lx_wsa
                            (fn _ =>
                              bindb paren_close (fn _ => return (a, xa)))))))))
    x;

fun distr x = repeat transition x;

fun t_code t s = sub t s;

fun imdp_K xa = sub (rep_imdp xa);

fun action x = lx_nat x;

fun rep_imdp_reach (Abs_imdp_reach x) = x;

fun reach_T mdp = snd (rep_imdp_reach mdp);

fun list_all p [] = true
  | list_all p (x :: xs) = p x andalso list_all p xs;

fun sum_list A_ xs =
  foldr (plus ((plus_semigroup_add o semigroup_add_monoid_add) A_)) xs
    (zero (zero_monoid_add A_));

fun exp_code (A1_, A2_) d x s =
  sum_list A1_ (map (fn (sa, a) => times A2_ (sub x sa) a) d);

fun reach_mdp mdp = fst (rep_imdp_reach mdp);

fun less_eq_int k l = IntInf.<= (integer_of_int k, integer_of_int l);

fun rat_pair_le xa xc =
  let
    val (a, b) = rep_rat_pair xa;
  in
    (fn (c, d) =>
      let
        val da = times_int b d;
      in
        less_eq_int (times_int (times_int a d) da)
          (times_int (times_int c b) da)
      end)
  end
    (rep_rat_pair xc);

fun binda m f = (case m of Result a => f a | Error a => Error a);

val char_0x73 : char = Chr (115 : IntInf.int);

val char_0x50 : char = Chr (80 : IntInf.int);

fun show_pres (Inr (ll, uu)) = Inr ll
  | show_pres (Inl e) = Inl e;

fun char_of_integer k =
  Chr (if IntInf.<= ((0 : IntInf.int), k) andalso
            IntInf.< (k, (256 : IntInf.int))
        then k else modulo_integer k (256 : IntInf.int));

fun explode s = map char_of_integer (Str_Literal.asciis_of_literal s);

fun eoi A_ =
  bindb get_tokens
    (fn tks =>
      (if null tks then return ()
        else err_expecting_aux A_
               (fn _ =>
                 shows_string
                   [char_0x65, char_0x6E, char_0x64, char_0x20, char_0x6F,
                     char_0x66, char_0x20, char_0x69, char_0x6E, char_0x70,
                     char_0x75, char_0x74])));

fun parse_all ws p =
  show_pres o
    bindb p
      (fn a => bindb ws (fn _ => bindb (eoi show_char) (fn _ => return a))) o
    explode;

fun parse parser s =
  (case parse_all lx_ws parser s
    of Inl e =>
      Error [implode
               (e () [char_0x50, char_0x61, char_0x72, char_0x73, char_0x65,
                       char_0x72, char_0x3A, char_0x20])]
    | Inr a => Result a);

fun all_interval_nat p i j =
  less_eq_nat j i orelse p i andalso all_interval_nat p (suc i) j;

fun action_parser l =
  bindb (alt (bindb lx_wsa
               (fn _ =>
                 bindb state
                   (fn a =>
                     bindb lx_wsa
                       (fn _ =>
                         bindb action
                           (fn x =>
                             bindb lx_wsa
                               (fn _ =>
                                 bindb distr
                                   (fn xa =>
                                     bindb lx_wsa
                                       (fn _ =>
 bindb rew (fn xb => return (a, (x, (xa, xb))))))))))))
          (err_expecting_aux show_char
            (fn _ =>
              shows_string
                [char_0x50, char_0x61, char_0x72, char_0x73, char_0x69,
                  char_0x6E, char_0x67, char_0x20, char_0x6F, char_0x66,
                  char_0x20, char_0x61, char_0x63, char_0x74, char_0x69,
                  char_0x6F, char_0x6E, char_0x20, char_0x66, char_0x61,
                  char_0x69, char_0x6C, char_0x65, char_0x64])))
    (fn x => return (sum_join x)) l;

fun group_by_states res s a cur [] = rev (rev cur :: res)
  | group_by_states res sa aa cur ((s, (a, d)) :: xs) =
    (if equal_nata sa s
      then (if equal_nata aa a
             then group_by_states res sa (suc aa) (d :: cur) xs
             else (raise Fail "state-action pairs are not in order")
                    (fn _ => (raise Fail "undefined")))
      else (if equal_nata s (suc sa) andalso equal_nata a zero_nat
             then group_by_states (rev cur :: res) s one_nat [d] xs
             else (raise Fail "state-action pairs are not in order")
                    (fn _ => (raise Fail "undefined"))));

fun convert_mdp xs =
  let
    val mdp_list = group_by_states [] zero_nat zero_nat [] xs;
    val mdp_lista = map Vector.fromList mdp_list;
    val mdp_arr = Vector.fromList mdp_lista;
  in
    mdp_arr
  end;

fun mdp_parser l =
  bindb lx_wsa
    (fn _ =>
      bindb lx_nat
        (fn _ =>
          bindb lx_wsa
            (fn _ =>
              bindb lx_nat
                (fn _ =>
                  bindb (repeat action_parser)
                    (fn x => return (convert_mdp x))))))
    l;

fun all_nT_code mdp t p =
  all_interval_nat (fn s => t_code t s orelse p s) zero_nat (mdp_S mdp);

fun sup_ereal x y = max ord_ereal x y;

fun ennreal xa = E2ennreal (sup_ereal zero_ereal (Ereal xa));

fun f_inf_ge_single_code mdp t x s =
  t_code t s orelse
    Vector.all
      (fn a =>
        less_eq_ennreal (sub x s)
          (exp_code (monoid_add_ennreal, times_ennreal)
            (map (fn (xa, y) => (xa, ennreal y)) (fst a)) x s))
      (imdp_K mdp s);

fun f_inf_ge_code mdp t x =
  all_interval_nat (f_inf_ge_single_code mdp t x) zero_nat (mdp_S mdp);

fun f_inf_le_single_code mdp t x s =
  (if t_code t s then equal_ennreala (sub x s) one_ennreala
    else Vector.exists
           (fn (d, _) =>
             less_eq_ennreal
               (exp_code (monoid_add_ennreal, times_ennreal)
                 (map (fn (xa, y) => (xa, ennreal y)) d) x s)
               (sub x s))
           (imdp_K mdp s));

fun f_inf_le_code mdp t x =
  all_interval_nat (f_inf_le_single_code mdp t x) zero_nat (mdp_S mdp);

fun f_sup_ge_single_code mdp t x s =
  t_code t s orelse
    Vector.exists
      (fn a =>
        less_eq_ennreal (sub x s)
          (exp_code (monoid_add_ennreal, times_ennreal)
            (map (fn (xa, y) => (xa, ennreal y)) (fst a)) x s))
      (imdp_K mdp s);

fun f_sup_ge_code mdp t x =
  all_interval_nat (f_sup_ge_single_code mdp t x) zero_nat (mdp_S mdp);

fun f_sup_le_single_code mdp t x s =
  (if t_code t s then equal_ennreala (sub x s) one_ennreala
    else Vector.all
           (fn (d, _) =>
             less_eq_ennreal
               (exp_code (monoid_add_ennreal, times_ennreal)
                 (map (fn (xa, y) => (xa, ennreal y)) d) x s)
               (sub x s))
           (imdp_K mdp s));

fun f_sup_le_code mdp t x =
  all_interval_nat (f_sup_le_single_code mdp t x) zero_nat (mdp_S mdp);

fun prob_arr_code (A1_, A2_) mdp x =
  equal_nata (length x) (mdp_S mdp) andalso
    Vector.all (fn p => less_eq A2_ p (one A1_)) x;

fun fract_to_real x y = Ratreal (Frct (to_rat_pair x y));

fun br_inf_ge_single_code mdp t x s =
  (if t_code t s then equal_ennreala (sub x s) zero_ennreala
    else Vector.all
           (fn a =>
             less_eq_ennreal (sub x s)
               (plus_ennreala (ennreal (snd a))
                 (exp_code (monoid_add_ennreal, times_ennreal)
                   (map (fn (xa, y) => (xa, ennreal y)) (fst a)) x s)))
           (imdp_K mdp s));

fun br_inf_ge_code mdp t x =
  all_interval_nat (br_inf_ge_single_code mdp t x) zero_nat (mdp_S mdp);

fun br_inf_le_single_code mdp t x s =
  t_code t s orelse
    Vector.exists
      (fn (d, r) =>
        less_eq_ennreal
          (plus_ennreala (ennreal r)
            (exp_code (monoid_add_ennreal, times_ennreal)
              (map (fn (xa, y) => (xa, ennreal y)) d) x s))
          (sub x s))
      (imdp_K mdp s);

fun br_inf_le_code mdp t x =
  all_interval_nat (br_inf_le_single_code mdp t x) zero_nat (mdp_S mdp);

fun br_sup_ge_single_code mdp t x s =
  (if t_code t s then equal_ennreala (sub x s) zero_ennreala
    else Vector.exists
           (fn a =>
             less_eq_ennreal (sub x s)
               (plus_ennreala (ennreal (snd a))
                 (exp_code (monoid_add_ennreal, times_ennreal)
                   (map (fn (xa, y) => (xa, ennreal y)) (fst a)) x s)))
           (imdp_K mdp s));

fun br_sup_ge_code mdp t x =
  all_interval_nat (br_sup_ge_single_code mdp t x) zero_nat (mdp_S mdp);

fun br_sup_le_single_code mdp t x s =
  t_code t s orelse
    Vector.all
      (fn (d, r) =>
        less_eq_ennreal
          (plus_ennreala (ennreal r)
            (exp_code (monoid_add_ennreal, times_ennreal)
              (map (fn (xa, y) => (xa, ennreal y)) d) x s))
          (sub x s))
      (imdp_K mdp s);

fun br_sup_le_code mdp t x =
  all_interval_nat (br_sup_le_single_code mdp t x) zero_nat (mdp_S mdp);

fun equal_check_cert_error Bellman_Invalid Err = false
  | equal_check_cert_error Err Bellman_Invalid = false
  | equal_check_cert_error Ranking_Invalid Err = false
  | equal_check_cert_error Err Ranking_Invalid = false
  | equal_check_cert_error Ranking_Invalid Bellman_Invalid = false
  | equal_check_cert_error Bellman_Invalid Ranking_Invalid = false
  | equal_check_cert_error Prob_Invalid Err = false
  | equal_check_cert_error Err Prob_Invalid = false
  | equal_check_cert_error Prob_Invalid Bellman_Invalid = false
  | equal_check_cert_error Bellman_Invalid Prob_Invalid = false
  | equal_check_cert_error Prob_Invalid Ranking_Invalid = false
  | equal_check_cert_error Ranking_Invalid Prob_Invalid = false
  | equal_check_cert_error T_Invalid Err = false
  | equal_check_cert_error Err T_Invalid = false
  | equal_check_cert_error T_Invalid Bellman_Invalid = false
  | equal_check_cert_error Bellman_Invalid T_Invalid = false
  | equal_check_cert_error T_Invalid Ranking_Invalid = false
  | equal_check_cert_error Ranking_Invalid T_Invalid = false
  | equal_check_cert_error T_Invalid Prob_Invalid = false
  | equal_check_cert_error Prob_Invalid T_Invalid = false
  | equal_check_cert_error Err Err = true
  | equal_check_cert_error Bellman_Invalid Bellman_Invalid = true
  | equal_check_cert_error Ranking_Invalid Ranking_Invalid = true
  | equal_check_cert_error Prob_Invalid Prob_Invalid = true
  | equal_check_cert_error T_Invalid T_Invalid = true;

fun equal_check_cert_result CertValid (CertInvalid x2) = false
  | equal_check_cert_result (CertInvalid x2) CertValid = false
  | equal_check_cert_result (CertInvalid x2) (CertInvalid y2) =
    equal_check_cert_error x2 y2
  | equal_check_cert_result CertValid CertValid = true;

fun check_pmax_ub_code mdp t x =
  (if not (prob_arr_code (one_ennreal, ord_ennreal) mdp x)
    then CertInvalid Prob_Invalid
    else (if not (f_sup_le_code mdp t x) then CertInvalid Bellman_Invalid
           else CertValid));

fun d_ind_le_code (A1_, A2_, A3_) mdp t r1 x1 =
  all_nT_code mdp t
    (fn s =>
      Vector.exists
        (fn a =>
          less_eq_ennreal (sub x1 s)
            (exp_code (monoid_add_ennreal, times_ennreal)
              (map (fn (x, y) => (x, ennreal y)) (fst a)) x1 s) andalso
            list_ex
              (fn (sa, _) =>
                less_eq A3_ (plus A2_ (one A1_) (sub r1 sa)) (sub r1 s))
              (fst a))
        (imdp_K mdp s));

fun pos_finite_code (A1_, A2_) (B1_, B2_) mdp t r1 x1 =
  all_nT_code mdp t
    (fn s =>
      (if less B2_ (zero B1_) (sub x1 s) then less A2_ (sub r1 s) (infinity A1_)
        else true));

fun check_pmax_lb_code (A1_, A2_, A3_, A4_) mdp t r1 x1 =
  (if not (prob_arr_code (one_ennreal, ord_ennreal) mdp x1)
    then CertInvalid Prob_Invalid
    else (if not (equal_nata (length r1) (mdp_S mdp))
           then CertInvalid Ranking_Invalid
           else (if not (f_sup_ge_code mdp t x1)
                  then CertInvalid Bellman_Invalid
                  else (if not (d_ind_le_code (A2_, A3_, A4_) mdp t r1 x1)
                         then CertInvalid Ranking_Invalid
                         else (if not (pos_finite_code (A1_, A4_)
(zero_ennreal, ord_ennreal) mdp t r1 x1)
                                then CertInvalid Ranking_Invalid
                                else CertValid)))));

fun check_pmax_code (A1_, A2_, A3_, A4_) mdp t x1 r1 x2 =
  let
    val res_lb = check_pmax_lb_code (A1_, A2_, A3_, A4_) mdp t r1 x1;
  in
    (if not (equal_check_cert_result res_lb CertValid) then res_lb
      else check_pmax_ub_code mdp t x2)
  end;

fun check_pmin_ub_code mdp t x =
  (if not (prob_arr_code (one_ennreal, ord_ennreal) mdp x)
    then CertInvalid Prob_Invalid
    else (if not (f_inf_le_code mdp t x) then CertInvalid Bellman_Invalid
           else CertValid));

fun d_max_min_le_code (A1_, A2_, A3_) mdp t r1 =
  all_nT_code mdp t
    (fn s =>
      Vector.all
        (fn a =>
          list_ex
            (fn (sa, _) =>
              less_eq A3_ (plus A2_ (one A1_) (sub r1 sa)) (sub r1 s))
            (fst a))
        (imdp_K mdp s));

fun check_pmin_lb_code (A1_, A2_, A3_, A4_) mdp t r1 x1 =
  (if not (prob_arr_code (one_ennreal, ord_ennreal) mdp x1)
    then CertInvalid Prob_Invalid
    else (if not (equal_nata (length r1) (mdp_S mdp))
           then CertInvalid Ranking_Invalid
           else (if not (f_inf_ge_code mdp t x1)
                  then CertInvalid Bellman_Invalid
                  else (if not (d_max_min_le_code (A2_, A3_, A4_) mdp t r1)
                         then CertInvalid Ranking_Invalid
                         else (if not (pos_finite_code (A1_, A4_)
(zero_ennreal, ord_ennreal) mdp t r1 x1)
                                then CertInvalid Ranking_Invalid
                                else CertValid)))));

fun check_pmin_code (A1_, A2_, A3_, A4_) mdp t x1 r1 x2 =
  let
    val res_lb = check_pmin_lb_code (A1_, A2_, A3_, A4_) mdp t r1 x1;
  in
    (if not (equal_check_cert_result res_lb CertValid) then res_lb
      else check_pmin_ub_code mdp t x2)
  end;

fun fin_finite_code (A1_, A2_) (B1_, B2_) mdp r1 x1 =
  all_interval_nat
    (fn s =>
      (if less B2_ (sub x1 s) (infinity B1_)
        then less A2_ (sub r1 s) (infinity A1_) else true))
    zero_nat (mdp_S mdp);

fun check_rmax_ub_code (A1_, A2_, A3_, A4_) mdp t r1 x1 =
  (if not (equal_nata (length x1) (mdp_S mdp)) then CertInvalid Prob_Invalid
    else (if not (equal_nata (length r1) (mdp_S mdp))
           then CertInvalid Ranking_Invalid
           else (if not (br_sup_le_code mdp t x1)
                  then CertInvalid Bellman_Invalid
                  else (if not (d_max_min_le_code (A2_, A3_, A4_) mdp t r1)
                         then CertInvalid Ranking_Invalid
                         else (if not (fin_finite_code (A1_, A4_)
(infinity_ennreal, ord_ennreal) mdp r1 x1)
                                then CertInvalid Ranking_Invalid
                                else CertValid)))));

fun of_bool A_ true = one (one_zero_neq_one A_)
  | of_bool A_ false = zero (zero_zero_neq_one A_);

fun has_diff_succ_code A_ a r1 =
  let
    val r = sub r1 (fst (hd a));
  in
    not (list_all (fn (s, _) => eq A_ (sub r1 s) r) a)
  end;

fun d_iv_min_le_code (A1_, A2_, A3_, A4_, A5_) mdp t r1 =
  all_interval_nat
    (fn s =>
      (if t_code t s then eq A3_ (sub r1 s) (infinity A1_)
        else Vector.exists
               (fn (a, _) =>
                 let
                   val has_diff_succ =
                     of_bool A5_ (has_diff_succ_code A3_ a r1);
                 in
                   list_ex
                     (fn (sa, _) =>
                       less_eq A4_ (plus A2_ (sub r1 sa) has_diff_succ)
                         (sub r1 s))
                     a
                 end)
               (imdp_K mdp s)))
    zero_nat (mdp_S mdp);

fun inf_finite_code (A1_, A2_) (B1_, B2_) mdp r1 x1 =
  all_interval_nat
    (fn s =>
      (if eq B2_ (sub x1 s) (infinity B1_)
        then less A2_ (sub r1 s) (infinity A1_) else true))
    zero_nat (mdp_S mdp);

fun check_rmax_lb_code (A1_, A2_, A3_, A4_, A5_) mdp t r1 x1 =
  (if not (equal_nata (length x1) (mdp_S mdp)) then CertInvalid Prob_Invalid
    else (if not (equal_nata (length r1) (mdp_S mdp))
           then CertInvalid Ranking_Invalid
           else (if not (br_sup_ge_code mdp t x1)
                  then CertInvalid Bellman_Invalid
                  else (if not (d_iv_min_le_code (A1_, A2_, A3_, A4_, A5_) mdp t
                                 r1)
                         then CertInvalid Ranking_Invalid
                         else (if not (inf_finite_code (A1_, A4_)
(infinity_ennreal, equal_ennreal) mdp r1 x1)
                                then CertInvalid Ranking_Invalid
                                else CertValid)))));

fun check_rmax_code (A1_, A2_, A3_, A4_, A5_) (B1_, B2_, B3_, B4_) mdp t x1 r1
  x2 r2 =
  let
    val res_lb = check_rmax_lb_code (A1_, A2_, A3_, A4_, A5_) mdp t r1 x1;
  in
    (if not (equal_check_cert_result res_lb CertValid) then res_lb
      else check_rmax_ub_code (B1_, B2_, B3_, B4_) mdp t r2 x2)
  end;

fun d_coind_le_code (A1_, A2_, A3_) mdp t r1 x1 =
  all_nT_code mdp t
    (fn s =>
      Vector.exists
        (fn (a, r) =>
          less_eq_ennreal
            (plus_ennreala (ennreal r)
              (exp_code (monoid_add_ennreal, times_ennreal)
                (map (fn (x, y) => (x, ennreal y)) a) x1 s))
            (sub x1 s) andalso
            list_ex
              (fn (sa, _) =>
                less_eq A3_ (plus A2_ (one A1_) (sub r1 sa)) (sub r1 s))
              a)
        (imdp_K mdp s));

fun check_rmin_ub_code (A1_, A2_, A3_, A4_) mdp t r1 x1 =
  (if not (equal_nata (length x1) (mdp_S mdp)) then CertInvalid Prob_Invalid
    else (if not (equal_nata (length r1) (mdp_S mdp))
           then CertInvalid Ranking_Invalid
           else (if not (br_inf_le_code mdp t x1)
                  then CertInvalid Bellman_Invalid
                  else (if not (d_coind_le_code (A2_, A3_, A4_) mdp t r1 x1)
                         then CertInvalid Ranking_Invalid
                         else (if not (fin_finite_code (A1_, A4_)
(infinity_ennreal, ord_ennreal) mdp r1 x1)
                                then CertInvalid Ranking_Invalid
                                else CertValid)))));

fun d_iv_max_le_code (A1_, A2_, A3_, A4_, A5_) mdp t r1 =
  all_interval_nat
    (fn s =>
      (if t_code t s then eq A3_ (sub r1 s) (infinity A1_)
        else Vector.all
               (fn (a, _) =>
                 let
                   val has_diff_succ =
                     of_bool A5_ (has_diff_succ_code A3_ a r1);
                 in
                   list_ex
                     (fn (sa, _) =>
                       less_eq A4_ (plus A2_ (sub r1 sa) has_diff_succ)
                         (sub r1 s))
                     a
                 end)
               (imdp_K mdp s)))
    zero_nat (mdp_S mdp);

fun check_rmin_lb_code (A1_, A2_, A3_, A4_, A5_) mdp t r1 x1 =
  (if not (equal_nata (length x1) (mdp_S mdp)) then CertInvalid Prob_Invalid
    else (if not (equal_nata (length r1) (mdp_S mdp))
           then CertInvalid Ranking_Invalid
           else (if not (br_inf_ge_code mdp t x1)
                  then CertInvalid Bellman_Invalid
                  else (if not (d_iv_max_le_code (A1_, A2_, A3_, A4_, A5_) mdp t
                                 r1)
                         then CertInvalid Ranking_Invalid
                         else (if not (inf_finite_code (A1_, A4_)
(infinity_ennreal, equal_ennreal) mdp r1 x1)
                                then CertInvalid Ranking_Invalid
                                else CertValid)))));

fun check_rmin_code (A1_, A2_, A3_, A4_, A5_) (B1_, B2_, B3_, B4_) mdp t x1 r1
  x2 r2 =
  let
    val res_lb = check_rmin_lb_code (A1_, A2_, A3_, A4_, A5_) mdp t r1 x1;
  in
    (if not (equal_check_cert_result res_lb CertValid) then res_lb
      else check_rmin_ub_code (B1_, B2_, B3_, B4_) mdp t r2 x2)
  end;

fun lx_enat l =
  bindb (alt (bindb lx_nat (fn x => return (Enat x)))
          (bindb
            (exactly (equal_char, show_char) [char_0x69, char_0x6E, char_0x66])
            (fn _ => return Infinity_enat)))
    (fn x => return (sum_join x)) l;

val char_0x68 : char = Chr (104 : IntInf.int);

val char_0x77 : char = Chr (119 : IntInf.int);

fun check_certificate_code mdp t (Cert_pmax (x1, r1, x2)) =
  check_pmax_code (infinity_enat, one_enat, plus_enat, ord_enat) mdp t x1 r1 x2
  | check_certificate_code mdp t (Cert_pmin (x1, r1, x2)) =
    check_pmin_code (infinity_enat, one_enat, plus_enat, ord_enat) mdp t x1 r1
      x2
  | check_certificate_code mdp t (Cert_rmax (x1, r1, x2, r2)) =
    check_rmax_code
      (infinity_enat, plus_enat, equal_enat, ord_enat, zero_neq_one_enat)
      (infinity_enat, one_enat, plus_enat, ord_enat) mdp t x1 r1 x2 r2
  | check_certificate_code mdp t (Cert_rmin (x1, r1, x2, r2)) =
    check_rmin_code
      (infinity_enat, plus_enat, equal_enat, ord_enat, zero_neq_one_enat)
      (infinity_enat, one_enat, plus_enat, ord_enat) mdp t x1 r1 x2 r2;

fun check_certificate mdp c =
  Abs_cert_result (check_certificate_code (reach_mdp mdp) (reach_T mdp) c);

fun less_eq_rat (Frct x) (Frct y) = rat_pair_le x y;

fun convert_T n xs =
  (if list_all (member equal_nat (upt zero_nat n)) xs
    then Result (of_fun (member equal_nat xs) n)
    else Error ["Target set out of bounds (" ^
                  implode (shows_prec_nat zero_nat n []) ^
                  ")" ^
                  implode (shows_prec_list show_nat zero_nat xs [])]);

fun rep_imdp_imdp_result_x_x_real_real_nat_prod_list_prod_iarray_iarray_imdp_result
  (Abs_imdp_imdp_result_x_x_real_real_nat_prod_list_prod_iarray_iarray_imdp_result
    x)
  = x;

fun sel11a xa =
  Abs_imdp
    (case rep_imdp_imdp_result_x_x_real_real_nat_prod_list_prod_iarray_iarray_imdp_result
            xa
      of Valid x1 => x1 | EmptyActSet => rep_imdp (raise Fail "undefined")
      | SuccessorOutOfBounds => rep_imdp (raise Fail "undefined")
      | NegativeProbability => rep_imdp (raise Fail "undefined")
      | NegativeReward => rep_imdp (raise Fail "undefined")
      | ProbabilitySumNotOne => rep_imdp (raise Fail "undefined")
      | DuplicateSuccessor => rep_imdp (raise Fail "undefined")
      | EmptyStateSet => rep_imdp (raise Fail "undefined"));

fun dis7 xa =
  (case rep_imdp_imdp_result_x_x_real_real_nat_prod_list_prod_iarray_iarray_imdp_result
          xa
    of Valid _ => false | EmptyActSet => false | SuccessorOutOfBounds => false
    | NegativeProbability => false | NegativeReward => false
    | ProbabilitySumNotOne => false | DuplicateSuccessor => true
    | EmptyStateSet => false);

fun dis6 xa =
  (case rep_imdp_imdp_result_x_x_real_real_nat_prod_list_prod_iarray_iarray_imdp_result
          xa
    of Valid _ => false | EmptyActSet => false | SuccessorOutOfBounds => false
    | NegativeProbability => false | NegativeReward => false
    | ProbabilitySumNotOne => true | DuplicateSuccessor => false
    | EmptyStateSet => false);

fun dis5 xa =
  (case rep_imdp_imdp_result_x_x_real_real_nat_prod_list_prod_iarray_iarray_imdp_result
          xa
    of Valid _ => false | EmptyActSet => false | SuccessorOutOfBounds => false
    | NegativeProbability => false | NegativeReward => true
    | ProbabilitySumNotOne => false | DuplicateSuccessor => false
    | EmptyStateSet => false);

fun dis4 xa =
  (case rep_imdp_imdp_result_x_x_real_real_nat_prod_list_prod_iarray_iarray_imdp_result
          xa
    of Valid _ => false | EmptyActSet => false | SuccessorOutOfBounds => false
    | NegativeProbability => true | NegativeReward => false
    | ProbabilitySumNotOne => false | DuplicateSuccessor => false
    | EmptyStateSet => false);

fun dis3 xa =
  (case rep_imdp_imdp_result_x_x_real_real_nat_prod_list_prod_iarray_iarray_imdp_result
          xa
    of Valid _ => false | EmptyActSet => false | SuccessorOutOfBounds => true
    | NegativeProbability => false | NegativeReward => false
    | ProbabilitySumNotOne => false | DuplicateSuccessor => false
    | EmptyStateSet => false);

fun dis2 xa =
  (case rep_imdp_imdp_result_x_x_real_real_nat_prod_list_prod_iarray_iarray_imdp_result
          xa
    of Valid _ => false | EmptyActSet => true | SuccessorOutOfBounds => false
    | NegativeProbability => false | NegativeReward => false
    | ProbabilitySumNotOne => false | DuplicateSuccessor => false
    | EmptyStateSet => false);

fun dis1a xa =
  (case rep_imdp_imdp_result_x_x_real_real_nat_prod_list_prod_iarray_iarray_imdp_result
          xa
    of Valid _ => true | EmptyActSet => false | SuccessorOutOfBounds => false
    | NegativeProbability => false | NegativeReward => false
    | ProbabilitySumNotOne => false | DuplicateSuccessor => false
    | EmptyStateSet => false);

fun rep_isoma x =
  (if dis1a x then Valid (sel11a x)
    else (if dis2 x then EmptyActSet
           else (if dis3 x then SuccessorOutOfBounds
                  else (if dis4 x then NegativeProbability
                         else (if dis5 x then NegativeReward
                                else (if dis6 x then ProbabilitySumNotOne
                                       else (if dis7 x then DuplicateSuccessor
      else EmptyStateSet)))))));

fun less_eq_real (Ratreal x) (Ratreal y) = less_eq_rat x y;

fun lift_imdp_aux xa =
  Abs_imdp_imdp_result_x_x_real_real_nat_prod_list_prod_iarray_iarray_imdp_result
    (if not (Vector.all (fn l => less_nat zero_nat (length l)) xa)
      then EmptyActSet
      else (if not (Vector.all
                     (Vector.all
                       (fn (succs, _) =>
                         list_all (fn (next, _) => less_nat next (length xa))
                           succs))
                     xa)
             then SuccessorOutOfBounds
             else (if not (Vector.all
                            (Vector.all
                              (fn (succs, _) =>
                                list_all (fn (_, a) => less_real zero_reala a)
                                  succs))
                            xa)
                    then NegativeProbability
                    else (if not (Vector.all
                                   (Vector.all
                                     (fn (probs, _) =>
                                       equal_real
 (sum_list monoid_add_real (map (fn (_, prob) => prob) probs)) one_real))
                                   xa)
                           then ProbabilitySumNotOne
                           else (if not (Vector.all
  (Vector.all (fn (probs, _) => distinct equal_nat (map fst probs))) xa)
                                  then DuplicateSuccessor
                                  else (if not (less_nat zero_nat (length xa))
 then EmptyStateSet
 else (if not (Vector.all (Vector.all (fn (_, a) => less_eq_real zero_reala a))
                xa)
        then NegativeReward else Valid xa)))))));

fun lift_imdp x = rep_isoma (lift_imdp_aux x);

fun lx_ennreal l =
  bindb (alt (bindb lx_rat
               (fn i =>
                 (if less_eq_real zero_reala i then return (ennreal i)
                   else error_aux (fn _ => id))))
          (bindb
            (exactly (equal_char, show_char) [char_0x69, char_0x6E, char_0x66])
            (fn _ => return infinity_ennreala)))
    (fn x => return (sum_join x)) l;

fun p_r_p_r_line_parser l =
  bindb lx_ws
    (fn _ =>
      bindb lx_nat
        (fn a =>
          bindb lx_ws
            (fn _ =>
              bindb lx_ennreal
                (fn x =>
                  bindb lx_ws
                    (fn _ =>
                      bindb lx_enat
                        (fn xa =>
                          bindb lx_ws
                            (fn _ =>
                              bindb lx_ennreal
                                (fn xb =>
                                  bindb lx_ws
                                    (fn _ =>
                                      bindb lx_enat
(fn xc => return (a, (x, (xa, (xb, xc))))))))))))))
    l;

fun convert_p_r_p_r s p1 r1 p2 r2 [] =
  (Vector.fromList (rev p1),
    (Vector.fromList (rev r1),
      (Vector.fromList (rev p2), Vector.fromList (rev r2))))
  | convert_p_r_p_r sa p1a r1a p2a r2a ((s, (p1, (r1, (p2, r2)))) :: xs) =
    (if equal_nata sa s
      then convert_p_r_p_r (suc s) (p1 :: p1a) (r1 :: r1a) (p2 :: p2a)
             (r2 :: r2a) xs
      else (raise Fail
             ("state-action pairs are not in order" ^
               implode (shows_prec_nat zero_nat sa [])))
             (fn _ => (raise Fail "undefined")));

fun p_r_p_r_parser l =
  bindb (repeat p_r_p_r_line_parser)
    (fn x => return (convert_p_r_p_r zero_nat [] [] [] [] x)) l;

fun target_parser l =
  bindb (repeat
          (bindb lx_nat
            (fn a =>
              bindb (exactly (equal_char, show_char) [char_0x20])
                (fn _ => return a))))
    (fn x => bindb lx_nat (fn xa => return (xa :: x))) l;

fun gen_reward_parser x =
  bindb lx_wsa
    (fn _ =>
      bindb lx_nat
        (fn _ =>
          bindb lx_wsa
            (fn _ =>
              bindb target_parser
                (fn a => bindb p_r_p_r_parser (fn b => return (a, b))))))
    x;

fun reward_parser l =
  bindb (alt (bindb lx_wsa
               (fn _ =>
                 bindb (exactly (equal_char, show_char)
                         [char_0x6D, char_0x61, char_0x78])
                   (fn _ =>
                     bindb gen_reward_parser
                       (fn x => return let
 val (t, (p1, (r1, (p2, r2)))) = x;
                                       in
 (t, Cert_rmax (p1, r1, p2, r2))
                                       end))))
          (bindb lx_wsa
            (fn _ =>
              bindb (exactly (equal_char, show_char)
                      [char_0x6D, char_0x69, char_0x6E])
                (fn _ =>
                  bindb gen_reward_parser
                    (fn x => return let
                                      val (t, (p1, (r1, (p2, r2)))) = x;
                                    in
                                      (t, Cert_rmin (p1, r1, p2, r2))
                                    end)))))
    (fn x => return (sum_join x)) l;

fun p_r_p_line_parser l =
  bindb lx_ws
    (fn _ =>
      bindb lx_nat
        (fn a =>
          bindb lx_ws
            (fn _ =>
              bindb lx_ennreal
                (fn x =>
                  bindb lx_ws
                    (fn _ =>
                      bindb lx_enat
                        (fn xa =>
                          bindb lx_ws
                            (fn _ =>
                              bindb lx_ennreal
                                (fn xb => return (a, (x, (xa, xb)))))))))))
    l;

fun convert_p_r_p s p1 r1 p2 [] =
  (Vector.fromList (rev p1),
    (Vector.fromList (rev r1), Vector.fromList (rev p2)))
  | convert_p_r_p sa p1a r1a p2a ((s, (p1, (r1, p2))) :: xs) =
    (if equal_nata sa s
      then convert_p_r_p (suc s) (p1 :: p1a) (r1 :: r1a) (p2 :: p2a) xs
      else (raise Fail
             ("state-action pairs are not in order" ^
               implode (shows_prec_nat zero_nat sa [])))
             (fn _ => (raise Fail "undefined")));

fun p_r_p_parser l =
  bindb (repeat p_r_p_line_parser)
    (fn x => return (convert_p_r_p zero_nat [] [] [] x)) l;

fun gen_reach_parser x =
  bindb lx_wsa
    (fn _ =>
      bindb lx_nat
        (fn _ =>
          bindb lx_wsa
            (fn _ =>
              bindb target_parser
                (fn a => bindb p_r_p_parser (fn b => return (a, b))))))
    x;

fun reach_parser l =
  bindb (alt (bindb lx_wsa
               (fn _ =>
                 bindb (exactly (equal_char, show_char)
                         [char_0x6D, char_0x61, char_0x78])
                   (fn _ =>
                     bindb gen_reach_parser
                       (fn x => return let
 val (t, (p1, (r1, p2))) = x;
                                       in
 (t, Cert_pmax (p1, r1, p2))
                                       end))))
          (bindb lx_wsa
            (fn _ =>
              bindb (exactly (equal_char, show_char)
                      [char_0x6D, char_0x69, char_0x6E])
                (fn _ =>
                  bindb gen_reach_parser
                    (fn x => return let
                                      val (t, (p1, (r1, p2))) = x;
                                    in
                                      (t, Cert_pmin (p1, r1, p2))
                                    end)))))
    (fn x => return (sum_join x)) l;

fun cert_parser l =
  bindb (alt (bindb lx_wsa
               (fn _ =>
                 bindb (exactly (equal_char, show_char)
                         [char_0x72, char_0x65, char_0x61, char_0x63, char_0x68,
                           char_0x72, char_0x65, char_0x77])
                   (fn _ => reward_parser)))
          (bindb lx_wsa
            (fn _ =>
              bindb (exactly (equal_char, show_char)
                      [char_0x72, char_0x65, char_0x61, char_0x63, char_0x68])
                (fn _ => reach_parser))))
    (fn x => return (sum_join x)) l;

fun real_nonneg x = less_eq_real zero_reala x;

fun rep_imdp_reach_result_x_x_bool_iarray_imdp_prod_result
  (Abs_imdp_reach_result_x_x_bool_iarray_imdp_prod_result x) = x;

fun sel21 xa =
  let
    val Error x2 = rep_imdp_reach_result_x_x_bool_iarray_imdp_prod_result xa;
  in
    x2
  end;

fun sel11 xa =
  Abs_imdp_reach
    (case rep_imdp_reach_result_x_x_bool_iarray_imdp_prod_result xa
      of Result x1 => x1 | Error _ => rep_imdp_reach (raise Fail "undefined"));

fun dis1 xa =
  (case rep_imdp_reach_result_x_x_bool_iarray_imdp_prod_result xa
    of Result _ => true | Error _ => false);

fun rep_isom x = (if dis1 x then Result (sel11 x) else Error (sel21 x));

fun lift_imdp_reach_error_aux xb xc =
  Abs_imdp_reach_result_x_x_bool_iarray_imdp_prod_result
    (if not (equal_nata (length xc) (mdp_S xb))
      then Error ["Target state vector has invalid size"] else Result (xb, xc));

fun lift_imdp_reach_error x1 x2 = rep_isom (lift_imdp_reach_error_aux x1 x2);

fun lift_imdp_error mdp =
  (case lift_imdp mdp of Valid a => Result a
    | EmptyActSet => Error ["State has no actions in MDP"]
    | SuccessorOutOfBounds => Error ["MDP successor out of bounds"]
    | NegativeProbability => Error ["Negative probability in MDP"]
    | NegativeReward => Error ["Negative reward in MDP"]
    | ProbabilitySumNotOne => Error ["Sum of probabilities not 1 in MDP"]
    | DuplicateSuccessor =>
      Error ["Duplicate state in MDP transition distribution"]
    | EmptyStateSet => Error ["MDP with no states"]);

fun convert_cert mdp cert =
  binda (lift_imdp_error (convert_mdp mdp))
    (fn mdpa =>
      let
        val (t_list, certa) = cert;
      in
        binda (convert_T (mdp_S mdpa) t_list)
          (fn t =>
            binda (lift_imdp_reach_error mdpa t)
              (fn mdp_reach => Result (mdp_reach, certa)))
      end);

fun show_cert_error T_Invalid = "Invalid target set"
  | show_cert_error Prob_Invalid =
    "Invalid probability vector (length / values)"
  | show_cert_error Ranking_Invalid = "Invalid ranking vector (length / values)"
  | show_cert_error Bellman_Invalid = "Value Vector not (co-)inductive"
  | show_cert_error Err = "Unknown error";

fun elim_cert_result (Error e) f = f (Error e)
  | elim_cert_result (Result (Abs_cert_result c)) f = f (Result c);

fun real_of_int_code i = fract_to_real i one_int;

fun show_cert_result (Result CertValid) = "Certificate valid!"
  | show_cert_result (Result (CertInvalid err)) =
    "Certificate invalid!" ^ show_cert_error err
  | show_cert_result (Error err) = foldr (fn a => fn b => a ^ b) err "";

fun parse_certificate mdp_str cert_str =
  binda (parse mdp_parser mdp_str)
    (fn mdp_raw =>
      binda (lift_imdp_error mdp_raw)
        (fn mdp =>
          binda (parse cert_parser cert_str)
            (fn (t_list, cert) =>
              binda (convert_T (mdp_S mdp) t_list)
                (fn t =>
                  binda (lift_imdp_reach_error mdp t)
                    (fn mdp_reach => Result (mdp_reach, cert))))));

fun certificate_checker mdp_str cert_str =
  binda (parse mdp_parser mdp_str)
    (fn mdp_raw =>
      binda (lift_imdp_error mdp_raw)
        (fn mdp =>
          binda (parse cert_parser cert_str)
            (fn (t_list, cert) =>
              binda (convert_T (mdp_S mdp) t_list)
                (fn t =>
                  binda (lift_imdp_reach_error mdp t)
                    (fn mdp_reach =>
                      Result (check_certificate mdp_reach cert))))));

fun certificate_checker_parsed mdp cert =
  binda (lift_imdp_error (convert_mdp mdp))
    (fn mdpa =>
      let
        val (t_list, certa) = cert;
      in
        binda (convert_T (mdp_S mdpa) t_list)
          (fn t =>
            binda (lift_imdp_reach_error mdpa t)
              (fn mdp_reach => Result (check_certificate mdp_reach certa)))
      end);

end; (*struct MDP_Certificate_Checker*)
