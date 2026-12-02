"""Run a command under BenchExec, which limits and measures it. Runs INSIDE a QVBS Docker image that has BenchExec;
qvbs_common.run_in_docker() calls it when a script is given --benchexec:
  python3 measure.py --cores 2,3 --memlimit 12884901888 --timelimit 600 -- storm --jani ...
The command gets exactly the given CPU cores, at most --memlimit bytes of memory (no swap) and --timelimit seconds of
CPU time (and 30 s more of wall time); BenchExec stops it and all its child processes at the first limit it reaches.
Its standard output and error are passed on, followed by one line on standard output:
  MEASURED {"cputime": s, "walltime": s, "memory": peak bytes, "cores": [...], "terminationreason": "memory"}
("terminationreason" only if a limit stopped it: cputime, walltime, memory, or failed if it could not start).
The exit code is the command's own. BenchExec needs the container to run with --privileged --cap-drop=all.
"""

import argparse
import json
import sys
import tempfile

from benchexec.runexecutor import RunExecutor


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument("--cores", required=True, help="comma-separated CPU numbers")
	ap.add_argument("--memlimit", type=int, required=True, help="bytes")
	ap.add_argument("--timelimit", type=int, required=True, help="seconds of CPU time")
	ap.add_argument("command", nargs=argparse.REMAINDER)
	args = ap.parse_args()
	command = args.command[1:] if args.command[:1] == ["--"] else args.command
	cores = [int(c) for c in args.cores.split(",")]
	with tempfile.NamedTemporaryFile("r") as out, tempfile.NamedTemporaryFile("r") as err:
		# Docker already isolates the run, so BenchExec's own container mode is not needed.
		result = RunExecutor(use_namespaces=False).execute_run(command, out.name, error_filename=err.name,
			hardtimelimit=args.timelimit, cores=cores, memlimit=args.memlimit, write_header=False)
		sys.stdout.write(out.read())
		sys.stderr.write(err.read())
	measured = {"cputime": round(result.get("cputime", 0.0), 3), "walltime": round(result.get("walltime", 0.0), 3),
		"memory": result.get("memory"), "cores": cores}
	if "terminationreason" in result:
		measured["terminationreason"] = result["terminationreason"]
	print("\nMEASURED " + json.dumps(measured), flush=True)
	code = result.get("exitcode")
	return code.value if code is not None and code.value is not None else 1


if __name__ == "__main__":
	sys.exit(main())
