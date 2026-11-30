# Formally verified certificate checker

The files in this folder are the certificate checker `Cert` from the artifact of

> Krishnendu Chatterjee, Tim Quatmann, Maximilian Schäffeler, Maximilian Weininger, Tobias Winkler, Daniel Zilken:
> *Fixed Point Certificates for Reachability and Expected Rewards in MDPs.* TACAS 2025.
> Artifact: <https://doi.org/10.5281/zenodo.14626585> (record 14626586, file `reachcert.zip`), licensed under CC-BY 4.0.

The checker decides whether a certificate (lower and upper bounds on the minimal or maximal reachability probability or expected reachability reward of every state, with ranking functions) is valid for an explicit MDP. Its soundness is proved in Isabelle/HOL, and `MDP_Certificate_Checker.ML` is the code that Isabelle generated from the proof (`reachcert/src/isabelle/export/`). The other files are the parsers for its input formats (generated with ml-ulex and ml-antlr) and the main program, all from `reachcert/src/certificate_checker_antlr/`.

The only change is the path to `MDP_Certificate_Checker.ML` in `Cert.mlb`, which now points into this folder. `Dockerfile.cert` builds the checker with MLton, as the artifact's `install_linux_x86.sh` does.

`scripts/certify.py` uses it to give reference results the Platinum medal; see `DESIGN.md`.

SHA-256 of the files as taken from the artifact:

```
f0b472ac436aaa214b8ab5c603b74f444ed769b7bb326eab1b7159720ded1ff2  Cert.g
d0a445a13a1dfa9f21d4034b4abffcdb6f9000f0779e381665d079cf24ebbf96  Cert.g.sml
aeb404d9b5e8b85997bbb82fedf2930ce337ddba91503c8e6deb08b5ae939dea  Cert.l
8cd65b446031a363ca8d8cde29c6e6d7562c0477919e7bf7d5973b10654b6579  Cert.l.sml
f3a3c723a260bf54820cc6f984c841fc9fefb2251094f4f0f23d53cedd1fd925  Convert.sml
bb9160e5c087142b338cf00b3cfd83524dbc3f255b5efb93c56a45e6626672be  MDP.g
76d7623b6403d15552e9122e5b47c715aed08821eb08c2cb1bf8ea5abc47dae5  MDP.g.sml
d1d824a2c5f8145dc03ee6d1dd5dbe38fc6f5626e3f21d1c30eccd62e5d2ef66  MDP.l
f7116ab06ef109edc1a290ff527efca14d38b841ddac2d7d9a3805027540cc21  MDP.l.sml
5fb29496083d60a56659ab94a2d75b42f63e347d087e1901cd836033e1c268e6  MDP_Certificate_Checker.ML
5217b8c4b8746cb7020602bc710ded2bb7b71444cb9eb23f390fa05c67d96c39  Main.sml
```
