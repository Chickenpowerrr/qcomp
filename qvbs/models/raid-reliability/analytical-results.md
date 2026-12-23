# Analytical results of `raid-reliability`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## renewal

- `mttdl`: `raid-reliability.1-7-1-0-87600`

Instance G=1, N=7 (n=8 drives), SPARES=1, SCRUB=0, so no scrubbing (l.65 disabled). With one group at most one spare is on order. Operating states (d,s), d drives with a latent defect, s spares: d only grows, with rate (n-d)lld (l.63); operational failures have total rate n*lop (l.55-61) and are harmless only if d=0 (any drive) or d=1 (the defective drive itself), leading to 'restoring' with s-1 spares if s=1 (l.56, 60) or to 'waiting' if s=0 (l.57, 61); all others lose the data; with s=0 the ordered spare arrives with rate 1/72 (l.77). Restoring (l.67-69, 77): loss with rate N lop, back to (0,s) with rate mu=1/12, spare arrival with rate 1/72 if s=0. Waiting (s=0): loss with rate N lop, spare arrives with rate (1-0)/72 and is used at once: restoring with s=0 (l.71 leaves s unchanged). First-step analysis for the mean time to loss (reward 1 per hour until loss): the operating states are solved from d=n down to d=0 as affine functions of the three unknowns restoring/1 spare, restoring/0 spares, waiting; the remaining 3x3 linear system is solved exactly. The start is (d,s)=(0,1).

Formula: E(d,s) = (1 + ok(d) lop E(fail_s) + (n-d) lld E(d+1,s) + [s=0] nu E(d,1))/(n lop + (n-d) lld + [s=0] nu), ok(0)=n, ok(1)=1, ok(d>=2)=0

Check: independent value iteration of the model file: 58995.9933347 h, equal

References:

- J.G. Elerath, M. Pecht, A highly accurate method for assessing reliability of RAID, IEEE Trans. Comput. 58 (2009) 289-299, https://doi.org/10.1109/TC.2008.163
