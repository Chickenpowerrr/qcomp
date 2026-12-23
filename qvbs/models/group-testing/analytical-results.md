# Analytical results of `group-testing`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## sobel-groll

- `exp_tests`: `group-testing.8-20-0.05-8`, `group-testing.32-100-0.01-10`, `group-testing.32-1000-0.02-145`, `group-testing.64-3000-0.01-250`, `group-testing.64-10000-0.01-830`, `group-testing.64-100000-0.01-8200`

State: n untested samples, contaminated set of m samples known to contain a positive one (m=0: none); t=n+m unclassified samples; q=1-PREV. Pool k (l.38-45): with probability q^k all k are negative, otherwise m'=k (k=1: classified either way). Testing j of m contaminated ones (l.47-60): positive with probability (1-q^j)/(1-q^m), then m'=j and the others go back to the untested ones (j=1: that sample is classified as positive, m'=0); negative otherwise, then m'=m-j, and if m-j=1 the remaining sample is classified as positive without a test. A test never increases (t, m) lexicographically and always decreases it (positive: same t and smaller m, or t-1; negative: smaller t), so optimality equations are an explicit recursion. That the generated files for KCAP=8, 32, 64 contain exactly these commands for all k<=KCAP and 1<=j<m<=KCAP was checked textually by the script. Let F(t) be the minimal expected number of tests with t samples and no contaminated set and g(m,t)=(1-q^m) times the minimal expected number with m contaminated among t. With this normalisation (Sobel and Groll's procedure R1): F(0)=0, g(1,t)=(1-q)F(t-1), g(m,t)=1-q^m+min_{1<=j<m}[g(j,t)+q^j g(m-j,t-j)], F(t)=1+min( F(t-1), min_{2<=k<=min(t,KCAP)}[q^k F(t-k)+g(k,t)] ). exp_tests=F(N). For N<=3000 evaluated exactly in integers (all quantities are polynomials in q of degree <= t); for larger N in double precision (sums and products of positive numbers; agrees with the exact values to 1e-11 for N<=3000).

Formula: exp_tests = F(N)

Check: independent value iteration of the model file group-testing.8 with N=12, PREV=0.05, equal

References:

- M. Sobel, P.A. Groll, Group testing to eliminate efficiently all defectives in a binomial sample, Bell Syst. Tech. J. 38 (1959) 1179-1252, https://doi.org/10.1002/j.1538-7305.1959.tb03914.x

## sobel-groll-budget

- `budget`: `group-testing.8-20-0.05-8`, `group-testing.32-100-0.01-10`, `group-testing.32-1000-0.02-145`, `group-testing.64-3000-0.01-250`

State: n untested samples, contaminated set of m samples known to contain a positive one (m=0: none); t=n+m unclassified samples; q=1-PREV. Pool k (l.38-45): with probability q^k all k are negative, otherwise m'=k (k=1: classified either way). Testing j of m contaminated ones (l.47-60): positive with probability (1-q^j)/(1-q^m), then m'=j and the others go back to the untested ones (j=1: that sample is classified as positive, m'=0); negative otherwise, then m'=m-j, and if m-j=1 the remaining sample is classified as positive without a test. A test never increases (t, m) lexicographically and always decreases it (positive: same t and smaller m, or t-1; negative: smaller t), so optimality equations are an explicit recursion. That the generated files for KCAP=8, 32, 64 contain exactly these commands for all k<=KCAP and 1<=j<m<=KCAP was checked textually by the script. Let f_b(t) be the maximal probability to classify t samples with at most b more tests, no contaminated set, and g_b(m,t)=(1-q^m) times the same with m contaminated among t. Each test costs 1, so f_b(0)=1, f_0(t)=0 for t>0, g_b(1,t)=(1-q)f_b(t-1), g_0(m,t)=0 for m>=2, g_b(m,t)=max_{1<=j<m}[g_{b-1}(j,t)+q^j g_{b-1}(m-j,t-j)], f_b(t)=max( f_{b-1}(t-1), max_{2<=k<=min(t,KCAP)}[q^k f_{b-1}(t-k)+g_{b-1}(k,t)] ). budget=f_B(N) (at most B tests, inclusive). N=20 is exact; the other values are in double precision with only sums and products of non-negative numbers, at most about 3B operations deep, so the relative error is below 1e-12.

Formula: budget = f_B(N)

Check: independent evaluation of the model file group-testing.8 with N=12, PREV=0.05, B=5, equal

References:

- https://doi.org/10.1002/j.1538-7305.1959.tb03914.x
