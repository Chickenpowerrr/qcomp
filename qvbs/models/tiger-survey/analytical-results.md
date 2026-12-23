# Analytical results of `tiger-survey`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## manage-always

- `survival`: `tiger-survey.1-10`, `tiger-survey.1-100`

K=1. The subpopulation exists at the start, extinction is final, and it survives a year with probability 0.942 under manage and 0.9 under nothing or survey, whatever happened before. So every strategy survives H years with probability at most 0.942^H, attained by managing every year; reveal shows whether it still exists.

Formula: (1-PM)^H

Check: own value iteration of the file with visible states: 1-10 equal

## manage-then-survey

- `lastseen`: `tiger-survey.1-10`, `tiger-survey.1-100`

K=1. seen1 is true at t=H iff the subpopulation survives all H years and is seen in the last one. The first H-1 years only matter through survival, at most 0.942^(H-1) (always manage); in the last year survival and sighting have probability 0.9*0.78=0.702 (survey), 0.942*0.01 (manage) or 0.9*0.01 (nothing).

Formula: (1-PM)^(H-1) (1-PN) DS

Check: own value iteration of the file with visible states: 1-10 equal

## last-sighting

- `loss`: `tiger-survey.1-10`, `tiger-survey.1-100`

K=1. The yearly cost is charged for the state before the transition: 175134 if extinct, plus 18744 (manage) or 10870 (survey). A sighting proves that the subpopulation exists at that moment, so the problem starts anew: U(k)= minimal loss with k years to go just after a sighting; the answer is U(H), as it exists at t=0. Without a sighting the unnormalised belief (a,d) (exists / extinct, joint with 'not seen') changes to (a(1-P)(1-D), d+aP), P and D being the extinction and detection probability of the action; not being seen gives no other information. The minimal loss W_k(a,d) is therefore a minimum of linear functions x a + y d, with W_0=0 and the recursion below; only the lower envelope over d/a>=0 is kept, in exact fractions. U(k)=W_k(1,0).

Formula: W_k(a,d) = min over actions of V d + c(a+d) + a(1-P)D U(k-1) + W_(k-1)(a(1-P)(1-D), d+aP), U(k)=W_k(1,0)

Check: the same quantity for H=1,3,6,10 by trying all 3^H action strings between sightings: equal; belief expansion of the model file for H=6: 213724.244, equal
