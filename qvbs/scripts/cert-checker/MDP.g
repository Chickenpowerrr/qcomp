(* Certificates for MDP rewards/reachability *)
%defs (
  open MDP_Certificate_Checker
);

%tokens
  : INT of IntInf.int
  | LP ("(")
  | RP (")")
  | REACH ("reach")
  | REWARD ("reachrew")
  | MIN ("min")
  | MAX ("max")
  | DIV ("/")
  | INF ("inf")
  ;

mdp : nat_ignore nat_ignore (transitions)* => ( SR );

nat_ignore : INT => ();

int : INT => ( Int_of_integer INT );
nat : INT => ( nat_of_integer INT );
rat : 
	int DIV int => ( fract_to_real int1 int2 ) |
	int => (real_of_int_code int) ;
transition: LP nat rat RP => ( (nat, rat) );
transitions : nat nat (transition)* rat => ( (nat1, (nat2, (SR, rat))) );

