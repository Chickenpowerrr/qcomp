# Analytical results of `fast-dice-roller`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## uniform

- `p_first`: `fast-dice-roller.6-4`, `fast-dice-roller.216-9`, `fast-dice-roller.1296-11`, `fast-dice-roller.7776-14`, `fast-dice-roller.46656-18`, `fast-dice-roller.279936-20`, `fast-dice-roller.1000000-22`

Invariant (induction over the flips, l.32-34): after k flips the process is still running with probability v_k/2^k, and then the range is v=v_k (deterministic) and c is uniform on {0,..,v_k-1}, with v_k = 2^k mod N. Start: v_0=1, c=0 (N>=2). A flip maps (v,c) to range 2v and the 2v equally likely values 2c, 2c+1, each with probability (1/2)(1/2^k)=1/2^(k+1). If 2v<N nothing stops and v_{k+1}=2v. If 2v>=N the N values below N are returned (v'=0, c'=value) and the 2v-N others continue with c'=value-N uniform on {0,..,2v-N-1}. As v<N, 2v or 2v-N equals 2v mod N. If 2v=N nothing continues. So each time the algorithm stops, every value 0..N-1 is returned with the same probability, and it stops with probability 1 because v_k/2^k < N/2^k -> 0. Hence the result is uniform; v=0 holds only after stopping, so F(v=0 & c=0) has probability 1/N.

Formula: p_first = 1/N

Check: independent value iteration of the model file for N=6 and N=216, equal

References:

- J. Lumbroso, Optimal discrete uniform generation from coin flips, and applications, arXiv:1304.1916, Thm. 1

## residues

- `flips`: `fast-dice-roller.6-4`, `fast-dice-roller.216-9`, `fast-dice-roller.1296-11`, `fast-dice-roller.7776-14`, `fast-dice-roller.46656-18`, `fast-dice-roller.279936-20`, `fast-dice-roller.1000000-22`
- `within`: `fast-dice-roller.6-4`, `fast-dice-roller.216-9`, `fast-dice-roller.1296-11`, `fast-dice-roller.7776-14`, `fast-dice-roller.46656-18`, `fast-dice-roller.279936-20`, `fast-dice-roller.1000000-22`

Invariant (induction over the flips, l.32-34): after k flips the process is still running with probability v_k/2^k, and then the range is v=v_k (deterministic) and c is uniform on {0,..,v_k-1}, with v_k = 2^k mod N. Start: v_0=1, c=0 (N>=2). A flip maps (v,c) to range 2v and the 2v equally likely values 2c, 2c+1, each with probability (1/2)(1/2^k)=1/2^(k+1). If 2v<N nothing stops and v_{k+1}=2v. If 2v>=N the N values below N are returned (v'=0, c'=value) and the 2v-N others continue with c'=value-N uniform on {0,..,2v-N-1}. As v<N, 2v or 2v-N equals 2v mod N. If 2v=N nothing continues. The number T of flips satisfies P(T>k) = v_k/2^k, so P(T<=STEPS) = 1-(2^STEPS mod N)/2^STEPS (each flip is one step of the DTMC, l.28-36), and the expected number of flips is E T = sum_{k>=0} P(T>k) = sum_{k>=0} (2^k mod N)/2^k. The residues 2^k mod N are eventually periodic, so the series is a finite sum plus a geometric series and is summed exactly in integer arithmetic.

Formula: flips = sum_{k>=0} (2^k mod N)/2^k; within = 1 - (2^STEPS mod N)/2^STEPS

Check: independent value iteration of the model file for N=6, STEPS=4 and N=216, STEPS=9, equal

References:

- J. Lumbroso, arXiv:1304.1916, Thm. 2
