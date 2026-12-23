# Analytical results of `prostate-surveillance`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## biopsy-always

- `timely`: `prostate-surveillance.1-25-25-0`
- `late`: `prostate-surveillance.1-25-25-0`
- `delay`: `prostate-surveillance.1-25-25-0`

CENTRE=1, BUDGET=YEARS=25, LIMIT=0: a biopsy is possible at every decision t=0..24, and none of the three properties charges for it. A biopsy has no influence on the progression; its only effect is that it ends the surveillance with probability s=0.7184 if the cancer is high-risk. Let J be the first decision at which the cancer is high-risk: P(J=0)=0.0583, P(J=j)=(1-0.0583)(1-0.0691)^(j-1)*0.0691. With LIMIT=0 the outcome is 'found in time' only if the biopsy at decision J itself finds it (risk=1), and 'too late' as soon as it is missed or deferred there (risk becomes 2=LIMIT+2, also at t=YEARS). As J is not observed (PSA only gives a hint) and does not depend on the decisions, P(found in time) <= s P(J<=24) and P(too late) >= (1-s) P(J<=24), with equality if a biopsy is taken every year. A cancer that becomes high-risk after the last decision counts for neither (outcome 4). Delay: every decision with high-risk cancer costs 1 (defer) or 1-s (biopsy), and a biopsy lowers the probability of being undetected later, so taking one every year is optimal; the k-th decision from J on is then reached undetected with probability (1-s)^(k-1) and costs 1-s.

Formula: timely = s P(J<=24); late = (1-s) P(J<=24); delay = sum_{j<25} P(J=j) sum_{k=1}^{25-j} (1-s)^k

Check: own value iteration of the file with visible states: all three equal
