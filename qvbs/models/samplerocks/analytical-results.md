# Analytical results of `samplerocks`

Derived from the model file by Claude Opus 5.6 on 2026-12-27.

- `cost`: `samplerocks.8`, `samplerocks.12`, `samplerocks.16`

Formula: N + N/2 + 2

Upper bound: walk from (0,0) via the rocks at (1,N/2) and (N/2,N/2) to the column x=N, which takes N + N/2 moves. Check each rock while standing on it, which costs 1 and is always right (`normdistr1` = 1), and take it only if it is good. The total cost is N + N/2 + 2 with probability 1.

Lower bound: the state of the belief is the position, whether each rock was taken, and the two probabilities that a rock is good. The optimal cost is concave in each of these probabilities, so value iteration from 0 on a grid of probabilities with linear interpolation gives a lower bound. With 61 points per probability it gives 14.00000000, 20.00000000 and 26.00000000 for N = 8, 12 and 16 (computed with floating-point numbers).

Published values: Tables 1 and 3 of https://arxiv.org/abs/2007.00102 give 14 and 20 as exact for N = 8 and 12. For N = 16 they give bounds between 25.9 and 26; the best lower bound in the log files (https://doi.org/10.5281/zenodo.3924577) is 25.9413.
