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
      | VECTORS
      | EOF
    val allToks = [
            LP, RP, REACH, REWARD, MIN, MAX, DIV, INF, VECTORS, EOF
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
  | (VECTORS) => "vectors"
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
  | (VECTORS) => false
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

fun cert_PROD_1_ACT (target, MIN, VECTORS, REACH, reachcert, target_SPAN : (Lex.pos * Lex.pos), MIN_SPAN : (Lex.pos * Lex.pos), VECTORS_SPAN : (Lex.pos * Lex.pos), REACH_SPAN : (Lex.pos * Lex.pos), reachcert_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( (target, Cert_pmin reachcert) )
fun cert_PROD_2_ACT (target, MAX, VECTORS, REACH, reachcert, target_SPAN : (Lex.pos * Lex.pos), MAX_SPAN : (Lex.pos * Lex.pos), VECTORS_SPAN : (Lex.pos * Lex.pos), REACH_SPAN : (Lex.pos * Lex.pos), reachcert_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( (target, Cert_pmax reachcert) )
fun cert_PROD_3_ACT (target, REWARD, MIN, rewardcert, VECTORS, target_SPAN : (Lex.pos * Lex.pos), REWARD_SPAN : (Lex.pos * Lex.pos), MIN_SPAN : (Lex.pos * Lex.pos), rewardcert_SPAN : (Lex.pos * Lex.pos), VECTORS_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( (target, Cert_rmin rewardcert) )
fun cert_PROD_4_ACT (target, REWARD, MAX, rewardcert, VECTORS, target_SPAN : (Lex.pos * Lex.pos), REWARD_SPAN : (Lex.pos * Lex.pos), MAX_SPAN : (Lex.pos * Lex.pos), rewardcert_SPAN : (Lex.pos * Lex.pos), VECTORS_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( (target, Cert_rmax rewardcert) )
fun nat_ignore_PROD_1_ACT (INT, INT_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ()
fun int_PROD_1_ACT (INT, INT_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( Int_of_integer INT )
fun nat_PROD_1_ACT (INT, INT_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( nat_of_integer INT )
fun enat_PROD_1_ACT (nat, nat_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( Enat nat )
fun enat_PROD_2_ACT (INF, INF_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( Infinity_enat )
fun rat_PROD_1_SUBRULE_1_PROD_1_ACT (int, DIV, int_SPAN : (Lex.pos * Lex.pos), DIV_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( int )
fun rat_PROD_1_ACT (SR, int, SR_SPAN : (Lex.pos * Lex.pos), int_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( case SR of NONE => real_of_int_code int | SOME int2 => fract_to_real int int2 )
fun erat_PROD_1_ACT (rat, rat_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( ennreal rat )
fun erat_PROD_2_ACT (INF, INF_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( infinity_ennreala )
fun target_PROD_1_ACT (SR, nat_ignore, SR_SPAN : (Lex.pos * Lex.pos), nat_ignore_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( SR )
fun reachline_PROD_1_ACT (enat, nat_ignore, erat2, erat1, enat_SPAN : (Lex.pos * Lex.pos), nat_ignore_SPAN : (Lex.pos * Lex.pos), erat2_SPAN : (Lex.pos * Lex.pos), erat1_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( (erat1, enat, erat2) )
fun reachcert_PROD_1_ACT (SR, SR_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( reach_array SR )
fun rewardline_PROD_1_ACT (enat2, enat1, nat_ignore, erat2, erat1, enat2_SPAN : (Lex.pos * Lex.pos), enat1_SPAN : (Lex.pos * Lex.pos), nat_ignore_SPAN : (Lex.pos * Lex.pos), erat2_SPAN : (Lex.pos * Lex.pos), erat1_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( (erat1, enat1, erat2, enat2) )
fun rewardcert_PROD_1_ACT (SR, SR_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)) = 
  ( reward_array SR )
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
fun matchVECTORS strm = (case (lex(strm))
 of (Tok.VECTORS, span, strm') => ((), span, strm')
  | _ => fail()
(* end case *))
fun matchEOF strm = (case (lex(strm))
 of (Tok.EOF, span, strm') => ((), span, strm')
  | _ => fail()
(* end case *))

val (cert_NT) = 
let
fun nat_NT (strm) = let
      val (INT_RES, INT_SPAN, strm') = matchINT(strm)
      val FULL_SPAN = (#1(INT_SPAN), #2(INT_SPAN))
      in
        (UserCode.nat_PROD_1_ACT (INT_RES, INT_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun enat_NT (strm) = let
      fun enat_PROD_1 (strm) = let
            val (nat_RES, nat_SPAN, strm') = nat_NT(strm)
            val FULL_SPAN = (#1(nat_SPAN), #2(nat_SPAN))
            in
              (UserCode.enat_PROD_1_ACT (nat_RES, nat_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
                FULL_SPAN, strm')
            end
      fun enat_PROD_2 (strm) = let
            val (INF_RES, INF_SPAN, strm') = matchINF(strm)
            val FULL_SPAN = (#1(INF_SPAN), #2(INF_SPAN))
            in
              (UserCode.enat_PROD_2_ACT (INF_RES, INF_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
                FULL_SPAN, strm')
            end
      in
        (case (lex(strm))
         of (Tok.INF, _, strm') => enat_PROD_2(strm)
          | (Tok.INT(_), _, strm') => enat_PROD_1(strm)
          | _ => fail()
        (* end case *))
      end
fun int_NT (strm) = let
      val (INT_RES, INT_SPAN, strm') = matchINT(strm)
      val FULL_SPAN = (#1(INT_SPAN), #2(INT_SPAN))
      in
        (UserCode.int_PROD_1_ACT (INT_RES, INT_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun rat_NT (strm) = let
      val (int_RES, int_SPAN, strm') = int_NT(strm)
      fun rat_PROD_1_SUBRULE_1_NT (strm) = let
            val (DIV_RES, DIV_SPAN, strm') = matchDIV(strm)
            val (int_RES, int_SPAN, strm') = int_NT(strm')
            val FULL_SPAN = (#1(DIV_SPAN), #2(int_SPAN))
            in
              (UserCode.rat_PROD_1_SUBRULE_1_PROD_1_ACT (int_RES, DIV_RES, int_SPAN : (Lex.pos * Lex.pos), DIV_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
                FULL_SPAN, strm')
            end
      fun rat_PROD_1_SUBRULE_1_PRED (strm) = (case (lex(strm))
             of (Tok.DIV, _, strm') => true
              | _ => false
            (* end case *))
      val (SR_RES, SR_SPAN, strm') = EBNF.optional(rat_PROD_1_SUBRULE_1_PRED, rat_PROD_1_SUBRULE_1_NT, strm')
      val FULL_SPAN = (#1(int_SPAN), #2(SR_SPAN))
      in
        (UserCode.rat_PROD_1_ACT (SR_RES, int_RES, SR_SPAN : (Lex.pos * Lex.pos), int_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun erat_NT (strm) = let
      fun erat_PROD_1 (strm) = let
            val (rat_RES, rat_SPAN, strm') = rat_NT(strm)
            val FULL_SPAN = (#1(rat_SPAN), #2(rat_SPAN))
            in
              (UserCode.erat_PROD_1_ACT (rat_RES, rat_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
                FULL_SPAN, strm')
            end
      fun erat_PROD_2 (strm) = let
            val (INF_RES, INF_SPAN, strm') = matchINF(strm)
            val FULL_SPAN = (#1(INF_SPAN), #2(INF_SPAN))
            in
              (UserCode.erat_PROD_2_ACT (INF_RES, INF_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
                FULL_SPAN, strm')
            end
      in
        (case (lex(strm))
         of (Tok.INF, _, strm') => erat_PROD_2(strm)
          | (Tok.INT(_), _, strm') => erat_PROD_1(strm)
          | _ => fail()
        (* end case *))
      end
fun nat_ignore_NT (strm) = let
      val (INT_RES, INT_SPAN, strm') = matchINT(strm)
      val FULL_SPAN = (#1(INT_SPAN), #2(INT_SPAN))
      in
        (UserCode.nat_ignore_PROD_1_ACT (INT_RES, INT_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun rewardline_NT (strm) = let
      val (nat_ignore_RES, nat_ignore_SPAN, strm') = nat_ignore_NT(strm)
      val (erat1_RES, erat1_SPAN, strm') = erat_NT(strm')
      val (enat1_RES, enat1_SPAN, strm') = enat_NT(strm')
      val (erat2_RES, erat2_SPAN, strm') = erat_NT(strm')
      val (enat2_RES, enat2_SPAN, strm') = enat_NT(strm')
      val FULL_SPAN = (#1(nat_ignore_SPAN), #2(enat2_SPAN))
      in
        (UserCode.rewardline_PROD_1_ACT (enat2_RES, enat1_RES, nat_ignore_RES, erat2_RES, erat1_RES, enat2_SPAN : (Lex.pos * Lex.pos), enat1_SPAN : (Lex.pos * Lex.pos), nat_ignore_SPAN : (Lex.pos * Lex.pos), erat2_SPAN : (Lex.pos * Lex.pos), erat1_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun rewardcert_NT (strm) = let
      fun rewardcert_PROD_1_SUBRULE_1_NT (strm) = let
            val (rewardline_RES, rewardline_SPAN, strm') = rewardline_NT(strm)
            val FULL_SPAN = (#1(rewardline_SPAN), #2(rewardline_SPAN))
            in
              ((rewardline_RES), FULL_SPAN, strm')
            end
      fun rewardcert_PROD_1_SUBRULE_1_PRED (strm) = (case (lex(strm))
             of (Tok.INT(_), _, strm') => true
              | _ => false
            (* end case *))
      val (SR_RES, SR_SPAN, strm') = EBNF.closure(rewardcert_PROD_1_SUBRULE_1_PRED, rewardcert_PROD_1_SUBRULE_1_NT, strm)
      val FULL_SPAN = (#1(SR_SPAN), #2(SR_SPAN))
      in
        (UserCode.rewardcert_PROD_1_ACT (SR_RES, SR_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun target_NT (strm) = let
      val (nat_ignore_RES, nat_ignore_SPAN, strm') = nat_ignore_NT(strm)
      fun target_PROD_1_SUBRULE_1_NT (strm) = let
            val (nat_RES, nat_SPAN, strm') = nat_NT(strm)
            val FULL_SPAN = (#1(nat_SPAN), #2(nat_SPAN))
            in
              ((nat_RES), FULL_SPAN, strm')
            end
      fun target_PROD_1_SUBRULE_1_PRED (strm) = (case (lex(strm))
             of (Tok.INT(_), _, strm') => true
              | _ => false
            (* end case *))
      val (SR_RES, SR_SPAN, strm') = EBNF.posclos(target_PROD_1_SUBRULE_1_PRED, target_PROD_1_SUBRULE_1_NT, strm')
      val FULL_SPAN = (#1(nat_ignore_SPAN), #2(SR_SPAN))
      in
        (UserCode.target_PROD_1_ACT (SR_RES, nat_ignore_RES, SR_SPAN : (Lex.pos * Lex.pos), nat_ignore_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun reachline_NT (strm) = let
      val (nat_ignore_RES, nat_ignore_SPAN, strm') = nat_ignore_NT(strm)
      val (erat1_RES, erat1_SPAN, strm') = erat_NT(strm')
      val (enat_RES, enat_SPAN, strm') = enat_NT(strm')
      val (erat2_RES, erat2_SPAN, strm') = erat_NT(strm')
      val FULL_SPAN = (#1(nat_ignore_SPAN), #2(erat2_SPAN))
      in
        (UserCode.reachline_PROD_1_ACT (enat_RES, nat_ignore_RES, erat2_RES, erat1_RES, enat_SPAN : (Lex.pos * Lex.pos), nat_ignore_SPAN : (Lex.pos * Lex.pos), erat2_SPAN : (Lex.pos * Lex.pos), erat1_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun reachcert_NT (strm) = let
      fun reachcert_PROD_1_SUBRULE_1_NT (strm) = let
            val (reachline_RES, reachline_SPAN, strm') = reachline_NT(strm)
            val FULL_SPAN = (#1(reachline_SPAN), #2(reachline_SPAN))
            in
              ((reachline_RES), FULL_SPAN, strm')
            end
      fun reachcert_PROD_1_SUBRULE_1_PRED (strm) = (case (lex(strm))
             of (Tok.INT(_), _, strm') => true
              | _ => false
            (* end case *))
      val (SR_RES, SR_SPAN, strm') = EBNF.closure(reachcert_PROD_1_SUBRULE_1_PRED, reachcert_PROD_1_SUBRULE_1_NT, strm)
      val FULL_SPAN = (#1(SR_SPAN), #2(SR_SPAN))
      in
        (UserCode.reachcert_PROD_1_ACT (SR_RES, SR_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
          FULL_SPAN, strm')
      end
fun cert_NT (strm) = let
      fun cert_PROD_1 (strm) = let
            val (REACH_RES, REACH_SPAN, strm') = matchREACH(strm)
            val (MIN_RES, MIN_SPAN, strm') = matchMIN(strm')
            val (target_RES, target_SPAN, strm') = target_NT(strm')
            val (VECTORS_RES, VECTORS_SPAN, strm') = matchVECTORS(strm')
            val (reachcert_RES, reachcert_SPAN, strm') = reachcert_NT(strm')
            val FULL_SPAN = (#1(REACH_SPAN), #2(reachcert_SPAN))
            in
              (UserCode.cert_PROD_1_ACT (target_RES, MIN_RES, VECTORS_RES, REACH_RES, reachcert_RES, target_SPAN : (Lex.pos * Lex.pos), MIN_SPAN : (Lex.pos * Lex.pos), VECTORS_SPAN : (Lex.pos * Lex.pos), REACH_SPAN : (Lex.pos * Lex.pos), reachcert_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
                FULL_SPAN, strm')
            end
      fun cert_PROD_2 (strm) = let
            val (REACH_RES, REACH_SPAN, strm') = matchREACH(strm)
            val (MAX_RES, MAX_SPAN, strm') = matchMAX(strm')
            val (target_RES, target_SPAN, strm') = target_NT(strm')
            val (VECTORS_RES, VECTORS_SPAN, strm') = matchVECTORS(strm')
            val (reachcert_RES, reachcert_SPAN, strm') = reachcert_NT(strm')
            val FULL_SPAN = (#1(REACH_SPAN), #2(reachcert_SPAN))
            in
              (UserCode.cert_PROD_2_ACT (target_RES, MAX_RES, VECTORS_RES, REACH_RES, reachcert_RES, target_SPAN : (Lex.pos * Lex.pos), MAX_SPAN : (Lex.pos * Lex.pos), VECTORS_SPAN : (Lex.pos * Lex.pos), REACH_SPAN : (Lex.pos * Lex.pos), reachcert_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
                FULL_SPAN, strm')
            end
      fun cert_PROD_3 (strm) = let
            val (REWARD_RES, REWARD_SPAN, strm') = matchREWARD(strm)
            val (MIN_RES, MIN_SPAN, strm') = matchMIN(strm')
            val (target_RES, target_SPAN, strm') = target_NT(strm')
            val (VECTORS_RES, VECTORS_SPAN, strm') = matchVECTORS(strm')
            val (rewardcert_RES, rewardcert_SPAN, strm') = rewardcert_NT(strm')
            val FULL_SPAN = (#1(REWARD_SPAN), #2(rewardcert_SPAN))
            in
              (UserCode.cert_PROD_3_ACT (target_RES, REWARD_RES, MIN_RES, rewardcert_RES, VECTORS_RES, target_SPAN : (Lex.pos * Lex.pos), REWARD_SPAN : (Lex.pos * Lex.pos), MIN_SPAN : (Lex.pos * Lex.pos), rewardcert_SPAN : (Lex.pos * Lex.pos), VECTORS_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
                FULL_SPAN, strm')
            end
      fun cert_PROD_4 (strm) = let
            val (REWARD_RES, REWARD_SPAN, strm') = matchREWARD(strm)
            val (MAX_RES, MAX_SPAN, strm') = matchMAX(strm')
            val (target_RES, target_SPAN, strm') = target_NT(strm')
            val (VECTORS_RES, VECTORS_SPAN, strm') = matchVECTORS(strm')
            val (rewardcert_RES, rewardcert_SPAN, strm') = rewardcert_NT(strm')
            val FULL_SPAN = (#1(REWARD_SPAN), #2(rewardcert_SPAN))
            in
              (UserCode.cert_PROD_4_ACT (target_RES, REWARD_RES, MAX_RES, rewardcert_RES, VECTORS_RES, target_SPAN : (Lex.pos * Lex.pos), REWARD_SPAN : (Lex.pos * Lex.pos), MAX_SPAN : (Lex.pos * Lex.pos), rewardcert_SPAN : (Lex.pos * Lex.pos), VECTORS_SPAN : (Lex.pos * Lex.pos), FULL_SPAN : (Lex.pos * Lex.pos)),
                FULL_SPAN, strm')
            end
      in
        (case (lex(strm))
         of (Tok.REACH, _, strm') =>
              (case (lex(strm'))
               of (Tok.MIN, _, strm') => cert_PROD_1(strm)
                | (Tok.MAX, _, strm') => cert_PROD_2(strm)
                | _ => fail()
              (* end case *))
          | (Tok.REWARD, _, strm') =>
              (case (lex(strm'))
               of (Tok.MIN, _, strm') => cert_PROD_3(strm)
                | (Tok.MAX, _, strm') => cert_PROD_4(strm)
                | _ => fail()
              (* end case *))
          | _ => fail()
        (* end case *))
      end
in
  (cert_NT)
end
val cert_NT =  fn s => unwrap (Err.launch (eh, lexFn, cert_NT , true) s)

in (cert_NT) end
  in
fun parse lexFn  s = let val (cert_NT) = mk lexFn in cert_NT s end

  end

end
