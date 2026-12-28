#!/usr/bin/env python3
"""Exact optimum over battery-feedback degree policies, against the bound.

Setting of the degree-mixing bound (Proposition 2 of the manuscript):
lossless routes, phase-agnostic copies (g_k = P (1-delta)^(k+1) / (k+1)),
one update per period P, i.i.d. Poisson(eta) harvest per period, battery
capacity B. At each epoch a policy sees the battery level b and launches
K in {0, ..., min(K_max, b)} copies (0 = skip). The mean per-update peak
age minus T_s is the ratio of two long-run averages,

    ( P + E[g_K ; K >= 1] ) / Pr(K >= 1),

so the best stationary battery-feedback policy is a fractional average-cost
Markov decision problem. This script solves it exactly (Dinkelbach's method
with policy iteration; dense linear solves; no sampling) and reports

  (1) optimum - bound for several battery sizes: never negative, and
      shrinking to zero as B grows (the bound is tight in the large-battery
      limit, and is not attained by any policy at a finite B);
  (2) at the configuration of experiment E21 (K_max = 6, B = 64): the exact
      value of the fixed-degree rule, of the two-level rule, and of the
      optimal policy, next to the recorded simulation.

Standard library only; deterministic.

    python3 experiments/check_mixing_exact.py
"""
from __future__ import annotations

import csv
import math
import os

RESULTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")
P = 1.0


def g(k, d):
    return P * (1 - d) ** (k + 1) / (k + 1)


def g_bar(x, d):
    lo = int(math.floor(x))
    f = x - lo
    return g(lo, d) if f == 0 else (1 - f) * g(lo, d) + f * g(lo + 1, d)


def bound(eta, d, kmax):
    return P * max(1.0, 1.0 / eta) + g_bar(min(max(eta, 1.0), float(kmax)), d)


def poisson(eta, B):
    """Pr(A = a) for a = 0..B, with the tail a > B lumped (battery is full)."""
    p = [math.exp(-eta) * eta ** a / math.factorial(a) for a in range(B + 1)]
    p.append(max(0.0, 1.0 - sum(p)))
    return p


def solve(A, b):
    n = len(b)
    M = [row[:] + [v] for row, v in zip(A, b)]
    for i in range(n):
        piv = max(range(i, n), key=lambda r: abs(M[r][i]))
        M[i], M[piv] = M[piv], M[i]
        pv = M[i][i]
        M[i] = [v / pv for v in M[i]]
        for j in range(n):
            if j != i and M[j][i] != 0.0:
                f = M[j][i]
                M[j] = [vj - f * vi for vj, vi in zip(M[j], M[i])]
    return [M[i][n] for i in range(n)]


def row_of(b, K, B, pa):
    row = [0.0] * (B + 1)
    for a, p in enumerate(pa):
        row[min(B, b - K + a)] += p
    return row


def evaluate(policy, cost, B, pa):
    """Average cost and relative values of a stationary policy (h(0) = 0)."""
    n = B + 1
    A = [[0.0] * n for _ in range(n)]
    rhs = [0.0] * n
    for b in range(n):
        row = row_of(b, policy[b], B, pa)
        A[b][0] = 1.0
        for j in range(1, n):
            A[b][j] = (1.0 if j == b else 0.0) - row[j]
        rhs[b] = cost(policy[b])
    sol = solve(A, rhs)
    return sol[0], [0.0] + sol[1:]


def numer(K, d):
    return P + (g(K, d) if K >= 1 else 0.0)


def denom(K):
    return 1.0 if K >= 1 else 0.0


def value(policy, d, B, pa):
    N, _ = evaluate(policy, lambda K: numer(K, d), B, pa)
    D, _ = evaluate(policy, denom, B, pa)
    return N / D, D


def optimum(eta, d, kmax, B):
    pa = poisson(eta, B)
    policy = [min(kmax, b, max(1, int(eta))) for b in range(B + 1)]
    lam, _ = value(policy, d, B, pa)
    for _ in range(80):
        cost = lambda K, lam=lam: numer(K, d) - lam * denom(K)
        for _ in range(400):
            _, h = evaluate(policy, cost, B, pa)
            new = []
            for b in range(B + 1):
                best = None
                for K in range(0, min(kmax, b) + 1):
                    v = cost(K) + sum(p * x for p, x in zip(row_of(b, K, B, pa), h))
                    if best is None or v < best[0] - 1e-13:
                        best = (v, K)
                new.append(best[1])
            if new == policy:
                break
            policy = new
        new_lam, fire = value(policy, d, B, pa)
        if abs(new_lam - lam) < 1e-12:
            return new_lam, policy, fire
        lam = new_lam
    return lam, policy, fire


def fixed_rule(eta, d, k, B):
    pa = poisson(eta, B)
    return value([k if b >= k else 0 for b in range(B + 1)], d, B, pa)[0]


def two_level(eta, d, kmax, B):
    lo = min(kmax, max(1, math.floor(eta)))
    hi = min(kmax, max(1, math.ceil(eta)))
    pa = poisson(eta, B)
    pol = []
    for b in range(B + 1):
        k = hi if b >= B // 2 else lo
        pol.append(k if b >= k else 0)
    return value(pol, d, B, pa)[0]


def main():
    ok = True
    d = 0.1

    print("(1) exact optimum over battery-feedback degree policies minus the bound, "
          "as a percentage of the bound (delta = 0.1, K_max = 4)")
    print(" eta    B = 4      8       16       32")
    worst = float("inf")
    for eta in (0.5, 1.0, 1.5, 1.72, 2.0, 2.5, 3.0, 3.5):
        cells = []
        for B in (4, 8, 16, 32):
            lam, _, _ = optimum(eta, d, 4, B)
            lb = bound(eta, d, 4)
            worst = min(worst, lam - lb)
            cells.append(f"{100 * (lam - lb) / lb:+7.3f}%")
        print(f"{eta:4.2f}  " + " ".join(cells))
    print(f"minimum of (optimum - bound) over these cases: {worst:.2e} P "
          f"(non-negative: the bound holds)")
    ok &= worst >= -1e-9

    print("\n(2) configuration of experiment E21 (delta = 0.1, K_max = 6, B = 64); "
          "percentages are above the bound")
    sim = {}
    path = os.path.join(RESULTS, "e21_estimator.csv")
    if os.path.exists(path):
        for r in csv.DictReader(open(path)):
            if r["scenario"] == "A" and float(r["gamma"]) == 0.05 and float(r["band"]) == 0.1:
                sim[float(r["param"])] = (float(r["paoi_best_fixed"]), float(r["paoi_two_level"]),
                                          float(r["paoi_two_level_ci95"]))
    TS = 0.005
    print(" eta   bound    fixed rule        two-level rule    optimal policy    "
          "| simulated two-level")
    worst2 = float("inf")
    for eta in (1.0, 1.5, 1.72, 2.0, 2.5, 3.0, 3.5, 4.0):
        lb = bound(eta, d, 6)
        fx = min(fixed_rule(eta, d, k, 64) for k in range(1, 7))
        tl = two_level(eta, d, 6, 64)
        lam, _, _ = optimum(eta, d, 6, 64)
        worst2 = min(worst2, lam - lb)
        s = sim.get(eta)
        tail = ""
        if s:
            tail = f"| {s[1]:.5f} +- {s[2]:.5f}"
            ok &= abs(tl + TS - s[1]) <= s[2] + 2e-4
        pct = lambda v: f"{v + TS:.5f} ({100 * (v - lb) / (lb + TS):+.2f}%)"
        print(f"{eta:4.2f}  {lb + TS:.5f}  {pct(fx)}  {pct(tl)}  {pct(lam)}  {tail}")
    print(f"minimum of (optimum - bound) at B = 64: {worst2:.2e} P")
    ok &= worst2 >= -1e-9
    print("PASS" if ok else "CHECK")


if __name__ == "__main__":
    main()
