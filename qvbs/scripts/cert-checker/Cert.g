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
  | VECTORS ("vectors")
  ;

cert : 
	REACH MIN target VECTORS reachcert => ( (target, Cert_pmin reachcert) )
|	REACH MAX target VECTORS reachcert => ( (target, Cert_pmax reachcert) )
|	REWARD MIN target VECTORS rewardcert => ( (target, Cert_rmin rewardcert) )
|	REWARD MAX target VECTORS rewardcert => ( (target, Cert_rmax rewardcert) )
;

nat_ignore : INT => ();

int : INT => ( Int_of_integer INT );
nat : INT => ( nat_of_integer INT );

enat : 		
	nat => ( Enat nat ) |
	INF => ( Infinity_enat );

rat : 
	int (DIV int => ( int ))? => ( case SR of NONE => real_of_int_code int | SOME int2 => fract_to_real int int2 );

erat : 
	rat => ( ennreal rat ) | 
	INF => ( infinity_ennreala );

target : nat_ignore (nat)+ => ( SR );

reachline : nat_ignore erat enat erat => ( (erat1, enat, erat2) );
reachcert : (reachline)* => ( reach_array SR );

rewardline : nat_ignore erat enat erat enat => ( (erat1, enat1, erat2, enat2) );
rewardcert : (rewardline)* => ( reward_array SR );

