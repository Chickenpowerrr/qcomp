    open MDP_Certificate_Checker
      
    structure P_MDP = P_MDP(L_MDP)
    structure P_Cert = P_Cert(L_Cert)
    
fun println x = print (x ^ "\n")

fun exit_fail msg = (
  println msg;
  OS.Process.exit(OS.Process.failure)
)
    fun errMsg l = 
	  TextIO.output(TextIO.stdErr, String.concat l)

    fun parse_mdp strm = let
	  val s = L_MDP.streamifyInstream strm
	  val sm = AntlrStreamPos.mkSourcemap()
	  val (p, s', errors) = P_MDP.parse (L_MDP.lex sm) s before TextIO.closeIn strm
	  fun doErr err = print ("Syntax error " ^ 
			    AntlrRepair.repairToString T_MDP.toString sm err ^ "\n")
	  in
            app doErr errors;
	    Option.valOf p
	  end

    fun parse_cert strm = let
	  val s = L_Cert.streamifyInstream strm
	  val sm = AntlrStreamPos.mkSourcemap()
	  val (p, s', errors) = P_Cert.parse (L_Cert.lex sm) s before TextIO.closeIn strm
	  fun doErr err = print ("Syntax error " ^ 
			    AntlrRepair.repairToString T_Cert.toString sm err ^ "\n")
	  in
            app doErr errors;
	    Option.valOf p 
	  end

    fun main (_, [mdp_file, cert_file]) = (let
        val _ = print ("Start parsing\n")
        val mdp = parse_mdp (TextIO.openIn mdp_file)
        val _ = print ("Parsed MDP\n")
        val _ = print ("Parsed Certificate\n")
    in ()
    end
    )

val args = CommandLine.arguments()

val res =
case args of 
  mdp_file::cert_file::rest =>
    let
        val parse_timer = Timer.startRealTimer () 
        val mdp = parse_mdp (TextIO.openIn mdp_file)
        val cert = parse_cert (TextIO.openIn cert_file)
        val (mdp, cert) = (
                case MDP_Certificate_Checker.convert_cert mdp cert of
                 MDP_Certificate_Checker.Result (mdp, cert) => (mdp, cert)
               | MDP_Certificate_Checker.Error msg => exit_fail(String.concat msg))
        val t_parse = Time.toString (Timer.checkRealTimer parse_timer)
        val _ = print ("Time Parsing: " ^ t_parse ^ " s\n")
        val check_timer = Timer.startRealTimer () 
        val res = MDP_Certificate_Checker.check_certificate mdp cert
        val t_check = Time.toString (Timer.checkRealTimer check_timer)
        val _ = print ("Time Checking: " ^ t_check ^ " s\n")
        val _ = print "Checking certificate done\n"
    in
      MDP_Certificate_Checker.Result res
    end
| _ => (
    println("Invalid command line arguments");
    exit_fail("Error")
  )

  val _ = 
    MDP_Certificate_Checker.elim_cert_result res (fn r => print (MDP_Certificate_Checker.show_cert_result r))
  val _ = print "\n"
