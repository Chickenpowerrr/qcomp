"""Writes gossip-shuffle.<N>.prism: the nondeterministic PRISM model of the shuffle protocol for N nodes.

The model for 3 nodes is Fig. 5.11 of R. Bakhshi, Gossiping Models, PhD thesis, VU Amsterdam, 2011. For more nodes, node 1
contacts each of the other nodes in the same way, and the other nodes are copies of node 1 by the same renaming.
"""
import os
import sys

HEAD = """// Nondeterministic PRISM model of the shuffle algorithm for {N} nodes.
//
// R. Bakhshi, Gossiping Models, PhD thesis, VU Amsterdam, 2011, Sect. 5.3 and Fig. 5.11 (which has the model for 3 nodes).
// Written by generate.py. Compared to the figure: "mdp" instead of the old keyword "nondeterministic", and
// parentheses around the update of the action done.
mdp

const int c = 100; // size of the cache of a node
const int s = 50; // number of items in an exchange
const int n = 500; // number of different items
const int N = {N}; // number of nodes
const int k; // number of rounds, for the properties

// Does node i have item d?
global n1 : bool init true;
{globals}

// p<after><before>: probability of an exchange, where the digits say if the initiator and the contacted node have item d
formula p0000 = 1;
formula p0101 = (c-s)/c;
formula p1001 = (s/c)*(n-c)/(n-s);
formula p1101 = (s/c)*(c-s)/(n-s);
formula p0110 = (s/c)*(n-c)/(n-s);
formula p1010 = (c-s)/c;
formula p1110 = (s/c)*(c-s)/(n-s);
formula p0111 = (s/c)*((c-s)/c)*((n-c)/(n-s));
formula p1011 = (s/c)*((c-s)/c)*((n-c)/(n-s));
formula p1111 = 1-2*(s/c)*((c-s)/c)*((n-c)/(n-s));

"""


def build(N):
    others = range(2, N + 1)
    out = HEAD.format(N=N, globals="\n".join(f"global n{i} : bool init false;" for i in others))
    rows = {"!n1": ["0000", "0101", "1001", "1101"], "n1": ["0110", "1010", "1110", "0111", "1011", "1111"]}
    out += "module node1\n\tsent1 : bool init false;\n"
    b = {"0": "false", "1": "true"}
    for guard, ps in rows.items():
        terms = [f"1/({N-1})*({'!' if p[3] == '0' else ''}n{j}?p{p}:0) : (n1'={b[p[0]]}) & (n{j}'={b[p[1]]}) & (sent1'=true)"
                 for j in others for p in ps]
        out += f"\t[] !sent1 & {guard} ->\n\t\t" + " +\n\t\t".join(terms) + ";\n"
    out += "\t[done] sent1 -> (sent1'=false);\nendmodule\n"
    for i in others:
        order = [i] + [j for j in range(1, N + 1) if j != i]
        ren = ", ".join(f"{v}{k}={v}{o}" for v in ("sent", "n") for k, o in enumerate(order, 1))
        out += f"\nmodule node{i} = node1 [{ren}] endmodule"
    return out + "\n"


if __name__ == "__main__":
    for N in map(int, sys.argv[1:] or ["3", "5", "7", "10"]):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"gossip-shuffle.{N}.prism"), "w", newline="\n") as f:
            f.write(build(N))
