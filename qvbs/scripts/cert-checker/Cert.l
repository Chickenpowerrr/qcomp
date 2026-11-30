%defs (
  open Tokens
  open MDP_Certificate_Checker
  type lex_result = token
  fun eof() = EOF
);

%let eol=("\n"|"\013\n"|"\013");
%let ws=("\009"|"\011"|"\012"|" "|{eol});
%let alpha=[a-zA-Z];
%let digit=[0-9];
%let int={digit}+;

"#" [^\n]* => (skip());
{ws}+		=> (skip());
"reach"		=> (REACH);
"reachrew"	=> (REWARD);
"max"		=> (MAX);
"min"		=> (MIN);
{int}		=> (INT (valOf (IntInf.fromString yytext)));
"("		=> (LP);
")"		=> (RP);
"/"		=> (DIV);
"inf"		=> (INF);
"vectors"	=> (VECTORS);
