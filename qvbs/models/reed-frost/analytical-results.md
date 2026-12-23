# Analytical results of `reed-frost`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## final-size

- `major_outbreak`: `reed-frost.10-0-0.7-4.2`, `reed-frost.20-0-0.55-5.4`
- `final_size`: `reed-frost.10-0-0.7-4.2`, `reed-frost.20-0-0.55-5.4`

Model: the cases of a generation act one after the other and each meets every still susceptible individual once, infecting them with probability p=R0/N independently (l.39-41); [generation] turns the new cases into the next generation (l.43), [finish] ends when there are none (l.45). So from i cases and s susceptibles the number of new cases is Binomial(s,1-Q^i), Q=1-p: the Reed-Frost chain with one initial case and n=N-1-V susceptible individuals. The number J of further cases satisfies the classical triangular equations: for every m=0..n, sum_{k=0..m} C(n-k,m-k) P(J=k) Q^(-(1+k)(n-m)) = C(n,m) (count the m-subsets A of the susceptibles that contain all cases: P(J=k with given case set K subset of A) differs between the outbreak in A alone and in the whole population by the factor Q^((1+k)(n-m)), as none of the 1+k cases infects the n-m others). Solving for P(J=m) gives a polynomial in Q with integer coefficients. The total size is 1+J, the reward N-V-s at [finish] is 1+J (l.58) and 'major' means 4(1+J)>=N-V (l.62). Expanded in R0 with exact integer arithmetic (one polynomial over a power of N); it was checked that the probabilities sum to 1 identically.

Formula: final_size = 1 + sum_m m P(J=m), major_outbreak = sum_{4(1+m)>=N-V} P(J=m); P(J=m) = Q^((1+m)(n-m)) [ C(n,m) - sum_{k<m} C(n-k,m-k) P(J=k) Q^(-(1+k)(n-m)) ], Q = 1-R0/N, n = N-1-V

Check: independent value iteration of the model file for N=10, V=0 and N=8, V=2 at R0=1.5 (probability, size and number of generations), equal

References:

- T. Britton, Basic stochastic transmission models and their inference, https://doi.org/10.1201/9781315222912-7
- C. Lefevre, P. Picard, A non-standard family of polynomials and the final size distribution of Reed-Frost epidemic processes, Adv. Appl. Probab. 22 (1990) 25-48, https://doi.org/10.2307/1427596

## monotone

- `contained`: `reed-frost.10-0-0.7-4.2`, `reed-frost.20-0-0.55-5.4`, `reed-frost.40-10-0.35-6.5`, `reed-frost.40-0-0.5-6.9`, `reed-frost.70-0-0.55-8.6`, `reed-frost.100-0-0.5-9`

Model: the cases of a generation act one after the other and each meets every still susceptible individual once, infecting them with probability p=R0/N independently (l.39-41); [generation] turns the new cases into the next generation (l.43), [finish] ends when there are none (l.45). So from i cases and s susceptibles the number of new cases is Binomial(s,1-Q^i), Q=1-p: the Reed-Frost chain with one initial case and n=N-1-V susceptible individuals. The number J of further cases satisfies the classical triangular equations: for every m=0..n, sum_{k=0..m} C(n-k,m-k) P(J=k) Q^(-(1+k)(n-m)) = C(n,m) (count the m-subsets A of the susceptibles that contain all cases: P(J=k with given case set K subset of A) differs between the outbreak in A alone and in the whole population by the factor Q^((1+k)(n-m)), as none of the 1+k cases infects the n-m others). Solving for P(J=m) gives a polynomial in Q with integer coefficients. The total size is 1+J, the reward N-V-s at [finish] is 1+J (l.58) and 'major' means 4(1+J)>=N-V (l.62). Monotonicity: decide for each pair of individuals with a uniform variable U whether a contact transmits (U<p). With a larger p the set of finally infected individuals (the component of the first case) can only grow, so P(major) is non-decreasing in R0 and its maximum over [0.5,1.5] is attained at R0=1.5. That value is computed exactly (rational arithmetic) and compared with Bmajor.

Formula: contained iff sum_{4(1+m)>=N-V} P(J=m) at R0=3/2 <= Bmajor; P(J=m) = Q^((1+m)(n-m)) [ C(n,m) - sum_{k<m} C(n-k,m-k) P(J=k) Q^(-(1+k)(n-m)) ], Q = 1-R0/N, n = N-1-V

Check: independent value iteration of the model file for N=10, V=0 and N=8, V=2 at R0=1.5 (probability, size and number of generations), equal

References:

- T. Britton, Basic stochastic transmission models and their inference, https://doi.org/10.1201/9781315222912-7
- C. Lefevre, P. Picard, A non-standard family of polynomials and the final size distribution of Reed-Frost epidemic processes, Adv. Appl. Probab. 22 (1990) 25-48, https://doi.org/10.2307/1427596

## generations-true-10

- `short_outbreak`: `reed-frost.10-0-0.7-4.2`

Model: the cases of a generation act one after the other and each meets every still susceptible individual once, infecting them with probability p=R0/N independently (l.39-41); [generation] turns the new cases into the next generation (l.43), [finish] ends when there are none (l.45). So from i cases and s susceptibles the number of new cases is Binomial(s,1-Q^i), Q=1-p: the Reed-Frost chain with one initial case and n=N-1-V susceptible individuals. The reward 'generations' is 1 for every [generation] and for [finish], so it counts the generations with cases. First-step analysis: T(i,s) = 1 + sum_{j=1..s} C(s,j)(1-Q^i)^j Q^(i(s-j)) T(j,s-j), the property is about T(1,n). To cover the whole region: the number G of generations is a function of independent Bernoulli(p) variables, one per pair of the 10 unvaccinated individuals (a pair has at most one contact between an infectious and a susceptible member; G is 1 + the eccentricity of the first case in its component of the random graph). So f(p)=E G is a polynomial with f''(p)=sum over ordered pairs of different edges e,e' of E[G(11)-G(10)-G(01)+G(00)], and 1<=G<=10 gives |f''| <= M(M-1)*2*9 with M=45 edges. On a grid of 34 equal intervals of width h for p in [1.5/10, 3/10] the largest value is 4.089388; between grid points f exceeds the larger end point by at most h^2 sup|f''|/8, so f <= 4.176099 < Bgen = 4.2 on the whole region.

Formula: T(i,s) = 1 + sum_{j=1..s} C(s,j)(1-Q^i)^j Q^(i(s-j)) T(j,s-j), Q=1-R0/N

Check: independent value iteration of the model file for N=10, V=0 and N=8, V=2 at R0=1.5 (probability, size and number of generations), equal

References:

- T. Britton, Basic stochastic transmission models and their inference, https://doi.org/10.1201/9781315222912-7

## generations-false-20

- `short_outbreak`: `reed-frost.20-0-0.55-5.4`

Model: the cases of a generation act one after the other and each meets every still susceptible individual once, infecting them with probability p=R0/N independently (l.39-41); [generation] turns the new cases into the next generation (l.43), [finish] ends when there are none (l.45). So from i cases and s susceptibles the number of new cases is Binomial(s,1-Q^i), Q=1-p: the Reed-Frost chain with one initial case and n=N-1-V susceptible individuals. The reward 'generations' is 1 for every [generation] and for [finish], so it counts the generations with cases. First-step analysis: T(i,s) = 1 + sum_{j=1..s} C(s,j)(1-Q^i)^j Q^(i(s-j)) T(j,s-j), the property is about T(1,n). At R0=2.4 (inside the region) the recursion gives T(1,19) = 5.457836 > Bgen = 5.4 (evaluated in exact rational arithmetic), so the bound does not hold for all R0 in [1.5,3].

Formula: T(i,s) = 1 + sum_{j=1..s} C(s,j)(1-Q^i)^j Q^(i(s-j)) T(j,s-j), Q=1-R0/N

Check: independent value iteration of the model file for N=10, V=0 and N=8, V=2 at R0=1.5 (probability, size and number of generations), equal

References:

- T. Britton, Basic stochastic transmission models and their inference, https://doi.org/10.1201/9781315222912-7

## generations-true-40

- `short_outbreak`: `reed-frost.40-10-0.35-6.5`

Model: the cases of a generation act one after the other and each meets every still susceptible individual once, infecting them with probability p=R0/N independently (l.39-41); [generation] turns the new cases into the next generation (l.43), [finish] ends when there are none (l.45). So from i cases and s susceptibles the number of new cases is Binomial(s,1-Q^i), Q=1-p: the Reed-Frost chain with one initial case and n=N-1-V susceptible individuals. The reward 'generations' is 1 for every [generation] and for [finish], so it counts the generations with cases. First-step analysis: T(i,s) = 1 + sum_{j=1..s} C(s,j)(1-Q^i)^j Q^(i(s-j)) T(j,s-j), the property is about T(1,n). To cover the whole region: the number G of generations is a function of independent Bernoulli(p) variables, one per pair of the 30 unvaccinated individuals (a pair has at most one contact between an infectious and a susceptible member; G is 1 + the eccentricity of the first case in its component of the random graph). So f(p)=E G is a polynomial with f''(p)=sum over ordered pairs of different edges e,e' of E[G(11)-G(10)-G(01)+G(00)], and 1<=G<=30 gives |f''| <= M(M-1)*2*29 with M=435 edges. On a grid of 129 equal intervals of width h for p in [1.5/40, 3/40] the largest value is 6.354257; between grid points f exceeds the larger end point by at most h^2 sup|f''|/8, so f <= 6.469922 < Bgen = 6.5 on the whole region.

Formula: T(i,s) = 1 + sum_{j=1..s} C(s,j)(1-Q^i)^j Q^(i(s-j)) T(j,s-j), Q=1-R0/N

Check: independent value iteration of the model file for N=10, V=0 and N=8, V=2 at R0=1.5 (probability, size and number of generations), equal

References:

- T. Britton, Basic stochastic transmission models and their inference, https://doi.org/10.1201/9781315222912-7

## generations-false-40

- `short_outbreak`: `reed-frost.40-0-0.5-6.9`

Model: the cases of a generation act one after the other and each meets every still susceptible individual once, infecting them with probability p=R0/N independently (l.39-41); [generation] turns the new cases into the next generation (l.43), [finish] ends when there are none (l.45). So from i cases and s susceptibles the number of new cases is Binomial(s,1-Q^i), Q=1-p: the Reed-Frost chain with one initial case and n=N-1-V susceptible individuals. The reward 'generations' is 1 for every [generation] and for [finish], so it counts the generations with cases. First-step analysis: T(i,s) = 1 + sum_{j=1..s} C(s,j)(1-Q^i)^j Q^(i(s-j)) T(j,s-j), the property is about T(1,n). At R0=2.15 (inside the region) the recursion gives T(1,39) = 7.027517 > Bgen = 6.9 (double precision; the margin is far larger than any rounding error of this sum of positive terms), so the bound does not hold for all R0 in [1.5,3].

Formula: T(i,s) = 1 + sum_{j=1..s} C(s,j)(1-Q^i)^j Q^(i(s-j)) T(j,s-j), Q=1-R0/N

Check: independent value iteration of the model file for N=10, V=0 and N=8, V=2 at R0=1.5 (probability, size and number of generations), equal

References:

- T. Britton, Basic stochastic transmission models and their inference, https://doi.org/10.1201/9781315222912-7

## generations-true-70

- `short_outbreak`: `reed-frost.70-0-0.55-8.6`

Model: the cases of a generation act one after the other and each meets every still susceptible individual once, infecting them with probability p=R0/N independently (l.39-41); [generation] turns the new cases into the next generation (l.43), [finish] ends when there are none (l.45). So from i cases and s susceptibles the number of new cases is Binomial(s,1-Q^i), Q=1-p: the Reed-Frost chain with one initial case and n=N-1-V susceptible individuals. The reward 'generations' is 1 for every [generation] and for [finish], so it counts the generations with cases. First-step analysis: T(i,s) = 1 + sum_{j=1..s} C(s,j)(1-Q^i)^j Q^(i(s-j)) T(j,s-j), the property is about T(1,n). To cover the whole region: the number G of generations is a function of independent Bernoulli(p) variables, one per pair of the 70 unvaccinated individuals (a pair has at most one contact between an infectious and a susceptible member; G is 1 + the eccentricity of the first case in its component of the random graph). So f(p)=E G is a polynomial with f''(p)=sum over ordered pairs of different edges e,e' of E[G(11)-G(10)-G(01)+G(00)], and 1<=G<=70 gives |f''| <= M(M-1)*2*69 with M=2415 edges. On a grid of 555 equal intervals of width h for p in [1.5/70, 3/70] the largest value is 8.412340; between grid points f exceeds the larger end point by at most h^2 sup|f''|/8, so f <= 8.562255 < Bgen = 8.6 on the whole region.

Formula: T(i,s) = 1 + sum_{j=1..s} C(s,j)(1-Q^i)^j Q^(i(s-j)) T(j,s-j), Q=1-R0/N

Check: independent value iteration of the model file for N=10, V=0 and N=8, V=2 at R0=1.5 (probability, size and number of generations), equal

References:

- T. Britton, Basic stochastic transmission models and their inference, https://doi.org/10.1201/9781315222912-7

## generations-false-100

- `short_outbreak`: `reed-frost.100-0-0.5-9`

Model: the cases of a generation act one after the other and each meets every still susceptible individual once, infecting them with probability p=R0/N independently (l.39-41); [generation] turns the new cases into the next generation (l.43), [finish] ends when there are none (l.45). So from i cases and s susceptibles the number of new cases is Binomial(s,1-Q^i), Q=1-p: the Reed-Frost chain with one initial case and n=N-1-V susceptible individuals. The reward 'generations' is 1 for every [generation] and for [finish], so it counts the generations with cases. First-step analysis: T(i,s) = 1 + sum_{j=1..s} C(s,j)(1-Q^i)^j Q^(i(s-j)) T(j,s-j), the property is about T(1,n). At R0=1.9 (inside the region) the recursion gives T(1,99) = 9.335401 > Bgen = 9 (double precision; the margin is far larger than any rounding error of this sum of positive terms), so the bound does not hold for all R0 in [1.5,3].

Formula: T(i,s) = 1 + sum_{j=1..s} C(s,j)(1-Q^i)^j Q^(i(s-j)) T(j,s-j), Q=1-R0/N

Check: independent value iteration of the model file for N=10, V=0 and N=8, V=2 at R0=1.5 (probability, size and number of generations), equal

References:

- T. Britton, Basic stochastic transmission models and their inference, https://doi.org/10.1201/9781315222912-7
