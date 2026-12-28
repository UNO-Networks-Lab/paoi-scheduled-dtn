#!/usr/bin/env python3
"""E21: the degree set-point with the energy-adequacy ESTIMATOR in the loop.

The policy section proposes to run the two-candidate rule on an estimate
of the energy adequacy instead of the true value:

    eta_hat[n] = (1 - gamma) * eta_hat[n-1] + gamma * A[n]      (A = harvest
                                                 of period n, in copies)
    switch the degree only when eta_hat leaves a band of +-band around a
    decision boundary of the rule (hysteresis).

Earlier experiments applied the rule with eta KNOWN. This experiment puts
the estimator in the loop of the model-exact simulator (finite battery,
all-or-nothing firing, phase-agnostic copies) and measures

  * how often the estimator-driven rule holds the degree the known-eta rule
    would choose, and how often it switches;
  * its mean per-update peak age against (a) the known-eta set-point,
    (b) the best fixed degree found by exhaustive simulation, and, under
    regime-switching harvest, (c) a rule that is told the current regime;
  * how long it takes to settle after a step change of the harvest rate.

It also reports, for the stationary scenario, the degree-mixing bound: the
smallest mean peak that ANY degree policy can reach under the fixed cadence
(mixing_bound), and a two-level rule that approaches it (TwoLevel). The gap
between the best fixed degree and that bound is the price of using one
fixed degree; the estimator-driven rule, which dithers between adjacent
degrees near a decision boundary, recovers part of it.

Scenarios (P = 1, delta = 0.1, B = 64, K_max = 6, Poisson harvest):
  A  stationary i.i.d. harvest, eta from 0.5 to 8, including the rule's own
     decision boundaries (1.72, 2.78, 3.82), where selection is hardest;
  B  two-state Markov-modulated harvest of experiment E15 (rates 1.5*eta and
     0.5*eta, mean eta = 3), mean dwell 1 to 100 periods;
  C  step changes: the harvest rate alternates between 1.5 and 4.5 copies
     per period every 500 periods (settling time after each step).
Sensitivity: gamma in {0.01, 0.02, 0.05, 0.1, 0.2} and band in {0.1, 0.3}.

Every policy of one (scenario, seed) cell sees the same harvest sample
path, so differences between policies are paired.

Run (on the VM):
    python3 experiments/e21_estimator.py            # full (a few minutes)
    python3 experiments/e21_estimator.py --quick
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import random
import sys
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from montecarlo.battery import poisson                 # noqa: E402
from montecarlo.residual import residual               # noqa: E402
from montecarlo.stats import summarize                 # noqa: E402

RESULTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")

P, W, TS = 1.0, 0.10, 0.005
DELTA = W / P
B, KMAX = 64, 6
WARMUP = 1000
GAMMAS = (0.01, 0.02, 0.05, 0.1, 0.2)
BANDS = (0.1, 0.3)
DEFAULT = (0.05, 0.1)          # the values proposed in the manuscript


# ---------------------------------------------------------------- the rule
def gain(k):
    return P * (1 - DELTA) ** (k + 1) / (k + 1)


def objective(k, eta):
    pe = min(1.0, eta / k)
    return P * (1 - pe) / pe + gain(k)


def k_rule(eta):
    """Two-candidate rule (eq:policy), clipped to [1, K_max]."""
    lo = min(KMAX, max(1, int(math.floor(eta))))
    hi = min(KMAX, max(1, int(math.ceil(eta))))
    return min((lo, hi), key=lambda k: objective(k, eta))


def boundaries():
    """beta[j], j = 1..K_max-1: the eta at which the rule steps from j to j+1."""
    beta = {}
    for j in range(1, KMAX):
        lo, hi = float(j), float(j + 1)
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            if k_rule(mid) >= j + 1:
                hi = mid
            else:
                lo = mid
        beta[j] = hi
    return beta


BETA = boundaries()


class Estimated:
    """Exponential smoothing of the harvest with a switching band."""

    def __init__(self, gamma, band):
        self.gamma, self.band = gamma, band
        self.eta_hat = 0.0
        self.k = 1

    def degree(self, n, regime_eta, b):
        return self.k

    def observe(self, a):
        self.eta_hat += self.gamma * (a - self.eta_hat)
        k = self.k
        while k < KMAX and self.eta_hat > BETA[k] + self.band:
            k += 1
        while k > 1 and self.eta_hat < BETA[k - 1] - self.band:
            k -= 1
        self.k = k


class Fixed:
    def __init__(self, k):
        self.k = k
        self.eta_hat = float("nan")

    def degree(self, n, regime_eta, b):
        return self.k

    def observe(self, a):
        pass


class TwoLevel:
    """Degree-mixing benchmark with eta known: fire ceil(eta) copies while the
    battery is above half its capacity and floor(eta) copies otherwise. It
    spends the whole harvest without skipping, which a single fixed degree
    cannot do between integers, and approaches the mixing bound below."""

    eta_hat = float("nan")

    def __init__(self, eta):
        self.lo = min(KMAX, max(1, int(math.floor(eta))))
        self.hi = min(KMAX, max(1, int(math.ceil(eta))))

    def degree(self, n, regime_eta, b):
        return self.hi if b >= B // 2 else self.lo

    def observe(self, a):
        pass


def mixing_bound(eta):
    """Lower bound on the mean per-update peak of ANY degree policy under the
    fixed cadence (lossless, phase-agnostic, mean energy eta per period):
    P + g_hat(eta) + T_s for eta >= 1, with g_hat the piecewise-linear
    interpolation of the gain profile; P/eta + g_1 + T_s for eta < 1."""
    if eta < 1.0:
        return P / eta + gain(1) + TS
    x = min(eta, float(KMAX))
    lo = int(math.floor(x))
    f = x - lo
    ghat = gain(lo) if f == 0 else (1 - f) * gain(lo) + f * gain(lo + 1)
    return P + ghat + TS


class RegimeAware:
    """Told the current regime's harvest rate; applies the rule to it."""

    eta_hat = float("nan")

    def degree(self, n, regime_eta, b):
        return k_rule(regime_eta)

    def observe(self, a):
        pass


# ------------------------------------------------------------ harvest paths
def path_iid(eta, n, rng):
    return [poisson(rng, eta) for _ in range(n)], [eta] * n


def path_markov(eta, phi, n, rng):
    """E15's process: hi/lo regimes, P[stay] = phi, rates 1.5*eta / 0.5*eta."""
    hi = rng.random() < 0.5
    harv, reg = [], []
    for _ in range(n):
        if rng.random() > phi:
            hi = not hi
        r = 1.5 * eta if hi else 0.5 * eta
        harv.append(poisson(rng, r))
        reg.append(r)
    return harv, reg


def path_step(lo, hi, hold, n, rng):
    harv, reg = [], []
    for i in range(n):
        r = hi if (i // hold) % 2 else lo
        harv.append(poisson(rng, r))
        reg.append(r)
    return harv, reg


# ---------------------------------------------------------------- one run
def run(harv, reg, policy, seed, k_ref=None, settle_hold=None):
    """Simulate one policy on a harvest path.

    Returns dict(paoi, frac_ref, switches per 1000 periods, eta_hat rmse,
    degree histogram, settling times). k_ref: degree the known-eta rule
    holds (constant), or None to use the regime degree for frac_ref.
    """
    rng = random.Random(seed)
    b = 0
    last_n = None
    peak_sum, peak_cnt = 0.0, 0
    right = counted = switches = 0
    se_sum = 0.0
    hist = [0] * (KMAX + 1)
    settle = []
    pending = None                 # (step period, target degree)
    prev_k = None
    for n, a in enumerate(harv):
        k = policy.degree(n, reg[n], b)
        if settle_hold and n >= WARMUP and n % settle_hold == 0:
            if pending is not None:
                settle.append(float(settle_hold))        # never settled: censored
            pending = (n, k_rule(reg[n]))
        if pending is not None and k == pending[1]:
            settle.append(float(n - pending[0]))
            pending = None
        fired = b >= k
        if fired:
            b -= k
        b = min(B, b + a)
        if n >= WARMUP:
            counted += 1
            hist[k] += 1
            ref = k_ref if k_ref is not None else k_rule(reg[n])
            right += (k == ref)
            if prev_k is not None and k != prev_k:
                switches += 1
            if policy.eta_hat == policy.eta_hat:
                se_sum += (policy.eta_hat - reg[n]) ** 2
            if fired:
                rmin = min(residual(rng.uniform(0.0, P), P, W) for _ in range(k))
                if last_n is not None:
                    peak_sum += (n - last_n) * P + rmin + TS
                    peak_cnt += 1
                last_n = n
        elif fired:
            last_n = n
        prev_k = k
        policy.observe(a)
    return dict(paoi=peak_sum / peak_cnt if peak_cnt else float("nan"),
                frac_ref=right / counted,
                switch_rate=1000.0 * switches / counted,
                rmse=math.sqrt(se_sum / counted),
                hist=[h / counted for h in hist],
                settle=settle)


def _cell(args):
    """All policies of one (scenario, parameter, seed) cell on one path."""
    scen, par, s, n, combos = args
    rng = random.Random(210000 + 7919 * s + int(round(1000 * par)) + 31 * ord(scen))
    hold = None
    if scen == "A":
        harv, reg = path_iid(par, n, rng)
        eta_mean = par
    elif scen == "B":
        phi = 1.0 - 1.0 / par
        harv, reg = path_markov(3.0, phi, n, rng)
        eta_mean = 3.0
    else:
        hold = int(par)
        harv, reg = path_step(1.5, 4.5, hold, n, rng)
        eta_mean = 3.0
    k_known = k_rule(eta_mean)
    rseed = 990000 + s
    out = {}
    for k in range(1, KMAX + 1):
        out[f"fixed{k}"] = run(harv, reg, Fixed(k), rseed, k_ref=k_known)
    out["known"] = out[f"fixed{k_known}"]
    if scen == "A":
        out["twolevel"] = run(harv, reg, TwoLevel(par), rseed, k_ref=k_known)
    if scen != "A":
        out["regime"] = run(harv, reg, RegimeAware(), rseed, k_ref=None)
    for g, bd in combos:
        # under regime switching the reference degree is the regime's own
        out[f"est_{g}_{bd}"] = run(harv, reg, Estimated(g, bd), rseed,
                                   k_ref=k_known if scen == "A" else None,
                                   settle_hold=hold)
    return scen, par, s, k_known, out


def ci(v):
    e = summarize(v)
    return e.mean, e.ci95


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--periods", type=int, default=200000)
    ap.add_argument("--seeds", type=int, default=12)
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    if args.quick:
        args.periods, args.seeds = 20000, 4
    os.makedirs(RESULTS, exist_ok=True)

    etas = [0.5, 1.0, 1.5, round(BETA[1], 2), 2.0, 2.5, round(BETA[2], 2), 3.0,
            3.5, round(BETA[3], 2), 4.0, 5.0, 6.0, 8.0]
    dwells = [1, 2, 5, 10, 20, 50, 100]
    sens = [(g, b) for g in GAMMAS for b in BANDS]
    sens_etas = {3.0, round(BETA[2], 2), 5.0}
    jobs = []
    for eta in etas:
        combos = sens if eta in sens_etas else [DEFAULT]
        jobs += [("A", eta, s, args.periods, combos) for s in range(args.seeds)]
    for d in dwells:
        jobs += [("B", float(d), s, args.periods, sens) for s in range(args.seeds)]
    jobs += [("C", 500.0, s, args.periods, sens) for s in range(args.seeds)]
    with Pool() as pool:
        res = pool.map(_cell, jobs, chunksize=1)

    cells = {}
    for scen, par, s, k_known, out in res:
        cells.setdefault((scen, par), {"k_known": k_known, "seeds": {}})["seeds"][s] = out

    print(f"decision boundaries of the rule (delta={DELTA}): "
          + ", ".join(f"{j}->{j+1} at {BETA[j]:.3f}" for j in range(1, KMAX)))
    rows, raw = [], []
    for (scen, par), c in sorted(cells.items()):
        seeds = sorted(c["seeds"])
        k_known = c["k_known"]
        fixed_means = {k: sum(c["seeds"][s][f"fixed{k}"]["paoi"] for s in seeds) / len(seeds)
                       for k in range(1, KMAX + 1)}
        k_best = min(fixed_means, key=fixed_means.get)
        known = [c["seeds"][s]["known"]["paoi"] for s in seeds]
        best = [c["seeds"][s][f"fixed{k_best}"]["paoi"] for s in seeds]
        regime = ([c["seeds"][s]["regime"]["paoi"] for s in seeds]
                  if "regime" in c["seeds"][seeds[0]] else None)
        two = ([c["seeds"][s]["twolevel"]["paoi"] for s in seeds]
               if "twolevel" in c["seeds"][seeds[0]] else None)
        for name in sorted(n for n in c["seeds"][seeds[0]] if n.startswith("est_")):
            _, g, bd = name.split("_")
            est = [c["seeds"][s][name] for s in seeds]
            pa = [e["paoi"] for e in est]
            m_pa, h_pa = ci(pa)
            m_kn, h_kn = ci(known)
            m_dk, h_dk = ci([100.0 * (a - b) / b for a, b in zip(pa, known)])
            m_db, h_db = ci([100.0 * (a - b) / b for a, b in zip(pa, best)])
            m_fr, h_fr = ci([e["frac_ref"] for e in est])
            m_sw, _ = ci([e["switch_rate"] for e in est])
            m_rm, _ = ci([e["rmse"] for e in est])
            row = dict(scenario=scen, param=par, gamma=float(g), band=float(bd),
                       n_seeds=len(seeds), k_known=k_known, k_best_fixed=k_best,
                       paoi_est=round(m_pa, 5), paoi_est_ci95=round(h_pa, 5),
                       paoi_known=round(m_kn, 5), paoi_known_ci95=round(h_kn, 5),
                       paoi_best_fixed=round(fixed_means[k_best], 5),
                       cost_vs_known_pct=round(m_dk, 3),
                       cost_vs_known_ci95=round(h_dk, 3),
                       cost_vs_best_pct=round(m_db, 3),
                       cost_vs_best_ci95=round(h_db, 3),
                       frac_ref_degree=round(m_fr, 4),
                       frac_ref_degree_ci95=round(h_fr, 4),
                       switches_per_1000=round(m_sw, 2),
                       eta_hat_rmse=round(m_rm, 4))
            if two is not None:
                m_tw, h_tw = ci(two)
                row.update(paoi_two_level=round(m_tw, 5),
                           paoi_two_level_ci95=round(h_tw, 5),
                           mixing_bound=round(mixing_bound(par), 5))
            else:
                row.update(paoi_two_level="", paoi_two_level_ci95="",
                           mixing_bound="")
            if regime is not None:
                m_rg, h_rg = ci(regime)
                m_dr, h_dr = ci([100.0 * (a - b) / b for a, b in zip(pa, regime)])
                row.update(paoi_regime_aware=round(m_rg, 5),
                           cost_vs_regime_pct=round(m_dr, 3),
                           cost_vs_regime_ci95=round(h_dr, 3))
            else:
                row.update(paoi_regime_aware="", cost_vs_regime_pct="",
                           cost_vs_regime_ci95="")
            st = [t for e in est for t in e["settle"]]
            if st:
                st.sort()
                row.update(settle_mean=round(sum(st) / len(st), 1),
                           settle_p90=st[int(0.9 * (len(st) - 1))],
                           settle_n=len(st))
            else:
                row.update(settle_mean="", settle_p90="", settle_n="")
            rows.append(row)
            for s, e in zip(seeds, est):
                raw.append(dict(scenario=scen, param=par, gamma=float(g),
                                band=float(bd), seed=s, paoi_est=round(e["paoi"], 6),
                                paoi_known=round(c["seeds"][s]["known"]["paoi"], 6),
                                paoi_best_fixed=round(c["seeds"][s][f"fixed{k_best}"]["paoi"], 6),
                                frac_ref_degree=round(e["frac_ref"], 5),
                                switches_per_1000=round(e["switch_rate"], 3),
                                **{f"frac_k{k}": round(e["hist"][k], 5)
                                   for k in range(1, KMAX + 1)}))

    def show(scen, title, gb=DEFAULT):
        print(f"\n{title}  (gamma={gb[0]}, band={gb[1]}; mean +- 95% CI over "
              f"{args.seeds} seeds; costs are paired per-seed differences in %)")
        print("param   k_known k_best  PAoI_est            PAoI_known  "
              "cost_vs_known     cost_vs_best      frac@ref  sw/1000  rmse")
        for r in rows:
            if r["scenario"] == scen and (r["gamma"], r["band"]) == gb:
                extra = (f"  vs regime-aware {r['cost_vs_regime_pct']:+.2f}"
                         f"+-{r['cost_vs_regime_ci95']:.2f}%"
                         if r["paoi_regime_aware"] != "" else "")
                if r["mixing_bound"] != "":
                    extra += (f"  two-level {r['paoi_two_level']:.4f}"
                              f"+-{r['paoi_two_level_ci95']:.4f}"
                              f"  bound {r['mixing_bound']:.4f}")
                print(f"{r['param']:6.2f}  {r['k_known']}       {r['k_best_fixed']}      "
                      f"{r['paoi_est']:.4f}+-{r['paoi_est_ci95']:.4f}  "
                      f"{r['paoi_known']:.4f}     "
                      f"{r['cost_vs_known_pct']:+6.2f}+-{r['cost_vs_known_ci95']:.2f}%  "
                      f"{r['cost_vs_best_pct']:+6.2f}+-{r['cost_vs_best_ci95']:.2f}%  "
                      f"{r['frac_ref_degree']:.3f}    {r['switches_per_1000']:6.1f}  "
                      f"{r['eta_hat_rmse']:.3f}{extra}")

    show("A", "A. stationary i.i.d. harvest (param = eta)")
    show("B", "B. Markov-modulated harvest, mean eta = 3 (param = mean dwell; "
              "frac@ref is against the regime's degree)")
    show("C", "C. step changes 1.5 <-> 4.5 every 500 periods")

    print("\nsensitivity to the smoothing weight and the band "
          "(cost vs known-eta set-point, %; frac at reference degree)")
    for scen, par in [("A", round(BETA[2], 2)), ("A", 3.0), ("A", 5.0),
                      ("B", 10.0), ("B", 20.0), ("B", 50.0), ("B", 100.0), ("C", 500.0)]:
        print(f"  scenario {scen}, param {par}:")
        for r in rows:
            if r["scenario"] == scen and r["param"] == par:
                st = (f"  settle mean {r['settle_mean']} / p90 {r['settle_p90']} periods"
                      if r["settle_mean"] != "" else "")
                print(f"    gamma={r['gamma']:<5} band={r['band']:<4} "
                      f"cost {r['cost_vs_known_pct']:+6.2f}+-{r['cost_vs_known_ci95']:.2f}%  "
                      f"vs best fixed {r['cost_vs_best_pct']:+6.2f}%  "
                      f"frac {r['frac_ref_degree']:.3f}  sw/1000 {r['switches_per_1000']:.1f}{st}")

    with open(os.path.join(RESULTS, "e21_estimator.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(RESULTS, "e21_estimator_raw.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(raw[0].keys()))
        w.writeheader()
        w.writerows(raw)
    print("\n-> wrote results/e21_estimator.csv and e21_estimator_raw.csv")


if __name__ == "__main__":
    main()
