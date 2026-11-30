structure Tokens =
  struct
    datatype token
      = INT of IntInf.int
      | LP
      | RP
      | REACH
      | REWARD
      | MIN
      | MAX
      | DIV
      | INF
      | EOF
    val allToks = [
            LP, RP, REACH, REWARD, MIN, MAX, DIV, INF, EOF
           ]
    fun toString tok =
(case (tok)
 of (INT(_)) => "INT"
  | (LP) => "("
  | (RP) => ")"
  | (REACH) => "reach"
  | (REWARD) => "reachrew"
  | (MIN) => "min"
  | (MAX) => "max"
  | (DIV) => "/"
  | (INF) => "inf"
  | (EOF) => "EOF"
(* end case *))
    fun isKW tok =
(case (tok)
 of (INT(_)) => false
  | (LP) => false
  | (RP) => false
  | (REACH) => false
  | (REWARD) => false
  | (MIN) => false
  | (MAX) => false
  | (DIV) => false
  | (INF) => false
  | (EOF) => false
(* end case *))
    fun isEOF EOF = true
      | isEOF _ = false
  end (* Tokens *)

functor ParseFn (Lex : ANTLR_LEXER) = struct

  local
    structure Tok =
Tokens
    structure UserCode =
      struct

  open MDP_Certificate_Checker

fun mdp_PROD_1_ACT (SR, nat_ignore2, nat_ignore1, SR_SPAN : (Lex.pos * Lex.pos), nat_ignore2_SPAN : (Lex.pos * Lex.pos), nat_ignore1_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( SR )
fun nat_ignore_PROD_1_ACT (INT, INT_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ()
fun int_PROD_1_ACT (INT, INT_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( Int_of_integer INT )
fun nat_PROD_1_ACT (INT, INT_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( nat_of_integer INT )
fun rat_PROD_1_ACT (DIV, int2, int1, DIV_SPAN : (Lex.pos * Lex.pos), int2_SPAN : (Lex.pos * Lex.pos), int1_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( fract_to_real int1 int2 )
fun rat_PROD_2_ACT (int, int_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  (real_of_int_code int)
fun transition_PROD_1_ACT (LP, RP, rat, nat, LP_SPAN : (Lex.pos * Lex.pos), RP_SPAN : (Lex.pos * Lex.pos), rat_SPAN : (Lex.pos * Lex.pos), nat_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( (nat, rat) )
fun transitions_PROD_1_ACT (SR, rat, nat1, nat2, SR_SPAN : (Lex.pos * Lex.pos), rat_SPAN : (Lex.pos * Lex.pos), nat1_SPAN : (Lex.pos * Lex.pos), nat2_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( (nat1, (nat2, (SR, rat))) )
      end (* UserCode *)

    structure Err = AntlrErrHandler(
      structure Tok = Tok
      structure Lex = Lex)

(* replace functor with inline structure for better optimization
    structure EBNF = AntlrEBNF(
      struct
	type strm = Err.wstream
	val getSpan = Err.getSpan
      end)
*)
    structure EBNF =
      struct
	fun optional (pred, parse, strm) =
	      if pred strm
		then let
		  val (y, span, strm') = parse strm
		  in
		    (SOME y, span, strm')
		  end
		else (NONE, Err.getSpan strm, strm)

	fun closure (pred, parse, strm) = let
	      fun iter (strm, (left, right), ys) =
		    if pred strm
		      then let
			val (y, (_, right'), strm') = parse strm
			in iter (strm', (left, right'), y::ys)
			end
		      else (List.rev ys, (left, right), strm)
	      in
		iter (strm, Err.getSpan strm, [])
	      end

	fun posclos (pred, parse, strm) = let
	      val (y, (left, _), strm') = parse strm
	      val (ys, (_, right), strm'') = closure (pred, parse, strm')
	      in
		(y::ys, (left, right), strm'')
	      end
      end

    fun mk lexFn = let
fun getS() = {}
fun putS{} = ()
fun unwrap (ret, strm, repairs) = (ret, strm, repairs)
        val (eh, lex) = Err.mkErrHandler {get = getS, put = putS}
	fun fail() = Err.failure eh
	fun tryProds (strm, prods) = let
	  fun try [] = fail()
	    | try (prod :: prods) =
	        (Err.whileDisabled eh (fn() => prod strm))
		handle Err.ParseError => try (prods)
          in try prods end
fun matchINT strm = (case (lex(strm))
 of (Tok.INT(x), span, strm') => (x, span, strm')
  | _ => fail()
(* end case *))
fun matchLP strm = (case (lex(strm))
 of (Tok.LP, span, strm') => ((), span, strm')
  | _ => fail()
(* end case *))
fun matchRP strm = (case (lex(strm))
 of (Tok.RP, span, strm') => ((), span, strm')
  | _ => fail()
(* end case *))
fun matchREACH strm = (case (lex(strm))
 of (Tok.REACH, span, strm') => ((), span, strm')
  | _ => fail()
(* end case *))
fun matchREWARD strm = (case (lex(strm))
 of (Tok.REWARD, span, strm') => ((), span, strm')
  | _ => fail()
(* end case *))
fun matchMIN strm = (case (lex(strm))
 of (Tok.MIN, span, strm') => ((), span, strm')
  | _ => fail()
(* end case *))
fun matchMAX strm = (case (lex(strm))
 of (Tok.MAX, span, strm') => ((), span, strm')
  | _ => fail()
(* end case *))
fun matchDIV strm = (case (lex(strm))
 of (Tok.DIV, span, strm') => ((), span, strm')
  | _ => fail()
(* end case *))
fun matchINF strm = (case (lex(strm))
 of (Tok.INF, span, strm') => ((), span, strm')
  | _ => fail()
(* end case *))
fun matchEOF strm = (case (lex(strm))
 of (Tok.EOF, span, strm') => ((), span, strm')
  | _ => fail()
(* end case *))

val (mdp_NT) = 
let
fun int_NT (strm) = let
      val (INT_RES, INT_SPAN, strm') = matchINT(strm)
      val FULL_SPAN = (#1(INT_SPAN), #2(INT_SPAN))
      in
        (UserCode.int_PROD_1_ACT (INT_RES, INT_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun rat_NT (strm) = let
      fun rat_PROD_1 (strm) = let
            val (int1_RES, int1_SPAN, strm') = int_NT(strm)
            val (DIV_RES, DIV_SPAN, strm') = matchDIV(strm')
            val (int2_RES, int2_SPAN, strm') = int_NT(strm')
            val FULL_SPAN = (#1(int1_SPAN), #2(int2_SPAN))
            in
              (UserCode.rat_PROD_1_ACT (DIV_RES, int2_RES, int1_RES, DIV_SPAN : (Lex.pos * Lex.pos), int2_SPAN : (Lex.pos * Lex.pos), int1_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
                FULL_SPAN, strm')
            end
      fun rat_PROD_2 (strm) = let
            val (int_RES, int_SPAN, strm') = int_NT(strm)
            val FULL_SPAN = (#1(int_SPAN), #2(int_SPAN))
            in
              (UserCode.rat_PROD_2_ACT (int_RES, int_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
                FULL_SPAN, strm')
            end
      in
        (case (lex(strm))
         of (Tok.INT(_), _, strm') =>
              (case (lex(strm'))
               of (Tok.DIV, _, strm') => rat_PROD_1(strm)
                | (Tok.INT(_), _, strm') => rat_PROD_2(strm)
                | (Tok.RP, _, strm') => rat_PROD_2(strm)
                | (Tok.EOF, _, strm') => rat_PROD_2(strm)
                | _ => fail()
              (* end case *))
          | _ => fail()
        (* end case *))
      end
fun nat_NT (strm) = let
      val (INT_RES, INT_SPAN, strm') = matchINT(strm)
      val FULL_SPAN = (#1(INT_SPAN), #2(INT_SPAN))
      in
        (UserCode.nat_PROD_1_ACT (INT_RES, INT_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun transition_NT (strm) = let
      val (LP_RES, LP_SPAN, strm') = matchLP(strm)
      val (nat_RES, nat_SPAN, strm') = nat_NT(strm')
      val (rat_RES, rat_SPAN, strm') = rat_NT(strm')
      val (RP_RES, RP_SPAN, strm') = matchRP(strm')
      val FULL_SPAN = (#1(LP_SPAN), #2(RP_SPAN))
      in
        (UserCode.transition_PROD_1_ACT (LP_RES, RP_RES, rat_RES, nat_RES, LP_SPAN : (Lex.pos * Lex.pos), RP_SPAN : (Lex.pos * Lex.pos), rat_SPAN : (Lex.pos * Lex.pos), nat_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun transitions_NT (strm) = let
      val (nat1_RES, nat1_SPAN, strm') = nat_NT(strm)
      val (nat2_RES, nat2_SPAN, strm') = nat_NT(strm')
      fun transitions_PROD_1_SUBRULE_1_NT (strm) = let
            val (transition_RES, transition_SPAN, strm') = transition_NT(strm)
            val FULL_SPAN = (#1(transition_SPAN), #2(transition_SPAN))
            in
              ((transition_RES), FULL_SPAN, strm')
            end
      fun transitions_PROD_1_SUBRULE_1_PRED (strm) = (case (lex(strm))
             of (Tok.LP, _, strm') => true
              | _ => false
            (* end case *))
      val (SR_RES, SR_SPAN, strm') = EBNF.closure(transitions_PROD_1_SUBRULE_1_PRED, transitions_PROD_1_SUBRULE_1_NT, strm')
      val (rat_RES, rat_SPAN, strm') = rat_NT(strm')
      val FULL_SPAN = (#1(nat1_SPAN), #2(rat_SPAN))
      in
        (UserCode.transitions_PROD_1_ACT (SR_RES, rat_RES, nat1_RES, nat2_RES, SR_SPAN : (Lex.pos * Lex.pos), rat_SPAN : (Lex.pos * Lex.pos), nat1_SPAN : (Lex.pos * Lex.pos), nat2_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun nat_ignore_NT (strm) = let
      val (INT_RES, INT_SPAN, strm') = matchINT(strm)
      val FULL_SPAN = (#1(INT_SPAN), #2(INT_SPAN))
      in
        (UserCode.nat_ignore_PROD_1_ACT (INT_RES, INT_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun mdp_NT (strm) = let
      val (nat_ignore1_RES, nat_ignore1_SPAN, strm') = nat_ignore_NT(strm)
      val (nat_ignore2_RES, nat_ignore2_SPAN, strm') = nat_ignore_NT(strm')
      fun mdp_PROD_1_SUBRULE_1_NT (strm) = let
            val (transitions_RES, transitions_SPAN, strm') = transitions_NT(strm)
            val FULL_SPAN = (#1(transitions_SPAN), #2(transitions_SPAN))
            in
              ((transitions_RES), FULL_SPAN, strm')
            end
      fun mdp_PROD_1_SUBRULE_1_PRED (strm) = (case (lex(strm))
             of (Tok.INT(_), _, strm') => true
              | _ => false
            (* end case *))
      val (SR_RES, SR_SPAN, strm') = EBNF.closure(mdp_PROD_1_SUBRULE_1_PRED, mdp_PROD_1_SUBRULE_1_NT, strm')
      val FULL_SPAN = (#1(nat_ignore1_SPAN), #2(SR_SPAN))
      in
        (UserCode.mdp_PROD_1_ACT (SR_RES, nat_ignore2_RES, nat_ignore1_RES, SR_SPAN : (Lex.pos * Lex.pos), nat_ignore2_SPAN : (Lex.pos * Lex.pos), nat_ignore1_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
in
  (mdp_NT)
end
val mdp_NT =  fn s => unwrap (Err.launch (eh, lexFn, mdp_NT , true) s)

in (mdp_NT) end
  in
fun parse lexFn  s = let val (mdp_NT) = mk lexFn in mdp_NT s end

  end

end
