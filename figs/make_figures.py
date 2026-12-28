#!/usr/bin/env python3
r"""Generate pgfplots figures from sim/results CSVs.

Stdlib-only. Produces vector TikZ/pgfplots figures that compile with the
paper's existing LaTeX toolchain (no matplotlib). Re-run after new sim
results to refresh the figures.

    python3 figs/make_figures.py

Outputs:
  paper/figures_auto.tex        shared colour palette + pgfplots style
                                (\input once in the preamble)
  paper/datafigs/<name>.tex     one figure environment per file, \input
                                in main.tex next to the figure's first
                                citation, so figures are numbered in
                                order of citation as the journal requires
"""
from __future__ import annotations

import csv
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(ROOT, "sim", "results")
OUT = os.path.join(ROOT, "paper", "figures_auto.tex")
FIGDIR = os.path.join(ROOT, "paper", "datafigs")


def load(name):
    with open(os.path.join(RESULTS, name)) as f:
        return list(csv.DictReader(f))


def coords(rows, x, y, ci=None):
    out = []
    for r in rows:
        s = f"({float(r[x])},{float(r[y])})"
        if ci:
            s += f" +- (0,{float(r[ci])})"
        out.append(s)
    return " ".join(out)


def fig_e2():
    rows = load("e2_aoi_paoi.csv")
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.66\columnwidth,
  xlabel={{duty cycle $\delta$}},ylabel={{age (normalized, $P{{=}}1$)}},
  legend style={{at={{(0.5,-0.26)}},anchor=north,legend columns=2}},
  error bars/y dir=both,error bars/y explicit]
\addplot[cA,only marks,mark=*,mark size=1.5pt] coordinates {{{coords(rows,'delta','paoi','paoi_ci')}}};
\addlegendentry{{OPAoI (sim)}}
\addplot[cA,no marks,thick,dashed] coordinates {{{coords(rows,'delta','paoi_cf')}}};
\addlegendentry{{OPAoI $=T_s+P(1-\delta)$}}
\addplot[cB,only marks,mark=square*,mark size=1.5pt] coordinates {{{coords(rows,'delta','aoi','aoi_ci')}}};
\addlegendentry{{mean AoI (sim)}}
\addplot[cB,no marks,thick,densely dotted] coordinates {{{coords(rows,'delta','aoi_cf')}}};
\addlegendentry{{mean AoI $=T_s+\tfrac{{P}}{{2}}(1-\delta)^2$}}
\end{{axis}}
\end{{tikzpicture}}
\caption{{Result~1 (E1/E2): simulated mean AoI and OPAoI versus duty cycle
match the closed forms. Markers are
Monte Carlo means with 95\% confidence intervals (smaller than
markers).}}
\label{{fig:r1}}
\end{{figure}}
"""


def fig_e4():
    rows = load("e4_k2_gain.csv")
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.6\columnwidth,
  xlabel={{duty cycle $\delta$}},ylabel={{$\mathbb{{E}}[R_{{\min}}]/\mathbb{{E}}[R]$}},
  legend pos=north east,grid=both,legend cell align=left]
\addplot[cA,only marks,mark=*,mark size=1.6pt] coordinates {{{coords(rows,'delta','ratio')}}};
\addlegendentry{{sim}}
\addplot[cB,no marks,thick,dashed] coordinates {{{coords(rows,'delta','ratio_cf')}}};
\addlegendentry{{$\tfrac{{2}}{{3}}(1-\delta)$}}
\end{{axis}}
\end{{tikzpicture}}
\caption{{Result~2 (E4): the two-copy gain. Simulated
$\mathbb{{E}}[R_{{\min}}]/\mathbb{{E}}[R]$ matches the two-copy
ratio $\tfrac{{2}}{{3}}(1-\delta)$.}}
\label{{fig:r2gain}}
\end{{figure}}
"""


def fig_e7():
    rows = load("e7_threshold.csv")
    series = {}
    for r in rows:
        series.setdefault(r["eta"], []).append((float(r["k"]), float(r["mean_paoi"])))
    plots = []
    styles = ["cA,mark=*", "cB,mark=square*", "cC,mark=triangle*", "cD,mark=diamond*"]
    for i, (eta, pts) in enumerate(sorted(series.items(), key=lambda kv: float(kv[0]))):
        pts.sort()
        c = " ".join(f"({k},{y})" for k, y in pts)
        st = styles[i % len(styles)]
        plots.append(rf"\addplot[thick,{st},mark size=1.3pt] coordinates {{{c}}};")
        plots.append(rf"\addlegendentry{{$\eta={float(eta):.0f}$ ($k^\ast={int(round(float(eta)))}$)}}")
    body = "\n".join(plots)
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.66\columnwidth,
  xlabel={{replication degree $k$}},ylabel={{mean $\PAoIper$ (normalized)}},
  legend pos=north west,grid=both,legend cell align=left,xtick=data]
{body}
\end{{axis}}
\end{{tikzpicture}}
\caption{{Result~3 (E7): simulated mean $\PAoIper$ versus $k$; pushing
$k$ past the energy budget starves future contacts and raises the peak.}}
\label{{fig:r3unimodal}}
\end{{figure}}
"""


def fig_e8():
    rows = load("e8_monotonicity.csv")
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.6\columnwidth,
  xlabel={{energy adequacy $\eta=\lambda_e P/e$}},ylabel={{optimal degree $k^\ast$}},
  legend pos=south east,grid=both,legend cell align=left,ymin=0]
\addplot[cB,no marks,thick,dashed,const plot] coordinates {{{coords(rows,'eta','k_star_cf')}}};
\addlegendentry{{$\min(K_{{\max}},\lfloor\eta\rfloor)$}}
\addplot[cA,only marks,mark=*,mark size=1.7pt] coordinates {{{coords(rows,'eta','k_star')}}};
\addlegendentry{{sim}}
\end{{axis}}
\end{{tikzpicture}}
\caption{{Result~3 (E8): the simulated best fixed degree follows the
reference $\min(K_{{\max}},\lfloor\eta\rfloor)$: it is non-decreasing in
the energy adequacy $\eta$ and saturates at $K_{{\max}}{{=}}8$ once
energy ceases to bind.}}
\label{{fig:r3kstar}}
\end{{figure}}
"""


def fig_e11():
    rows = load("e11_finite_battery.csv")
    series = {}
    for r in rows:
        series.setdefault(r["eta"], []).append((float(r["B"]), float(r["k_star"])))
    plots = []
    styles = ["mark=*", "mark=square*"]
    for i, (eta, pts) in enumerate(sorted(series.items(), key=lambda kv: float(kv[0]))):
        pts.sort()
        c = " ".join(f"({b},{k})" for b, k in pts)
        plots.append(rf"\addplot[thick,{styles[i%2]},mark size=1.4pt] coordinates {{{c}}};")
        plots.append(rf"\addlegendentry{{$\eta={float(eta):.0f}$}}")
    body = "\n".join(plots)
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.6\columnwidth,
  xlabel={{battery capacity $B$ (copies)}},ylabel={{optimal degree $k^\ast$}},
  legend pos=south east,grid=both,legend cell align=left,xmode=log,log basis x=2,ymin=0]
{body}
\end{{axis}}
\end{{tikzpicture}}
\caption{{Hardening (E11): a finite battery lowers $p_e$ (overflow loss)
and presses the optimal degree downward as $B$ shrinks: a quantified
downward pressure, not a hard $\lfloor\eta\rfloor$ ceiling.}}
\label{{fig:r3finiteB}}
\end{{figure}}
"""


def fig_e12():
    rows = load("e12_inversion.csv")
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.6\columnwidth,
  xlabel={{gap coefficient of variation $\mathrm{{CV}}(V)$}},
  ylabel={{age (normalized)}},legend pos=north west,grid=both,
  legend cell align=left]
\addplot[cB,only marks,mark=square*,mark size=1.7pt] coordinates {{{coords(rows,'cv','mean_aoi')}}};
\addlegendentry{{mean AoI}}
\addplot[cA,only marks,mark=*,mark size=1.7pt] coordinates {{{coords(rows,'cv','mean_paoi')}}};
\addlegendentry{{mean OPAoI}}
\draw[gray,dashed] (axis cs:1.106,\pgfkeysvalueof{{/pgfplots/ymin}}) -- (axis cs:1.106,\pgfkeysvalueof{{/pgfplots/ymax}});
\end{{axis}}
\end{{tikzpicture}}
\caption{{The AoI/OPAoI inversion (E12): mean OPAoI and mean AoI versus
the gap variability; they cross at the threshold \eqref{{eq:invcond}}
(dashed: $\mathrm{{CV}}\approx1.11$ for the plotted
$\mathbb{{E}}[U]/\mathbb{{E}}[V]=1/9$).}}
\label{{fig:inversion}}
\end{{figure}}
"""


def load_tier2(name):
    with open(os.path.join(ROOT, "sim", "tier2", "results", name)) as f:
        return list(csv.DictReader(f))


def fig_r3_tier2():
    rows = load_tier2("r3_sweep.csv")
    P = 5736.0  # relay period; normalize PAoI to periods
    def coords(col, cicol):
        return " ".join(f"({float(r['eta'])},{float(r[col])/P:.3f}) +- (0,{float(r[cicol])/P:.3f})"
                        for r in rows)
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.6\columnwidth,
  xlabel={{energy adequacy per update, $\eta_{{\mathrm{{g}}}}=\lambda_e\tau_{{\mathrm{{g}}}}/e$}},
  ylabel={{mean OPAoI (periods $P$)}},
  legend style={{at={{(0.97,0.52)}},anchor=east}},
  error bars/y dir=both,error bars/y explicit]
\addplot[cB,thick,mark=square*,mark size=1.6pt] coordinates {{{coords('k1_paoi','k1_paoi_ci')}}};
\addlegendentry{{stock single-copy CGR}}
\addplot[cA,thick,mark=*,mark size=1.6pt] coordinates {{{coords('k2_paoi','k2_paoi_ci')}}};
\addlegendentry{{$k$-copy router, $k{{=}}2$}}
\end{{axis}}
\end{{tikzpicture}}
\caption{{Two-relay plan under relay faults in dtnsim (S2; one update
every $\tau_{{\mathrm{{g}}}}{{=}}300$\,s, five-copy source battery,
per-transmission energy gate; ten seeds, 95\% CIs). The energy axis is
the adequacy per update interval, $\eta_{{\mathrm{{g}}}}$, not the
per-period $\eta$. Both arms are burst-limited and differ in router
implementation as well as in copy count, so the ratio is not a
controlled measurement of hedging (Section~\ref{{sec:sim}}).}}
\label{{fig:r3tier2}}
\end{{figure}}
"""


def fig_r3_atomic():
    rows = load_tier2("r3_atomic.csv")
    P = 5736.0
    series = {}
    for r in rows:
        series.setdefault(float(r["eta"]), []).append((int(float(r["k"])), float(r["paoi_mean"]) / P))
    plots = []
    styles = ["cA,mark=*", "cB,mark=square*", "cC,mark=triangle*", "cD,mark=diamond*",
              "cE,mark=pentagon*", "cA,mark=o"]
    for i, (eta, pts) in enumerate(sorted(series.items())):
        if eta not in (0.6, 1.0, 2.0, 3.0):
            continue
        pts.sort()
        c = " ".join(f"({k},{v:.3f})" for k, v in pts)
        plots.append(rf"\addplot[thick,{styles[i%6]},mark size=1.6pt] coordinates {{{c}}};")
        plots.append(rf"\addlegendentry{{$\eta={eta:g}$}}")
    body = "\n".join(plots)
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.62\columnwidth,
  xlabel={{replication degree $k$ (atomic all-or-nothing admission)}},
  ylabel={{mean OPAoI (periods $P$)}},legend pos=north west,grid=both,
  legend cell align=left,xtick={{1,2,3}}]
{body}
\end{{axis}}
\end{{tikzpicture}}
\caption{{Tier-2 atomic threshold test (dtnsim CGR, fault-free
three-relay staggered diamond, update-atomic admission; five seeds).
Over-replication is penalized as \eqref{{eq:obj}} predicts, and at
$\eta{{=}}3$ all three degrees tie (Remark~\ref{{rem:uncertainty}}).}}
\label{{fig:r3atomic}}
\end{{figure}}
"""


def fig_robust():
    rows = load("robust_kstar.csv")
    full = " ".join(f"({float(r['alpha'])},{float(r['paoi_full'])})" for r in rows)
    res = " ".join(f"({float(r['alpha'])},{float(r['paoi_reserve'])})" for r in rows)
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.6\columnwidth,
  xlabel={{contact-prediction reliability $\alpha$}},
  ylabel={{mean $\PAoIper$ (normalized)}},legend pos=north east,grid=both,
  legend cell align=left,x dir=reverse]
\addplot[thick,mark=*,mark size=1.4pt] coordinates {{{full}}};
\addlegendentry{{keep $k{{=}}\lfloor\eta\rfloor$ (our rule)}}
\addplot[thick,dashed,mark=square*,mark size=1.4pt] coordinates {{{res}}};
\addlegendentry{{reserve $k{{=}}\lfloor\alpha\eta\rfloor$}}
\end{{axis}}
\end{{tikzpicture}}
\caption{{Robustness to contact-prediction error ($\eta{{=}}6$; $x$ axis
reversed so error grows rightward). The PAoI-optimal degree stays at the
energy ceiling $\lfloor\eta\rfloor$ for all $\alpha$: extra copies hedge
missed contacts via the order statistic, so our rule degrades gracefully
($+19\%$ PAoI as $\alpha$ falls to $0.4$). The intuitive reserve heuristic
$\lfloor\alpha\eta\rfloor$ \emph{{under-replicates}} and is counterproductive
($+50\%$ PAoI at $\alpha{{=}}0.4$)---replication is the right response to
prediction uncertainty, not a smaller copy budget.}}
\label{{fig:robust}}
\end{{figure}}
"""


def fig_hetero():
    rows = load_tier2("hetero_battery_seeds.csv")
    fin = [r for r in rows if r["B"] != "inf"]
    inf = next(r for r in rows if r["B"] == "inf")
    c = " ".join(f"({float(r['B'])},{float(r['opaoi_P_mean']):.3f}) +- "
                 f"(0,{float(r['opaoi_P_ci95']):.3f})" for r in fin)
    base = float(inf["opaoi_P_mean"])
    n = int(inf["n_seeds"])
    words = {10: "ten", 12: "twelve", 20: "twenty"}.get(n, str(n))
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.6\columnwidth,
  xlabel={{relay battery capacity $B$ (copies)}},
  ylabel={{end-to-end mean OPAoI (periods $P$)}},grid=both,
  xmode=log,log basis x=2,legend pos=north east,legend cell align=left,
  error bars/y dir=both,error bars/y explicit]
\addplot[cA,thick,mark=*,mark size=1.5pt] coordinates {{{c}}};
\addlegendentry{{heterogeneous chain ({words} seeds)}}
\addplot[cC,thick,dashed,no marks] coordinates {{(4,{base:.3f}) (64,{base:.3f})}};
\addlegendentry{{energy-unconstrained}}
\end{{axis}}
\end{{tikzpicture}}
\caption{{Relay-battery sweep on the heterogeneous chain (scenario S3,
dtnsim CGR). Markers are means over {words}
seeds, each with its own realized contact plan; bars are 95\% CIs.
One chain, one harvest rate, and one cadence: an illustration of the
coupling, not a sizing rule.}}
\label{{fig:hetero}}
\end{{figure}}
"""


def fig_rucop():
    rows = load("rucop_frontier.csv")
    front = " ".join(f"({float(r['energy'])},{float(r['delivery'])})" for r in rows)
    by_k = {int(float(r['k'])): float(r['delivery']) for r in rows}
    kmax = max(by_k)
    pts = {1: "single-copy CGR", 2: "AoI-Energy policy ($\\eta{=}2$)", kmax: "RUCoP (delivery-opt.)"}
    marks = []
    styles = {1: "mark=triangle*", 2: "mark=*", kmax: "mark=square*"}
    for k, lab in pts.items():
        marks.append(rf"\addplot[only marks,{styles[k]},mark size=2.6pt] coordinates {{({k},{by_k[k]})}};")
        marks.append(rf"\addlegendentry{{{lab}}}")
    body = "\n".join(marks)
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.6\columnwidth,
  xlabel={{energy (copies / update)}},ylabel={{delivery probability}},
  legend pos=south east,grid=both,legend cell align=left,
  xtick=data,ymin=0.75,ymax=1.01]
\addplot[thick,gray,no marks] coordinates {{{front}}};
\addlegendentry{{RUCoP frontier $\mathrm{{deliv}}(k)$}}
{body}
\end{{axis}}
\end{{tikzpicture}}
\caption{{Comparison with CGR-UCoP. The RUCoP MDP (validated against
$1-(1-q)^k$ on a symmetric plan) gives the concave delivery--vs--copies
frontier on a heterogeneous uncertain diamond. RUCoP is delivery-optimal
but energy-blind (it operates at $k{{=}}K_{{\max}}$); single-copy is cheap
but low-delivery. Our energy-aware policy stops at $k^\ast(\eta)$: at
$k^\ast{{=}}2$ it attains $94.7\%$ of RUCoP's delivery for $40\%$ of the
energy, since the extra copies RUCoP spends lie on the flat tail of the
frontier.}}
\label{{fig:rucop}}
\end{{figure}}
"""


def fig_ccdf():
    rows = load("paoi_ccdf.csv")
    def c(col):
        return " ".join(f"({float(r['deadline'])},{max(float(r[col]),1e-4):.5f})"
                        for r in rows)
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{semilogyaxis}}[paperfig,width=\columnwidth,height=0.6\columnwidth,
  xlabel={{deadline $d$ (periods $P$)}},
  ylabel={{$\Pr(\PAoIper>d)$}},legend pos=south west,grid=both,
  legend cell align=left,ymin=0.0008,ymax=1.2]
\addplot[cC,thick,densely dotted,mark=triangle*,mark size=1.5pt] coordinates {{{c('ccdf_k1')}}};
\addlegendentry{{$k{{=}}1$}}
\addplot[cE,thick,dashed,mark=square*,mark size=1.5pt] coordinates {{{c('ccdf_k2')}}};
\addlegendentry{{$k{{=}}2$}}
\addplot[cA,thick,mark=*,mark size=1.5pt] coordinates {{{c('ccdf_k4')}}};
\addlegendentry{{$k{{=}}4$}}
\end{{semilogyaxis}}
\end{{tikzpicture}}
\caption{{$\PAoIper$ tail (deadline-violation probability) at
energy-abundant $\eta{{=}}6$ (twenty seeds; across-seed confidence intervals
below $10^{{-3}}$, invisible at this scale): simulated points against the
closed form \eqref{{eq:tailcf}}.}}
\label{{fig:ccdf}}
\end{{figure}}
"""


def fig_e15():
    rows = {float(r["phi"]): r for r in load("e15_correlated.csv")}
    plots = []
    styles = [("cA", "*", "solid"), ("cC", "triangle*", "densely dotted"),
              ("cE", "square*", "dashed"), ("cB", "diamond*", "dashdotted")]
    for (phi, lab), (col, mk, ls) in zip(
            [(0.0, "dwell $1$ (i.i.d.)"), (0.9, "dwell $10$"), (0.95, "dwell $20$"),
             (0.98, "dwell $50$")], styles):
        r = rows[phi]
        c = " ".join(f"({k},{float(r[f'paoi_k{k}']):.4f})" for k in range(1, 7))
        plots.append(rf"\addplot[{col},thick,{ls},mark={mk},mark size=1.5pt] coordinates {{{c}}};")
        plots.append(rf"\addlegendentry{{{lab}: $k^\ast{{=}}{r['k_star']}$}}")
    body = "\n".join(plots)
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.62\columnwidth,
  xlabel={{replication degree $k$}},ylabel={{mean $\PAoIper$ (normalized)}},
  legend pos=north west,grid=both,legend cell align=left,xtick=data,
  ymin=1.0,ymax=2.2]
{body}
\end{{axis}}
\end{{tikzpicture}}
\caption{{Measured failure boundary of the mean-based set-point under
bursty harvest (E15; $\eta{{=}}3$, $K_{{\max}}{{=}}6$, $B{{=}}64$;
two-state Markov-modulated harvest with the stated mean dwell, twelve
seeds). The $\PAoIper(k)$ curve keeps its minimum at
$k^\ast{{=}}3{{=}}\lfloor\eta\rfloor$ up to a mean dwell of ten periods;
from a dwell of $20$ periods the minimum moves to $k{{=}}2$ and stays
there through dwell $100$ (not shown), because long lean spells make the
third copy's starvation cost exceed its order-statistic gain. The
work-conservation identity holds at every dwell ($\le3.1{{\times}}10^{{-4}}$).}}
\label{{fig:e15}}
\end{{figure}}
"""


def fig_cgr_family():
    rows = load("cgr_family.csv")
    def c(col):
        return " ".join(f"({float(r['eta'])},{float(r[col+'_mean']):.3f}) +- (0,{float(r[col+'_ci']):.3f})"
                        for r in rows)
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{semilogyaxis}}[paperfig,width=\columnwidth,height=0.64\columnwidth,
  xlabel={{energy adequacy $\eta$}},ylabel={{mean $\PAoIper$ (normalized)}},
  legend pos=north east,grid=both,legend cell align=left,
  ymin=1.05,ymax=9.5,ytick={{1,1.5,2,3,5,8}},
  yticklabels={{$1$,$1.5$,$2$,$3$,$5$,$8$}},
  error bars/y dir=both,error bars/y explicit]
\addplot[cC,thick,densely dotted,mark=triangle*,mark size=1.5pt] coordinates {{{c('ecgr_res0')}}};
\addlegendentry{{E-CGR-style rule (energy-validated single copy)}}
\addplot[cD,thick,dashdotted,mark=diamond*,mark size=1.6pt] coordinates {{{c('rucop')}}};
\addlegendentry{{RUCoP-style rule (delivery-max, $k{{=}}K_{{\max}}$)}}
\addplot[cE,thick,dashed,mark=square*,mark size=1.5pt] coordinates {{{c('rucop_cap')}}};
\addlegendentry{{RUCoP-style route set $+$ degree cap $k_{{\mathrm{{pol}}}}(\eta)$}}
\addplot[cA,very thick,mark=*,mark size=1.7pt] coordinates {{{c('ours')}}};
\addlegendentry{{degree rule $k_{{\mathrm{{pol}}}}(\eta)$ on CGR-order routes}}
\addplot[cB,very thick,mark=o,mark size=1.9pt] coordinates {{{c('ours_joint')}}};
\addlegendentry{{degree rule $+$ phase-aware placement}}
\end{{semilogyaxis}}
\end{{tikzpicture}}
\caption{{Degree and placement rules on one synthetic single-hop
instance ($K_{{\max}}{{=}}4$ candidate routes with heterogeneous success
\mbox{{$q_i\in\{{0.90,0.75,0.60,0.45\}}$}}, ensemble phases, one source battery
$B{{=}}12$; model-exact simulation, ten seeds, 95\% CIs; logarithmic
axis). The E-CGR-style and RUCoP-style curves are reimplemented decision
rules, not the multi-hop protocols (Section~\ref{{sec:sim}}). The figure describes
this configuration only.}}
\label{{fig:cgrfamily}}
\end{{figure}}
"""


def fig_e21():
    """E21: fixed degree (eta known), estimator-driven rule, two-level rule,
    and the degree-mixing bound, stationary i.i.d. harvest."""
    import math
    rows = [r for r in load("e21_estimator.csv")
            if r["scenario"] == "A" and float(r["gamma"]) == 0.05
            and float(r["band"]) == 0.1 and float(r["param"]) >= 1.0]
    d, kmax, ts = 0.1, 6, 0.005

    def g(k):
        return (1 - d) ** (k + 1) / (k + 1)

    def bound(eta):
        x = min(eta, float(kmax))
        lo = int(math.floor(x))
        f = x - lo
        gh = g(lo) if f == 0 else (1 - f) * g(lo) + f * g(lo + 1)
        return 1.0 + gh + ts
    bnd = " ".join(f"({e:.2f},{bound(e):.4f})" for e in
                   [1 + 0.05 * i for i in range(0, 141)])
    fixed = " ".join(f"({float(r['param'])},{float(r['paoi_known']):.4f})" for r in rows)
    est = " ".join(f"({float(r['param'])},{float(r['paoi_est']):.4f}) +- "
                   f"(0,{float(r['paoi_est_ci95']):.4f})" for r in rows)
    two = " ".join(f"({float(r['param'])},{float(r['paoi_two_level']):.4f})" for r in rows)
    n = rows[0]["n_seeds"]
    nw = {"8": "eight", "10": "ten", "12": "twelve", "20": "twenty"}.get(str(n), str(n))
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.66\columnwidth,
  xlabel={{energy adequacy $\eta$}},ylabel={{mean $\PAoIper$ (normalized)}},
  legend pos=north east,grid=both,legend cell align=left,
  xmin=0.8,xmax=8.2,ymin=1.05,ymax=1.46,
  error bars/y dir=both,error bars/y explicit]
\addplot[cC,thick,densely dotted,mark=triangle*,mark size=1.5pt] coordinates {{{fixed}}};
\addlegendentry{{best fixed degree, $\eta$ known}}
\addplot[cA,very thick,mark=*,mark size=1.6pt] coordinates {{{est}}};
\addlegendentry{{estimator-driven rule ($\gamma{{=}}0.05$)}}
\addplot[cE,thick,dashed,mark=square*,mark size=1.4pt] coordinates {{{two}}};
\addlegendentry{{two-level rule, $\eta$ known}}
\addplot[black,semithick,no marks] coordinates {{{bnd}}};
\addlegendentry{{lower bound of Proposition~2}}
\end{{axis}}
\end{{tikzpicture}}
\caption{{The degree rule with the energy-adequacy estimator in the loop
(E21; model-exact, stationary Poisson harvest, $\delta{{=}}0.1$,
$K_{{\max}}{{=}}6$, $B{{=}}64$, {nw} seeds; the sweep includes the rule's
decision boundaries; 95\% CIs are smaller than the markers). The lower
bound is \eqref{{eq:mixbound}}.}}
\label{{fig:e21}}
\end{{figure}}
"""


def fig_policy():
    rows = load("policy_sweep.csv")
    def c(col):
        return " ".join(f"({float(r['eta'])},{float(r[col]):.3f})" for r in rows)
    pol = " ".join(f"({float(r['eta'])},{float(r['paoi_policy']):.3f})" for r in rows)
    return rf"""
\begin{{figure}}[t]\centering
\begin{{tikzpicture}}
\begin{{axis}}[paperfig,width=\columnwidth,height=0.62\columnwidth,
  xlabel={{energy adequacy $\eta$}},ylabel={{mean $\PAoIper$ (normalized)}},
  legend pos=north east,grid=both,legend cell align=left,ymax=4.2]
\addplot[cC,semithick,densely dotted,mark=triangle*,mark size=1.5pt] coordinates {{{c('paoi_k1')}}};
\addlegendentry{{fixed $k{{=}}1$}}
\addplot[cE,semithick,dashdotted,mark=square*,mark size=1.5pt] coordinates {{{c('paoi_k2')}}};
\addlegendentry{{fixed $k{{=}}2$}}
\addplot[cB,semithick,dashed,mark=pentagon*,mark size=1.6pt] coordinates {{{c('paoi_k3')}}};
\addlegendentry{{fixed $k{{=}}3$}}
\addplot[cD,semithick,densely dashed,mark=diamond*,mark size=1.6pt] coordinates {{{c('paoi_k4')}}};
\addlegendentry{{fixed $k{{=}}4$}}
\addplot[cA,very thick,mark=*,mark size=1.8pt] coordinates {{{pol}}};
\addlegendentry{{two-candidate rule}}
\end{{axis}}
\end{{tikzpicture}}
\caption{{Mean $\PAoIper$ of each fixed replication degree and of the
two-candidate rule \eqref{{eq:policy}} versus the energy adequacy $\eta$
($B{{=}}64$, $K_{{\max}}{{=}}4$; eight seeds, shared across $k$). The
rule's curve is the lower envelope of the four fixed-degree curves.}}
\label{{fig:policy}}
\end{{figure}}
"""


def main():
    header = (
        "% AUTO-GENERATED by figs/make_figures.py from sim/results/*.csv\n"
        "% and sim/tier2/results/*.csv. Re-run the generator to refresh.\n"
        "% Colour palette: Okabe-Ito (colour-blind safe, prints legibly in grey).\n"
        "\\definecolor{cA}{RGB}{0,114,178}\n"      # blue
        "\\definecolor{cB}{RGB}{213,94,0}\n"       # vermillion
        "\\definecolor{cC}{RGB}{0,158,115}\n"      # bluish green
        "\\definecolor{cD}{RGB}{204,121,167}\n"    # reddish purple
        "\\definecolor{cE}{RGB}{230,159,0}\n"      # orange
        "\\pgfplotsset{\n"
        "  paperfig/.style={\n"
        "    grid=both, grid style={black!10},\n"
        "    legend cell align=left,\n"
        "    legend style={font=\\scriptsize, fill=white, fill opacity=0.92,\n"
        "                  text opacity=1, draw=black!45, inner xsep=3pt,\n"
        "                  inner ysep=1.6pt, rounded corners=1pt},\n"
        "    tick label style={font=\\footnotesize},\n"
        "    label style={font=\\footnotesize},\n"
        "  }\n"
        "}\n")
    # fig_rucop() and fig_robust() retired (figure-count pruning): their key
    # numbers are quoted in the text; regenerate by re-adding here if needed.
    # fig_r3_tier2() retired (2026-11-22): a controlled rerun
    # (tier2/run_r3_cgr_control.sh) showed its ratio was not a hedging gain;
    # the manuscript reports the controlled result in text.
    # fig_e11() retired (density pruning): its content is the Tier-1
    # traceability-table row + E11 numbers in Sec. VIII prose.
    blocks = [fig_e2(), fig_e4(), fig_e7(), fig_e8(), fig_e12(),
              fig_policy(), fig_ccdf(), fig_r3_atomic(),
              fig_e15(), fig_cgr_family(), fig_hetero(), fig_e21()]
    with open(OUT, "w") as f:
        f.write(header)
    os.makedirs(FIGDIR, exist_ok=True)
    for block in blocks:
        name = re.search(r"\\label\{fig:([^}]+)\}", block).group(1)
        with open(os.path.join(FIGDIR, name + ".tex"), "w") as f:
            f.write("% AUTO-GENERATED by figs/make_figures.py -- do not edit.\n"
                    + block.lstrip("\n"))
    print(f"wrote {os.path.relpath(OUT, ROOT)} and {len(blocks)} figures in {os.path.relpath(FIGDIR, ROOT)}")


if __name__ == "__main__":
    main()
