#!/usr/bin/env python3
"""Exact law of the gaps between firings of the all-or-nothing battery chain.

Setting of Section 7 of the manuscript: one update per contact period, a
battery of capacity B, i.i.d. Poisson(eta) harvest per period, and a source
that launches k copies when the battery holds at least k units and skips the
update otherwise. The firing probability is p_e. The gap J between two
consecutive firings (in periods) has mean 1/p_e by work conservation, but it
is not geometric whenever p_e < 1, at any battery size: the battery level
after a firing carries memory.

This script computes, from the chain itself (no sampling):

  (1) Var(J) relative to a geometric gap with the same mean, (1-p_e)/p_e^2.
      The ratio is above one where skips cluster (k near eta) and below one
      where the battery must accumulate k units between firings (k well
      above eta).
  (2) the mean residual wait of the thinned contact schedule computed with
      the exact gap law, E[V'^2] / (2 E[V']) with V' = (J-1) P + G, against
      the geometric-gap closed form of eq. (4),
      G^2/(2P) + P q/p_e - q W^2/(2P), q = 1 - p_e.

The means of eqs. (16) and (21) use E[J] = 1/p_e only and are unaffected.

Standard library only; deterministic; a few seconds.

    python3 experiments/check_gap_law.py
"""
from __future__ import annotations

import math

P = 1.0
DELTA = 0.1
W = DELTA * P
G = P - W


def poisson(eta, n):
    p = [math.exp(-eta)]
    for a in range(1, n + 1):
        p.append(p[-1] * eta / a)
    return p


def chain(B, k, eta):
    """Transition matrix of b' = min(B, b - k 1{b >= k} + A)."""
    pm = poisson(eta, B + 60)
    tail = max(0.0, 1.0 - sum(pm))
    T = [[0.0] * (B + 1) for _ in range(B + 1)]
    for b in range(B + 1):
        base = b - k if b >= k else b
        for a, pa in enumerate(pm):
            T[b][min(B, base + a)] += pa
        T[b][B] += tail
    return T


def stationary(T):
    n = len(T)
    pi = [1.0 / n] * n
    for _ in range(200000):
        new = [0.0] * n
        for i, pi_i in enumerate(pi):
            if pi_i == 0.0:
                continue
            row = T[i]
            for j in range(n):
                if row[j]:
                    new[j] += pi_i * row[j]
        d = max(abs(new[i] - pi[i]) for i in range(n))
        pi = new
        if d < 1e-14:
            break
    return pi


def gap_moments(B, k, eta):
    """p_e, E[J], Var(J) of the stationary firing-gap law."""
    T = chain(B, k, eta)
    pi = stationary(T)
    n = B + 1
    pe = sum(pi[b] for b in range(k, n))
    # battery law seen at a firing epoch
    w = [pi[b] / pe if b >= k else 0.0 for b in range(n)]
    # first and second moments of the time to reach {b >= k} from b < k
    m1 = [0.0] * n
    m2 = [0.0] * n
    for _ in range(200000):
        d = 0.0
        for b in range(k):
            s1 = sum(T[b][j] * m1[j] for j in range(k))
            s2 = sum(T[b][j] * m2[j] for j in range(k))
            e1 = 1.0 + s1
            e2 = 1.0 + 2.0 * s1 + s2
            d = max(d, abs(e1 - m1[b]), abs(e2 - m2[b]))
            m1[b], m2[b] = e1, e2
        if d < 1e-13:
            break
    ej = ej2 = 0.0
    for b in range(k, n):
        if w[b] == 0.0:
            continue
        s1 = sum(T[b][j] * m1[j] for j in range(k))
        s2 = sum(T[b][j] * m2[j] for j in range(k))
        ej += w[b] * (1.0 + s1)
        ej2 += w[b] * (1.0 + 2.0 * s1 + s2)
    return pe, ej, ej2 - ej * ej


def main():
    ok = True
    print("(1) variance of the firing gap J against a geometric gap of the same mean "
          "(Poisson harvest)")
    print("  k   eta    B     p_e     E[J]    1/p_e   Var(J)/geometric")
    for k, eta, B in [(1, 0.5, 64), (1, 0.5, 12), (2, 1.75, 64), (2, 2.0, 64),
                      (4, 4.0, 64), (2, 1.0, 64), (3, 1.0, 64), (6, 3.0, 64)]:
        pe, ej, var = gap_moments(B, k, eta)
        geo = (1.0 - pe) / pe ** 2
        ok &= abs(ej - 1.0 / pe) < 1e-6
        print(f"  {k}  {eta:4.2f}  {B:3d}  {pe:.4f}  {ej:.4f}  {1 / pe:.4f}   {var / geo:.2f}")

    print("\n(2) mean residual of the thinned schedule: eq. (4) (geometric gaps) against "
          f"the exact gap law (delta = {DELTA}, P = 1)")
    print("  k   eta    B     p_e     eq. (4)   exact    eq. (4)/exact - 1")
    for k, eta, B in [(1, 0.5, 64), (2, 1.75, 64), (4, 3.85, 64), (2, 1.0, 64),
                      (3, 1.0, 64), (6, 3.0, 64), (2, 2.0, 64), (3, 3.0, 12)]:
        pe, ej, var = gap_moments(B, k, eta)
        ej2 = var + ej * ej
        ev2 = P * P * (ej2 - 2.0 * ej + 1.0) + 2.0 * P * G * (ej - 1.0) + G * G
        exact = ev2 / (2.0 * P * ej)
        q = 1.0 - pe
        eq4 = G * G / (2.0 * P) + P * q / pe - q * W * W / (2.0 * P)
        print(f"  {k}  {eta:4.2f}  {B:3d}  {pe:.4f}  {eq4:.4f}   {exact:.4f}   "
              f"{100 * (eq4 / exact - 1):+.1f}%")

    print("\nE[J] = 1/p_e in every case (work conservation): "
          + ("PASS" if ok else "CHECK"))


if __name__ == "__main__":
    main()
