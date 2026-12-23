# Analytical results of `pig-dice-game`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## target-four

- `winFirst`: `pig-dice-game.4-2-0`
- `winClear`: `pig-dice-game.4-2-0`
- `turnsShort`: `pig-dice-game.4-2-0`
- `turnsLong`: `pig-dice-game.4-2-0`

TARGET=4, SIDES=2, HOLD=0. A roll is 1 (turn lost) or 2, each with probability 1/2 (the branches for SIDES>=3 have probability 0). Scores at the start of a turn are 0 or 2, so there are 8 such positions (player, s1, s2). A player with score 2 rolls once and wins with probability 1/2 (at total 2, wins holds and only hold is enabled). A player with score 0 must roll; after a 2 they either hold (score 2) or roll again, which wins with probability 1/2 and otherwise passes the turn with score 0. Every turn that starts with score 2 ends the game with probability 1/2 and every other turn has probability 1/2 of holding or probability 1/4 of winning, so the game ends almost surely under all strategies and the optimality equations have a unique solution. The four choices (player 1 and 2 at score 0 with total 2, for each score of the opponent) are fixed by a pair of strategies for which the solution of the 8x8 linear system satisfies all optimality equations exactly (max for player 1 and min for player 2, or the reverse). Turns: the reward counts states with total=0, that is starts of turns, including the first. winClear: s2 never decreases, so once player 2 holds the value is 0. By hand, with W(own score, other's score) for the player to move: W(2,2)=2/3, W(2,0)=4/5, W(0,2)=2/5, W(0,0)=1/2(1-W(0,0))+1/2 max(1-W(0,2), 1-W(0,0)/2) = 4/7; winClear: C(2)=2/3, C(0)=C(0)/4+1/2 max(C(2)/2, 1/2+C(0)/4) = 2/5.

Formula: winFirst = 4/7, winClear = 2/5, turnsShort and turnsLong: the 8x8 system

Check: winFirst and winClear also solved on paper: equal

References:

- T. Neller, C. Presser, Optimal Play of the Dice Game Pig, The UMAP Journal 25 (2004)
