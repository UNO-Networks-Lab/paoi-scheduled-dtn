#!/usr/bin/env python3
"""Numerical check of the uncertainty increment condition (eq:gainboundq)
and of the clipped two-candidate property of Prop. 1.

The increment condition is PROVED in the manuscript for the phase-agnostic
profile (Proposition 1(iv), the increment condition) and for the order-statistic profile.
This script is a check of that proof, not a substitute for it. Pure
closed-form arithmetic, no simulation.

Part 1 (the grid quoted in the R1 manuscript): sweeps
    delta in [0.02, 0.9] x q in [0.05, 1] x eta in [0.1, 8]
and reports (a) the minimum margin of
    (P/eta) * Delta_k(k/s_k)  >=  h_k(q) - h_{k+1}(q),  k >= ceil(eta),
and (b) whether argmin_k A_q(k) stays in the clipped candidate set
{max(1, floor(eta)), max(1, ceil(eta))} at every grid point.

Part 2 (each step of the proof, on 200,000 random points with
delta in [0, 0.999], q in (0, 1], k in 1..60, eta in (0, k]):
    (S1) h_k - h_{k+1} = q (H_k - s_k E[g_{N_k+1}]) / (s_k s_{k+1}),
         with H_k = s_k h_k and N_k ~ Bin(k, q);
    (S2) q H_k <= P (s_{k+1}/(k+1) - q (1-q)^k);
    (S3) s_k / k >= s_{k+1} / (k+1);
    (S4) the condition itself, with eta <= k.

Part 3 (order-statistic profile, eq:hord): h^ord_k is non-decreasing in k,
so the condition holds trivially, and A^ord_q is strictly decreasing up to
floor(eta) for q < 1; the minimizer is checked to lie in the candidate set.

Run:  python3 experiments/check_gainboundq.py
"""
from __future__ import annotations

import math


def h_q(k: int, q: float, P: float, d: float) -> float:
    G = P * (1 - d)
    s = 1 - (1 - q) ** k
    return (P / (q * (k + 1)) * ((1 - q * d) ** (k + 1) - (1 - q) ** (k + 1))
            - G * (1 - q) ** k) / s


def cond_margin(q: float, eta: float, d: float, P: float = 1.0,
                kmax: int = 12) -> float:
    ce = max(1, math.ceil(eta))
    m = float("inf")
    for k in range(ce, kmax):
        s_k = 1 - (1 - q) ** k
        s_k1 = 1 - (1 - q) ** (k + 1)
        dphi = (k + 1) / s_k1 - k / s_k
        m = min(m, P / eta * dphi - (h_q(k, q, P, d) - h_q(k + 1, q, P, d)))
    return m


def brackets_ok(q: float, eta: float, d: float, P: float = 1.0,
                kmax: int = 12) -> bool:
    vals = {}
    for k in range(1, kmax + 1):
        pe = min(1.0, eta / k)
        s = 1 - (1 - q) ** k
        vals[k] = P * (1 - pe * s) / (pe * s) + h_q(k, q, P, d)
    kopt = min(vals, key=vals.get)
    return kopt in (max(1, math.floor(eta)), max(1, math.ceil(eta)))


def binom_pmf(k: int, q: float):
    """Pr(N = n), n = 0..k, for N ~ Bin(k, q)."""
    return [math.comb(k, n) * q ** n * (1 - q) ** (k - n) for n in range(k + 1)]


def proof_steps(samples: int = 200000, seed: int = 23) -> bool:
    """Check every step of the proof of the increment condition."""
    import random
    rng = random.Random(seed)
    P = 1.0
    worst = {"S1": 0.0, "S2": float("inf"), "S3": float("inf"), "S4": float("inf")}
    for _ in range(samples):
        d = rng.choice([0.0, rng.uniform(0.0, 0.999), rng.uniform(0.0, 0.2)])
        q = rng.choice([1.0, rng.uniform(1e-3, 1.0), rng.uniform(1e-3, 0.1)])
        k = rng.choice([rng.randint(1, 8), rng.randint(1, 60)])
        eta = k * rng.choice([1.0, rng.uniform(1e-3, 1.0)])
        c = 1 - q
        g = [0.0] + [P * (1 - d) ** (n + 1) / (n + 1) for n in range(1, k + 2)]
        pmf = binom_pmf(k, q)
        s_k, s_k1 = 1 - c ** k, 1 - c ** (k + 1)
        H_k = sum(pmf[n] * g[n] for n in range(1, k + 1))
        Eg1 = sum(pmf[n] * g[n + 1] for n in range(0, k + 1))
        pmf1 = binom_pmf(k + 1, q)
        H_k1 = sum(pmf1[n] * g[n] for n in range(1, k + 2))
        lhs = H_k / s_k - H_k1 / s_k1
        rhs = q * (H_k - s_k * Eg1) / (s_k * s_k1)
        worst["S1"] = max(worst["S1"], abs(lhs - rhs))
        worst["S2"] = min(worst["S2"], P * (s_k1 / (k + 1) - q * c ** k) - q * H_k)
        worst["S3"] = min(worst["S3"], s_k / k - s_k1 / (k + 1))
        dphi = (s_k - k * q * c ** k) / (s_k * s_k1)
        worst["S4"] = min(worst["S4"], P / eta * dphi - lhs)
    print(f"proof steps on {samples} random points:")
    print(f"  S1 identity, max |lhs - rhs|           : {worst['S1']:.2e}")
    print(f"  S2 bound on q*H_k, minimum slack        : {worst['S2']:.3e}")
    print(f"  S3 s_k/k non-increasing, minimum slack  : {worst['S3']:.3e}")
    print(f"  S4 increment condition, minimum margin  : {worst['S4']:.3e}")
    return (worst["S1"] < 1e-9 and worst["S2"] >= -1e-12
            and worst["S3"] >= -1e-15 and worst["S4"] >= -1e-12)


def order_stat_means(K: int, d: float, P: float = 1.0, m: int = 4000):
    """E[R_(i)], i = 1..K, of K i.i.d. residuals (survival (G-r)/P on [0,G])."""
    G = P * (1 - d)
    out = []
    for i in range(1, K + 1):
        # Pr(R_(i) > r) = Pr(fewer than i residuals <= r); Simpson in r
        def surv(r):
            x = (G - r) / P                      # Pr(R > r)
            return sum(math.comb(K, j) * (1 - x) ** j * x ** (K - j) for j in range(i))
        h = G / m
        acc = surv(0.0) + surv(G)
        for t in range(1, m):
            acc += (4 if t % 2 else 2) * surv(t * h)
        out.append(acc * h / 3)
    return out


def order_stat_profile() -> bool:
    """Order-statistic profile: monotone h^ord, candidate-set property."""
    ok, n, P = True, 0, 1.0
    for K in (3, 4, 6, 8):
        for d in (0.05, 0.1, 0.3, 0.6):
            a = order_stat_means(K, d)
            for q in (0.2, 0.4, 2.0 / 3.0, 0.9, 0.99):
                c = 1 - q
                h = {}
                for k in range(1, K + 1):
                    s = 1 - c ** k
                    h[k] = sum(q * c ** (i - 1) * a[i - 1] for i in range(1, k + 1)) / s
                if any(h[k + 1] < h[k] - 1e-12 for k in range(1, K)):
                    ok = False
                for eta in (0.3, 0.7, 1.0, 1.5, 2.0, 2.5, 3.0, 3.7, 4.0, 5.5, 9.0):
                    n += 1
                    vals = {}
                    for k in range(1, K + 1):
                        pe = min(1.0, eta / k)
                        s = 1 - c ** k
                        vals[k] = P / (pe * s) + h[k]
                    kopt = min(vals, key=vals.get)
                    lo = min(K, max(1, math.floor(eta)))
                    hi = min(K, max(1, math.ceil(eta)))
                    if kopt not in (lo, hi):
                        ok = False
                        print("ORDER-STAT MISS", K, d, q, eta, kopt)
    print(f"order-statistic profile: h^ord non-decreasing and optimum in the "
          f"candidate set at all {n} points: {ok}")
    return ok


def main() -> None:
    worst, worst_at, bad, n = float("inf"), None, 0, 0
    for d in (0.02, 0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9):
        for q in (0.05, 0.1, 0.2, 0.4, 0.6, 0.8, 1.0):
            for eta in (0.1, 0.3, 0.5, 0.7, 1.0, 1.3, 1.7, 2.0, 2.5,
                        3.0, 3.5, 4.0, 5.0, 6.0, 8.0):
                n += 1
                m = cond_margin(q, eta, d)
                if m < worst:
                    worst, worst_at = m, (d, q, eta)
                if not brackets_ok(q, eta, d):
                    bad += 1
                    print("BRACKET MISS", d, q, eta)
    print(f"grid points: {n}")
    print(f"condition minimum margin: {worst:.6f} P at (delta,q,eta)={worst_at}")
    print(f"bracket misses (candidate set clipped to [1,..]): {bad}")
    ok1 = bad == 0 and worst > 0
    ok2 = proof_steps()
    ok3 = order_stat_profile()
    print("PASS" if ok1 and ok2 and ok3 else "CHECK")


if __name__ == "__main__":
    main()
