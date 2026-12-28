#!/usr/bin/env python3
"""The degree-mixing bound and the price of using one fixed degree.

Setting: fixed sampling cadence (one update per period P), phase-agnostic
copies (gain profile g_k = P (1-delta)^(k+1) / (k+1)), lossless routes,
mean harvest eta copies per period. A degree policy decides, at each epoch,
how many copies k_n in {0, 1, ..., K_max} to launch (0 = skip); it may use
the battery level and the whole past, so the class contains every fixed
degree, partial firing, and battery-state rules.

Bound (proved in the manuscript): the mean per-update peak age of any such
policy is at least

    P * max(1, 1/eta) + g_hat(clip(eta, 1, K_max)) + T_s,

where g_hat is the piecewise-linear interpolation of g_k between integers.
It is approached by alternating between the two degrees that bracket eta.

This script is closed-form arithmetic only. It reports
  (1) the monotonicity that the proof uses: phi(x) = P x / eta + g_hat(x)
      is non-decreasing for x >= eta (fewer, larger launches never help);
  (2) the price of the fixed-degree restriction,
          min_k A(k) - [bound]   as a fraction of the bound,
      over eta, for several duty cycles;
  (3) the recorded simulation of experiment E21 against the bound: no
      simulated policy is below it by more than its confidence interval,
      and the two-level rule comes within 0.03% of it;
  (4) the same comparison under independent per-copy route success q < 1,
      where the bound is NOT proved: for a degree sequence that is
      stationary and independent of the route outcomes, the mean peak
      minus T_s is (P + E[H_K]) / E[s_K] with s_k = 1-(1-q)^k and
      H_k = E[g_N ; N >= 1], N ~ Bin(k, q). Minimizing it over the
      distribution of K subject to E[K] <= eta is a linear-fractional
      program whose optimum is a point mass or a two-point mixture, so it
      is found by enumeration. The price of one fixed degree is larger
      than in the lossless case.

The exact optimum over battery-feedback policies at a finite battery is
computed in check_mixing_exact.py.

    python3 experiments/check_mixing_bound.py
"""
from __future__ import annotations

import csv
import math
import os

RESULTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")
P = 1.0


def g(k, d):
    return P * (1 - d) ** (k + 1) / (k + 1)


def g_hat(x, d):
    lo = int(math.floor(x))
    f = x - lo
    return g(lo, d) if f == 0 else (1 - f) * g(lo, d) + f * g(lo + 1, d)


def bound(eta, d, kmax):
    """Lower bound on mean PAoI^per minus T_s."""
    return P * max(1.0, 1.0 / eta) + g_hat(min(max(eta, 1.0), float(kmax)), d)


def best_fixed(eta, d, kmax):
    """min over fixed degrees of P/p_e + g_k (fluid throttle), and its argmin."""
    vals = {k: P / min(1.0, eta / k) + g(k, d) for k in range(1, kmax + 1)}
    k = min(vals, key=vals.get)
    return vals[k], k


def s_and_H(k, q, d):
    """Delivery probability s_k and H_k = E[g_N ; N >= 1], N ~ Bin(k, q)."""
    if k == 0:
        return 0.0, 0.0
    H = sum(math.comb(k, n) * q ** n * (1 - q) ** (k - n) * g(n, d) for n in range(1, k + 1))
    return 1.0 - (1.0 - q) ** k, H


def fixed_and_mix(eta, q, d, kmax):
    """Best fixed degree (with skips) and best degree mixture under success q."""
    tab = [s_and_H(k, q, d) for k in range(kmax + 1)]
    fixed, mix, support = float("inf"), float("inf"), None
    for k in range(1, kmax + 1):
        if k <= eta:                      # fires every epoch
            v = (P + tab[k][1]) / tab[k][0]
            fixed = min(fixed, v)
            if v < mix:
                mix, support = v, (k,)
    for i in range(0, kmax + 1):
        for j in range(i + 1, kmax + 1):
            if i < eta < j:               # mean degree exactly eta
                w = (eta - i) / (j - i)
                sK = (1 - w) * tab[i][0] + w * tab[j][0]
                HK = (1 - w) * tab[i][1] + w * tab[j][1]
                v = (P + HK) / sK
                if i == 0:                # degree j or skip: a fixed degree
                    fixed = min(fixed, v)
                if v < mix:
                    mix, support = v, (i, j)
    return fixed, mix, support


def main():
    ok = True
    # (1) monotonicity used in the proof
    worst = float("inf")
    for d in (0.0, 0.02, 0.1, 0.3, 0.6, 0.9):
        for eta in [0.05 * i for i in range(20, 240)]:
            xs = [eta + 0.01 * j for j in range(0, 2000)]
            vals = [P * x / eta + g_hat(x, d) for x in xs]
            worst = min(worst, min(b - a for a, b in zip(vals, vals[1:])))
    print(f"(1) phi(x) = P x/eta + g_hat(x) non-decreasing on x >= eta: "
          f"minimum increment {worst:.3e}")
    ok &= worst >= -1e-12

    # (2) price of the fixed-degree restriction
    print("\n(2) price of one fixed degree: (best fixed - bound) / bound, K_max = 8")
    print("delta   max price   at eta   | price at eta = 1.5, 2.5, 3.5, 4.5")
    for d in (0.0, 0.02, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3, 0.5):
        best, at = 0.0, None
        for i in range(1, 8001):
            eta = 0.001 * i
            lb = bound(eta, d, 8)
            bf, _ = best_fixed(eta, d, 8)
            pr = (bf - lb) / lb
            ok &= pr >= -1e-12
            if pr > best:
                best, at = pr, eta
        mids = " ".join(f"{100*(best_fixed(e, d, 8)[0]-bound(e, d, 8))/bound(e, d, 8):5.2f}%"
                        for e in (1.5, 2.5, 3.5, 4.5))
        print(f"{d:5.3f}   {100*best:6.2f}%    {at:6.3f}   | {mids}")
    print("   (the price is zero at every integer eta and for eta <= 1 "
          "and eta >= K_max)")
    lb, bf = bound(1.7212, 0.1, 8), best_fixed(1.7212, 0.1, 8)[0]
    print(f"   delta = 0.1, eta = 1.7212: best fixed {bf:.4f} P, bound {lb:.4f} P; "
          f"the gap is {100*(bf-lb)/lb:.2f}% of the bound and "
          f"{100*(bf-lb)/bf:.2f}% of the fixed degree's own mean")

    # (3) recorded E21 simulation against the bound
    path = os.path.join(RESULTS, "e21_estimator.csv")
    if os.path.exists(path):
        print("\n(3) experiment E21 (delta = 0.1, K_max = 6, B = 64, T_s = 0.005) "
              "against the bound")
        print("eta    bound    best fixed  two-level          estimator-driven   "
              "price of fixed degree")
        below = 0
        for r in csv.DictReader(open(path)):
            if r["scenario"] != "A" or float(r["gamma"]) != 0.05 or float(r["band"]) != 0.1:
                continue
            eta = float(r["param"])
            lb = bound(eta, 0.1, 6) + 0.005
            two, two_h = float(r["paoi_two_level"]), float(r["paoi_two_level_ci95"])
            est, est_h = float(r["paoi_est"]), float(r["paoi_est_ci95"])
            bf = float(r["paoi_best_fixed"])
            for v, h in ((two, two_h), (est, est_h)):
                if v + h < lb - 1e-9:
                    below += 1
            print(f"{eta:4.2f}   {lb:.4f}   {bf:.4f}      {two:.4f}+-{two_h:.4f}   "
                  f"{est:.4f}+-{est_h:.4f}   {100*(bf-lb)/lb:5.2f}%")
        print(f"simulated policies significantly below the bound: {below}")
        ok &= below == 0

    # (4) route failures: fixed degree against the best degree mixture
    print("\n(4) independent per-copy success q: (best fixed - best mixture) / best "
          "mixture, K_max = 8; no bound is proved for q < 1")
    print("delta   q       max price   at eta   | price at integer eta = 1, 2, 3, 4 "
          "| non-adjacent optimal mixtures")
    for d in (0.1, 0.3):
        for q in (1.0, 0.9, 0.8, 2 / 3, 0.5, 0.4, 0.2):
            best, at, nonadj = 0.0, None, 0
            for i in range(20, 8001):
                eta = 0.001 * i
                fx, mx, sup = fixed_and_mix(eta, q, d, 8)
                pr = (fx - mx) / mx
                ok &= pr >= -1e-12
                if pr > best:
                    best, at = pr, eta
                if len(sup) == 2 and sup[1] - sup[0] != 1 and pr > 1e-9:
                    nonadj += 1
            ints = " ".join(
                f"{100*(fixed_and_mix(e, q, d, 8)[0]-fixed_and_mix(e, q, d, 8)[1])/fixed_and_mix(e, q, d, 8)[1]:5.2f}%"
                for e in (1.0, 2.0, 3.0, 4.0))
            print(f"{d:5.2f}   {q:5.3f}   {100*best:6.2f}%    {at:6.3f}   | {ints} | {nonadj}")
    # q = 1 must reproduce part (2)
    fx, mx, _ = fixed_and_mix(1.7212, 1.0, 0.1, 8)
    ok &= abs(mx - bound(1.7212, 0.1, 8)) < 1e-9 and abs(fx - best_fixed(1.7212, 0.1, 8)[0]) < 1e-9
    print("PASS" if ok else "CHECK")


if __name__ == "__main__":
    main()
