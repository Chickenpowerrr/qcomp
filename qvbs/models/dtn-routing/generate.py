#!/usr/bin/env python3
"""Write dtn-routing.<PLAN>.prism: multiple-copy routing over an uncertain contact plan (one file per plan)."""
from pathlib import Path
from random import Random

KMAX = 4  # largest number of copies (as in the evaluation of the paper)
HOPS = 2  # longest path within one slot (our assumption; the paper has no limit, its example needs 2)

# paper Fig. 2: per slot the contacts (from, to, failure probability); None = the common probability PF
EXAMPLE = (["S", "A", "B", "C", "E", "D"], [
	[("S", "A", None), ("A", "B", None), ("S", "B", 0.8), ("S", "C", None)],
	[("B", "D", None), ("C", "D", 0.75)],
	[("C", "E", None), ("E", "D", None)]], "Fig. 2 of the paper")


def random_plan(n, slots, density, seed):
	"""Our rule: per slot a random order of the nodes; each pair has a contact with probability density, from the
	earlier to the later node, so that no slot has a cycle. No contacts to the source or from the destination."""
	rng = Random(seed)
	names = ["S"] + [f"N{i}" for i in range(1, n - 1)] + ["D"]
	plan = []
	for _ in range(slots):
		rank = {x: rng.random() for x in names}
		order = sorted(names, key=rank.get)
		slot = []
		for i, u in enumerate(order):
			for v in order[i + 1:]:
				if rng.random() < density and u != "D" and v != "S":
					slot.append((u, v, None))
		plan.append(slot)
	return names, plan, (f"random plan, our choice: {n} nodes, {slots} slots, contact density {density} per pair and slot, "
		f"seed {seed} (see generate.py)")


PLANS = {
	"example": EXAMPLE,
	"r6": random_plan(6, 8, 0.2, 1),
	"r8": random_plan(8, 10, 0.2, 1),
	"r10": random_plan(10, 10, 0.2, 1),
	"r12": random_plan(12, 12, 0.2, 1),
}


def paths(slot):
	"""All paths of at most HOPS contacts of a slot, as lists of contact indices. Contacts are sorted topologically."""
	found = [[i] for i in range(len(slot))]
	for p in found:
		if len(p) < HOPS:
			found += [p + [j] for j in range(len(slot)) if slot[j][0] == slot[p[-1]][1]]
	return sorted(found)


def model(key):
	names, plan, origin = PLANS[key]
	width = max(len(paths(s)) for s in plan)
	cmds, sent, first, step = [], [], [], 0
	# the run can only have ended at the first step of a slot; the other commands need no guard for this
	live = lambda st: " & !delivered" if st in first else ""
	for t, slot in enumerate(plan):
		ps = paths(slot)
		first.append(step)
		cmds.append(f"\n\t// slot {t}: " + (", ".join(f"{u}->{v}" + (f" ({p})" if p else "") for u, v, p in slot) or "no contact"))
		if not slot:
			cmds.append(f"\t[idle] st={step}{live(step)} -> (st'={step + 1});")
			step += 1
		for j, p in enumerate(ps, 1):
			src = slot[p[0]][0]
			cmds.append(f"\t// copies from {src} over " + "->".join([src] + [slot[i][1] for i in p]))
			cmds.append(f"\t[send0] st={step}{live(step)} -> (st'={step + 1});")
			for k in range(1, KMAX + 1):
				cmds.append(f"\t[send{k}] st={step}{live(step)} & c{src}>={k} -> (c{src}'=c{src}-{k}) & (q{j}'={k}) & (st'={step + 1});")
			step += 1
		for i, (u, v, pf) in enumerate(slot):
			users = [j for j, p in enumerate(ps, 1) if i in p]
			last = [j for j, p in enumerate(ps, 1) if p[-1] == i]
			load = "+".join(f"q{j}" for j in users)
			f = pf or "PF"
			drop = f"(c{u}'=c{u}+{load}) & " + " & ".join(f"(q{j}'=0)" for j in users)
			good = f"(c{v}'=c{v}+{'+'.join(f'q{j}' for j in last)}) & " + " & ".join(f"(q{j}'=0)" for j in last)
			cmds.append(f"\t// contact {u}->{v}: on failure its copies stay in {u}, on success those with target {v} arrive")
			cmds.append(f"\t[contact] st={step} & {load}=0 -> (st'={step + 1});")
			cmds.append(f"\t[contact] st={step} & {load}>0 -> {f} : {drop} & (st'={step + 1})\n"
				f"\t\t+ 1-{f} : {good} & (st'={step + 1});")
			sent.append(f"\tst={step} : {load};")
			step += 1
	nl = "\n"
	bounds = " | ".join(f"st={s}" for s in first[1:]) + " | st>=LAST"
	return f"""// Routing copies of a message in a delay-tolerant network with an uncertain contact plan (MDP)
//
// Nodes store messages and forward them when they have contact. The contact plan says in which time slot which node can
// send to which other node, but every contact fails with a known probability. The source S has K copies of a message
// for D. In every slot it is decided how many copies travel over which path of contacts of this slot; then the contacts
// take place or fail, all copies on the same contact together. A copy whose next contact fails stays in the node it has
// reached and can be sent again in the next slot (transmission takes no time, failures are detected after one slot).
// This is the model RUCoP of F. D. Raverta, J. A. Fraire, P. G. Madoery, R. A. Demasi, J. M. Finochietto and
// P. R. D'Argenio, "Routing in Delay-Tolerant Networks under uncertain contact plans", Ad Hoc Networks 123:102663,
// 2021, doi:10.1016/j.adhoc.2021.102663, arXiv:2108.07092, Sect. 3.2.
// Contact plan "{key}": {origin}.
// The joint decision of a slot is split into one step per path, followed by one step per contact; no outcome is known
// before all decisions of the slot are made. Paths have at most {HOPS} contacts per slot (our assumption). The run ends
// after the slot in which a copy reaches D (all contacts of that slot still take place) or after the last slot.
// Decisions may depend on the positions of all copies, which real nodes cannot know (the global view of RUCoP; the
// paper treats local knowledge separately in Sect. 3.3), so the values are bounds for real networks.
//
// Written for the Quantitative Verification Benchmark Set by Claude Opus 5.6, from the descriptions
// in the publications above; no code of other models was used. Generated by generate.py.

mdp

const int K; // number of copies, at most {KMAX} (paper: 1 to 4)
const double PF; // failure probability of all contacts without a number in brackets (paper: 0.5 in Fig. 2, 0.1 to 0.9 in Sect. 4)
const int LOSS = 20; // cost of losing the message, in transmissions (our assumption)
const int LAST = {step}; // step after the last slot

formula delivered = cD>0 & ({bounds}); // a copy has reached D, seen at the end of the slot

module network
	st : [0..LAST+1] init 0; // step in the plan: decisions and contacts of all slots, numbered consecutively
{nl.join(f"	c{x} : [0..K] init {'K' if x == 'S' else 0}; // copies stored in node {x}" for x in names)}
{nl.join(f"	q{j} : [0..K] init 0; // copies on their way over path {j} of the current slot" for j in range(1, width + 1))}
{nl.join(cmds)}

	// the plan is over and the message is lost
	[lost] st=LAST & !delivered -> (st'=LAST+1);
	[done] st=LAST+1 | delivered -> true;
endmodule

label "delivered" = delivered;
label "over" = delivered | st=LAST+1;

// number of transmissions (attempts, one per copy and contact; copies behind a failed contact are not sent)
rewards "transmissions"
{nl.join(sent)}
endrewards

// transmissions plus the cost of a lost message
rewards "cost"
{nl.join(sent)}
	st=LAST & !delivered : LOSS;
endrewards

// slots started before the delivery or the end of the plan
rewards "slots"
	{" | ".join(f"st={s}" for s in first)} : 1;
endrewards
"""


if __name__ == "__main__":
	for key in PLANS:
		Path(__file__).with_name(f"dtn-routing.{key}.prism").write_text(model(key))
