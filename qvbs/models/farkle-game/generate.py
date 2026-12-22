#!/usr/bin/env python3
"""Writes farkle-game.<DICE>.prism: the dice game Farkle for two players with DICE dice (6 in the paper).

Usage: python3 generate.py DICE

Source: M. Busche, T. W. Neller. Optimal Play of the Farkle Dice Game. ACG 2017, LNCS 10664, 63-72 ("the paper").
The script only lists the outcomes of a roll: rolls that allow the same scorings (paper, Sect. 2: the set S_r) are merged
and their probabilities added. It does not solve anything.
Written for the Quantitative Verification Benchmark Set by Claude Opus 5.6, from the paper.
"""
import itertools
import os
import sys
from collections import Counter

# Combinations in Table 1 of the paper: (face, number of dice, points in units of 50)
COMBINATIONS = [(1, 1, 2), (5, 1, 1), (1, 3, 20), (2, 3, 4), (3, 3, 6), (4, 3, 8), (5, 3, 10), (6, 3, 12)]


def scorings(counts):
	"""All pairs (dice set aside, points) that can be formed from a roll with counts[face] dice of each face."""
	found = {(0, 0)}
	for face in range(1, 7):
		per_face = {(0, 0)}
		todo = [(0, 0)]
		while todo:
			n, pts = todo.pop()
			for f, k, v in COMBINATIONS:
				if f == face and n + k <= counts[face] and (n + k, pts + v) not in per_face:
					per_face.add((n + k, pts + v))
					todo.append((n + k, pts + v))
		found = {(a + n, b + p) for a, b in found for n, p in per_face}
	return tuple(sorted(found - {(0, 0)}))


def classes(n):
	"""Counter: set of scorings -> number of the 6^n rolls that allow exactly these scorings."""
	return Counter(scorings(Counter(r)) for r in itertools.product(range(1, 7), repeat=n))


def points(p):
	return "%d points" % (50 * p)


def take(dice_left, p):
	"""Update after setting aside dice worth p units: win at once if this reaches the goal (paper, equation 1)."""
	won = "score+total+%d>=GOAL" % p
	return "(winner'=%s?turn:0)&(total'=%s?0:total+%d)&(dice'=%s?DICE:%d)&(roll'=0)" % (won, won, p, won, dice_left)


def main(dice):
	by_n = {n: classes(n) for n in range(1, dice + 1)}
	ids = {}  # (n, scorings) -> number of the roll class, only for rolls with a choice
	for n in by_n:
		for s in sorted(by_n[n]):
			if len(s) > 1:
				ids[n, s] = len(ids) + 1
	out = ["""// The dice game Farkle for two players with %d dice (turn-based stochastic game); written by generate.py
// Source: M. Busche, T. W. Neller. Optimal Play of the Farkle Dice Game. ACG 2017, LNCS 10664, 63-72, 2017 ("the paper")
//
// A player rolls all dice, sets aside at least one scoring combination (paper, Table 1), and then either rolls the
// remaining dice or banks the turn total. A roll without any combination (a farkle) ends the turn without points. After
// setting aside all dice the player may roll all of them again (hot dice). The first player to reach the goal wins.
//
// Modelling decisions:
// - All points are multiples of 50, so the model counts in units of 50 points.
// - A player whose banked score plus turn total reaches the goal wins at once (paper, equation 1).
// - Rolls that allow the same scorings are one outcome. If only one scoring is possible, it is taken in the same step.
// - The paper plays with 6 dice to 10000 points; fewer dice and lower goals are our assumption, to get smaller games.
// Written for the Quantitative Verification Benchmark Set by Claude Opus 5.6, from the descriptions in the
// publications above; no code of other models was used.

smg

const int GOAL; // score needed to win, in units of 50 points (200 in the paper, that is 10000 points)
const int KOMI; // points of player 2 at the start, in units of 50 (0 in the rules; 4 is the fairest value for GOAL=200, paper Sect. 3)
const int DICE = %d; // number of dice (6 in the paper)

player p1
	[roll1], [take1], [bank1]
endplayer

player p2
	[roll2], [take2], [bank2], [over]
endplayer

formula score = turn=1 ? s1 : s2; // banked score of the player whose turn it is

module game
	turn : [1..2] init 1; // whose turn it is; player 1 starts
	s1 : [0..GOAL-1] init 0; // banked score of player 1
	s2 : [0..GOAL-1] init KOMI; // banked score of player 2
	total : [0..GOAL-1] init 0; // turn total; 0 exactly before the first roll of a turn
	dice : [1..DICE] init DICE; // dice that can be rolled next; not used while roll>0
	roll : [0..%d] init 0; // 0: roll or bank; otherwise the class of the roll, the player must choose a scoring
	winner : [0..2] init 0; // 0: game not finished
""" % (dice, dice, len(ids))]
	for pl in (1, 2):
		out.append("\t// ---- Player %d: roll the dice (compulsory at the start of a turn)" % pl)
		for n in by_n:
			alts = []
			direct = Counter()
			for s, c in by_n[n].items():
				if len(s) == 1:
					(k, p), = s
					direct[k, p] += c
			if () in by_n[n]:
				alts.append("%d/%d : (turn'=%d)&(total'=0)&(dice'=DICE)" % (by_n[n][()], 6**n, 3 - pl))
			for (k, p), c in sorted(direct.items()):
				alts.append("%d/%d : %s" % (c, 6**n, take(n - k or dice, p)))
			for s in sorted(by_n[n]):
				if len(s) > 1:
					alts.append("%d/%d : (roll'=%d)&(dice'=DICE)" % (by_n[n][s], 6**n, ids[n, s]))
			out.append("\t[roll%d] winner=0 & turn=%d & roll=0 & dice=%d ->\n\t\t  %s;" % (pl, pl, n, "\n\t\t+ ".join(alts)))
		out.append("\n\t// Player %d: bank the turn total" % pl)
		out.append("\t[bank%d] winner=0 & turn=%d & roll=0 & total>0 -> (s%d'=s%d+total)&(turn'=%d)&(total'=0)&(dice'=DICE);\n" % (pl, pl, pl, pl, 3 - pl))
		out.append("\t// Player %d: choose what to set aside" % pl)
		for (n, s), i in ids.items():
			for k, p in s:
				out.append("\t[take%d] turn=%d & roll=%d -> %s; // %d of %d dice, %s" % (pl, pl, i, take(n - k or dice, p), k, n, points(p)))
		out.append("")
	out.append("""	[over] winner>0 -> true;
endmodule

// Number of turns of both players together: every turn has exactly one state before its first roll
rewards "turns"
	winner=0 & total=0 & roll=0 & dice=DICE : 1;
endrewards

label "p1_wins" = winner=1;
label "p2_shutout" = winner=2 & s1=0;
label "finished" = winner>0;
""")
	name = os.path.join(os.path.dirname(os.path.abspath(__file__)), "farkle-game.%d.prism" % dice)
	with open(name, "w", encoding="utf-8") as f:
		f.write("\n".join(out))
	print("%s: %d roll classes with a choice" % (name, len(ids)))


if __name__ == "__main__":
	main(int(sys.argv[1]))
