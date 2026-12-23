# Analytical results of `bold-play`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## timid-min

- `win_min`: `bold-play.30-9-14`, `bold-play.100-30-49`, `bold-play.300-90-149`, `bold-play.1000-300-499`, `bold-play.1000-1000-499`, `bold-play.3000-900-1499`, `bold-play.10000-3000-4999`, `bold-play.30000-9000-24999`

Model: one round from fortune f (0<f<GOAL) consists of [choose] (l.33, b'=1), any number of [raise] (l.34) and [bet] (l.35), so the gambler picks an integer stake b with 1 <= b <= min(f, GOAL-f, LIMIT) and moves to f+b with probability p=PWIN=18/38=9/19 and to f-b with q=10/19. Every strategy must bet after at most GOAL auxiliary steps (raise is bounded and nothing else is enabled), and from any fortune at most GOAL successive losses end the game, so f=0 or f=GOAL is reached with probability 1 under every strategy. Let r=q/p=10/9 and V(f)=(r^f-1)/(r^GOAL-1); V(0)=0, V(GOAL)=1. For a stake b, E[r^(f+X)] = r^f (p r^b + q r^-b). The function g(b)=p r^b+q r^-b is convex in b with g(0)=1 and g(1)=q+p=1, hence g(b)>=1 for every b>=1, with equality for b=1. So V(f) <= p V(f+b)+q V(f-b) for each allowed stake: V(fortune) is a bounded submartingale under every strategy, and by optional stopping P(reach GOAL) >= V(START). Staking one unit always gives equality, so the minimum is V(START) (gambler's ruin).

Formula: win_min = ((10/9)^START - 1)/((10/9)^GOAL - 1)

Check: independent value iteration of the model file (GOAL=10, LIMIT=3, START=4): 0.2806026564, equal to the formula

References:

- Classical gambler's ruin; L.E. Dubins, L.J. Savage, How to Gamble If You Must, McGraw-Hill 1965

## timid-bets

- `bets`: `bold-play.30-9-14`, `bold-play.100-30-49`, `bold-play.300-90-149`, `bold-play.1000-300-499`, `bold-play.1000-1000-499`, `bold-play.3000-900-1499`, `bold-play.10000-3000-4999`, `bold-play.30000-9000-24999`

Model: one round from fortune f (0<f<GOAL) consists of [choose] (l.33, b'=1), any number of [raise] (l.34) and [bet] (l.35), so the gambler picks an integer stake b with 1 <= b <= min(f, GOAL-f, LIMIT) and moves to f+b with probability p=PWIN=18/38=9/19 and to f-b with q=10/19. Every strategy must bet after at most GOAL auxiliary steps (raise is bounded and nothing else is enabled), and from any fortune at most GOAL successive losses end the game, so f=0 or f=GOAL is reached with probability 1 under every strategy. Let c=1/(q-p)=19 and T(f)=c f - c GOAL V(f) with V(f)=(r^f-1)/(r^GOAL-1), r=10/9; T(0)=T(GOAL)=0. A bet of b units changes the fortune by -b(q-p) on average, and V is a submartingale (E V(f') >= V(f), equality for b=1, because p r^b + q r^-b >= 1 by convexity in b with value 1 at b=0 and b=1). So 1 + E T(f') <= 1 + T(f) - b <= T(f) for every b>=1, with equality for b=1. By optional stopping (T bounded, the game ends a.s. with geometric tails) the expected number of bets is at most T(START) for every strategy and equal to it for always staking one unit. The reward counts 1 per [bet] (l.38-40), nothing for choose/raise.

Formula: bets = 19 START - 19 GOAL ((10/9)^START - 1)/((10/9)^GOAL - 1)

Check: independent value iteration of the model file (GOAL=10, LIMIT=3, START=4): 22.6854952777, equal to the formula

References:

- S.M. Ross, Dynamic programming and gambling models, Adv. Appl. Probab. 6 (1974) 593-606

## bold-limit-9

- `win`: `bold-play.30-9-14`

Model: one round from fortune f (0<f<GOAL) consists of [choose] (l.33, b'=1), any number of [raise] (l.34) and [bet] (l.35), so the gambler picks an integer stake b with 1 <= b <= min(f, GOAL-f, LIMIT) and moves to f+b with probability p=PWIN=18/38=9/19 and to f-b with q=10/19. Every strategy must bet after at most GOAL auxiliary steps (raise is bounded and nothing else is enabled), and from any fortune at most GOAL successive losses end the game, so f=0 or f=GOAL is reached with probability 1 under every strategy. Take the bold strategy with house limit, stake s(f)=min(f,30-f,9), and let U(f) be its probability of reaching 30: the solution of the 29 linear equations U(f)=p U(f+s(f))+q U(f-s(f)), U(0)=0, U(30)=1, solved in exact rational arithmetic. By the verification argument of Dubins and Savage a strategy is optimal iff its value function is excessive: U(f) >= p U(f+b)+q U(f-b) for all 1<=f<=29 and all allowed stakes b<=min(f,30-f,9). The script checks all these inequalities exactly (rational numbers, no rounding); they hold. So U(fortune) is a supermartingale under every strategy, no strategy does better than U(14), and bold play attains it. (GOAL is not a multiple of LIMIT, so Wilkins's theorem does not apply and the check is needed; in the larger instances bold play fails it.)

Formula: win = U(14), U the value of bold play with stake min(f, 30-f, 9)

Check: independent value iteration of the model file (30-9-14): 0.4173392745, equal

References:

- https://doi.org/10.1090/s0002-9939-1972-0309574-5

## bold-no-limit

- `win`: `bold-play.1000-1000-499`

Model: one round from fortune f (0<f<GOAL) consists of [choose] (l.33, b'=1), any number of [raise] (l.34) and [bet] (l.35), so the gambler picks an integer stake b with 1 <= b <= min(f, GOAL-f, LIMIT) and moves to f+b with probability p=PWIN=18/38=9/19 and to f-b with q=10/19. Every strategy must bet after at most GOAL auxiliary steps (raise is bounded and nothing else is enabled), and from any fortune at most GOAL successive losses end the game, so f=0 or f=GOAL is reached with probability 1 under every strategy. Here LIMIT >= GOAL/2, so the limit never binds (every stake is at most min(f,GOAL-f) <= GOAL/2). Dubins and Savage: in a subfair red-and-black casino (p<=1/2) bold play, stake min(f, GOAL-f), maximises the probability of reaching the goal among all strategies with real stakes; its stakes are integers for integer fortunes, so it is available here and optimal among the integer strategies. Its value satisfies Q(f)=p Q(2f) for 2f<=GOAL and Q(f)=p+q Q(2f-GOAL) for 2f>=GOAL, Q(0)=0, Q(GOAL)=1. The fortune under bold play is deterministic until it ends, so the orbit of START under f -> 2f resp. 2f-GOAL is followed until it repeats and the resulting linear equation of the cycle is solved exactly.

Formula: win = Q(START), Q(f) = p Q(2f) if 2f <= GOAL, p + q Q(2f-GOAL) otherwise

Check: independent value iteration of the model file (GOAL=20, LIMIT=30, START=7): 0.3154154407, equal to the formula

References:

- https://doi.org/10.1073/pnas.46.12.1597
- L.E. Dubins, L.J. Savage, How to Gamble If You Must, McGraw-Hill 1965
