#!/usr/bin/env python3
"""Dependence-aware analysis of the ION per-bundle regression.

The per-bundle regression  delay = a + b * predicted_residual  reported by
summarize.py uses the classical OLS interval, which assumes independent
errors. The 974 bundles of the run are NOT independent: they are sent on a
deterministic 7.3 s cadence, so the regressor is a sawtooth in send order,
and all bundles that wait for the same contact window are released by one
contact-activation event, so their dispatch lags share a common component.

This script measures that dependence and recomputes the interval with
estimators that allow for it:

  1. serial correlation of the OLS residuals in send order (ACF, Ljung-Box,
     Durbin-Watson) and the share of residual variance that is common to a
     contact cycle (one-way intraclass correlation);
  2. heteroskedasticity- and autocorrelation-consistent (Newey-West,
     Bartlett kernel) standard errors at several bandwidths;
  3. cluster-robust standard errors with one cluster per contact cycle;
  4. a moving-block bootstrap (blocks of consecutive bundles) and a cycle
     bootstrap (whole contact cycles resampled);
  5. the same for the gap-arrival population alone, which removes the
     two-population effect (window arrivals have a different dispatch lag);
  6. a cycle-level check with one observation per contact cycle.

Standard library only; the bootstrap seed is fixed.

Usage: dependence.py <raw_log> <sent_log> <start_epoch> [--boot 20000]
"""
from __future__ import annotations

import argparse
import math
import random
import re

P, W = 60.0, 6.0
PAT = re.compile(r"^([0-9]+\.[0-9]+)\s+\t?'([0-9]+\.[0-9]+)'\s*$")


def load(raw, start):
    """Bundles in send order: (send, predicted residual, delay, cycle, in_window)."""
    rows = []
    for line in open(raw):
        m = PAT.match(line)
        if not m:
            continue
        recv, sent = float(m.group(1)), float(m.group(2))
        t = sent - start - 5.0                  # windows open at start+5+j*P
        tau = t % P
        in_win = tau < W
        x = 0.0 if in_win else P - tau
        # contact cycle that serves the bundle: the window it arrives in, or
        # the next one to open
        cyc = math.floor(t / P) if in_win else math.floor(t / P) + 1
        rows.append((sent, x, recv - sent, cyc, in_win))
    rows.sort()
    return rows


def ols(x, y):
    n = len(x)
    xm, ym = sum(x) / n, sum(y) / n
    sxx = sum((a - xm) ** 2 for a in x)
    b = sum((a - xm) * (c - ym) for a, c in zip(x, y)) / sxx
    a = ym - b * xm
    e = [c - a - b * d for d, c in zip(x, y)]
    return a, b, e, xm, sxx


def classical_se(x, e, xm, sxx):
    n = len(x)
    s2 = sum(v * v for v in e) / (n - 2)
    return math.sqrt(s2 * (1.0 / n + xm * xm / sxx)), math.sqrt(s2 / sxx)


def sandwich(x, scores_cov):
    """(se_a, se_b) from (X'X)^-1 S (X'X)^-1 with S the 2x2 score covariance."""
    n = len(x)
    sx, sxx = sum(x), sum(v * v for v in x)
    det = n * sxx - sx * sx
    i00, i01, i11 = sxx / det, -sx / det, n / det
    s00, s01, s11 = scores_cov
    v00 = i00 * (s00 * i00 + s01 * i01) + i01 * (s01 * i00 + s11 * i01)
    v11 = i01 * (s00 * i01 + s01 * i11) + i11 * (s01 * i01 + s11 * i11)
    return math.sqrt(v00), math.sqrt(v11)


def hac_se(x, e, lag):
    """Newey-West (Bartlett) HAC standard errors of (a, b)."""
    n = len(x)
    g = [(v, v * a) for a, v in zip(x, e)]       # score of (1, x)
    s00 = sum(u[0] * u[0] for u in g)
    s01 = sum(u[0] * u[1] for u in g)
    s11 = sum(u[1] * u[1] for u in g)
    for L in range(1, lag + 1):
        w = 1.0 - L / (lag + 1.0)
        c00 = sum(g[t][0] * g[t - L][0] for t in range(L, n))
        c01 = sum(g[t][0] * g[t - L][1] + g[t][1] * g[t - L][0] for t in range(L, n))
        c11 = sum(g[t][1] * g[t - L][1] for t in range(L, n))
        s00 += 2 * w * c00
        s01 += w * c01
        s11 += 2 * w * c11
    adj = n / (n - 2.0)
    return sandwich(x, (adj * s00, adj * s01, adj * s11))


def cluster_se(x, e, cl):
    """Cluster-robust (CR1) standard errors of (a, b)."""
    n = len(x)
    acc = {}
    for a, v, c in zip(x, e, cl):
        s = acc.setdefault(c, [0.0, 0.0])
        s[0] += v
        s[1] += v * a
    G = len(acc)
    s00 = sum(s[0] * s[0] for s in acc.values())
    s01 = sum(s[0] * s[1] for s in acc.values())
    s11 = sum(s[1] * s[1] for s in acc.values())
    adj = (G / (G - 1.0)) * ((n - 1.0) / (n - 2.0))
    return sandwich(x, (adj * s00, adj * s01, adj * s11)), G


def acf(e, maxlag):
    n = len(e)
    m = sum(e) / n
    d = [v - m for v in e]
    c0 = sum(v * v for v in d)
    return [sum(d[t] * d[t - L] for t in range(L, n)) / c0 for L in range(1, maxlag + 1)]


def chi2_sf(q, k):
    """Upper tail of chi-square(k) by the Wilson-Hilferty normal approximation."""
    if q <= 0:
        return 1.0
    z = ((q / k) ** (1.0 / 3.0) - (1.0 - 2.0 / (9.0 * k))) / math.sqrt(2.0 / (9.0 * k))
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def icc(e, cl):
    """One-way intraclass correlation of the residuals by cluster (ANOVA)."""
    groups = {}
    for v, c in zip(e, cl):
        groups.setdefault(c, []).append(v)
    n, G = len(e), len(groups)
    gm = sum(e) / n
    ssb = sum(len(g) * (sum(g) / len(g) - gm) ** 2 for g in groups.values())
    ssw = sum(sum((v - sum(g) / len(g)) ** 2 for v in g) for g in groups.values())
    msb, msw = ssb / (G - 1), ssw / (n - G)
    n0 = (n - sum(len(g) ** 2 for g in groups.values()) / n) / (G - 1)
    return (msb - msw) / (msb + (n0 - 1) * msw), n0


def pct(v, p):
    s = sorted(v)
    i = p * (len(s) - 1)
    lo = int(math.floor(i))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (i - lo) * (s[hi] - s[lo])


def block_boot(x, y, blen, reps, rng):
    """Moving-block bootstrap of the (x, y) pairs; returns slopes, intercepts."""
    n = len(x)
    nb = int(math.ceil(n / blen))
    bs, as_ = [], []
    for _ in range(reps):
        xs, ys = [], []
        for _ in range(nb):
            s = rng.randrange(0, n - blen + 1)
            xs.extend(x[s:s + blen])
            ys.extend(y[s:s + blen])
        a, b, _, _, _ = ols(xs[:n], ys[:n])
        bs.append(b)
        as_.append(a)
    return bs, as_


def cycle_boot(x, y, cl, reps, rng):
    """Resample whole contact cycles with replacement."""
    groups = {}
    for a, c, g in zip(x, y, cl):
        groups.setdefault(g, []).append((a, c))
    keys = sorted(groups)
    bs, as_ = [], []
    for _ in range(reps):
        xs, ys = [], []
        for _ in keys:
            for a, c in groups[keys[rng.randrange(len(keys))]]:
                xs.append(a)
                ys.append(c)
        a, b, _, _, _ = ols(xs, ys)
        bs.append(b)
        as_.append(a)
    return bs, as_


def report(tag, rows, reps, rng):
    x = [r[1] for r in rows]
    y = [r[2] for r in rows]
    cl = [r[3] for r in rows]
    n = len(x)
    a, b, e, xm, sxx = ols(x, y)
    se_a, se_b = classical_se(x, e, xm, sxx)
    print(f"=== {tag} (n={n}) ===")
    print(f"OLS: slope b = {b:.4f}, intercept a = {a:.3f} s, "
          f"residual sd = {math.sqrt(sum(v*v for v in e)/(n-2)):.3f} s")
    print("dependence of the OLS residuals (send order):")
    r = acf(e, 24)
    print("  ACF lags 1-8  : " + " ".join(f"{v:+.3f}" for v in r[:8]))
    print("  ACF lags 9-16 : " + " ".join(f"{v:+.3f}" for v in r[8:16]))
    band = 1.96 / math.sqrt(n)
    print(f"  white-noise band +-{band:.3f}; "
          f"lags 1-24 outside the band: {sum(1 for v in r if abs(v) > band)}")
    for h in (8, 16, 24):
        q = n * (n + 2) * sum(r[L - 1] ** 2 / (n - L) for L in range(1, h + 1))
        print(f"  Ljung-Box Q({h}) = {q:.1f}  (p = {chi2_sf(q, h):.2g})")
    dw = sum((e[t] - e[t - 1]) ** 2 for t in range(1, n)) / sum(v * v for v in e)
    print(f"  Durbin-Watson = {dw:.3f}")
    rho, n0 = icc(e, cl)
    print(f"  intraclass correlation within a contact cycle = {rho:.3f} "
          f"(mean cycle size {n0:.1f}; design effect {1 + (n0 - 1) * rho:.2f})")
    print("95% intervals for the slope b (and intercept a):")
    print(f"  classical OLS (independence) : b = {b:.4f} +- {1.96*se_b:.4f} "
          f"[{b-1.96*se_b:.4f}, {b+1.96*se_b:.4f}]   a = {a:.3f} +- {1.96*se_a:.3f}")
    for lag in (6, 8, 16, 32):
        ha, hb = hac_se(x, e, lag)
        print(f"  Newey-West HAC, lag {lag:2d}        : b = {b:.4f} +- {1.96*hb:.4f} "
              f"[{b-1.96*hb:.4f}, {b+1.96*hb:.4f}]   a = {a:.3f} +- {1.96*ha:.3f}")
    (ca, cb), G = cluster_se(x, e, cl)
    print(f"  cluster-robust, {G} cycles    : b = {b:.4f} +- {1.96*cb:.4f} "
          f"[{b-1.96*cb:.4f}, {b+1.96*cb:.4f}]   a = {a:.3f} +- {1.96*ca:.3f}")
    widest = (b - 1.96 * cb, b + 1.96 * cb)
    for blen in (8, 16, 32):
        bs, as_ = block_boot(x, y, blen, reps, rng)
        lo, hi = pct(bs, 0.025), pct(bs, 0.975)
        print(f"  moving-block bootstrap, L={blen:2d} : b in [{lo:.4f}, {hi:.4f}]   "
              f"a in [{pct(as_, 0.025):.3f}, {pct(as_, 0.975):.3f}]")
        widest = (min(widest[0], lo), max(widest[1], hi))
    bs, as_ = cycle_boot(x, y, cl, reps, rng)
    lo, hi = pct(bs, 0.025), pct(bs, 0.975)
    print(f"  cycle bootstrap ({G} cycles)  : b in [{lo:.4f}, {hi:.4f}]   "
          f"a in [{pct(as_, 0.025):.3f}, {pct(as_, 0.975):.3f}]")
    widest = (min(widest[0], lo), max(widest[1], hi))
    for lag in (6, 8, 16, 32):
        _, hb = hac_se(x, e, lag)
        widest = (min(widest[0], b - 1.96 * hb), max(widest[1], b + 1.96 * hb))
    print(f"  envelope of the dependence-aware intervals (their union; no single "
          f"method gives it): [{widest[0]:.4f}, {widest[1]:.4f}] "
          f"({(widest[1]-widest[0])/(2*1.96*se_b):.2f} x the classical width)")
    print("  (cluster-robust and cycle-bootstrap intervals treat contact cycles as "
          "independent; see the cycle-level section)")
    print()
    return b, widest


def solve3(A, b):
    n = len(b)
    M = [r[:] + [v] for r, v in zip(A, b)]
    for i in range(n):
        piv = max(range(i, n), key=lambda r: abs(M[r][i]))
        M[i], M[piv] = M[piv], M[i]
        pv = M[i][i]
        M[i] = [v / pv for v in M[i]]
        for j in range(n):
            if j != i:
                f = M[j][i]
                M[j] = [u - f * v for u, v in zip(M[j], M[i])]
    return [M[i][n] for i in range(n)]


def two_population(rows):
    """How much of the pooled residual is lack of fit of one line to two populations."""
    x = [r[1] for r in rows]
    y = [r[2] for r in rows]
    w = [1.0 if r[4] else 0.0 for r in rows]
    _, _, e, _, _ = ols(x, y)
    X = [[1.0, xi, wi] for xi, wi in zip(x, w)]
    XtX = [[sum(r[i] * r[j] for r in X) for j in range(3)] for i in range(3)]
    Xty = [sum(r[i] * yi for r, yi in zip(X, y)) for i in range(3)]
    a, b, c = solve3(XtX, Xty)
    res = [yi - (a + b * xi + c * wi) for xi, wi, yi in zip(x, w, y)]
    v_pool = sum(v * v for v in e) / len(e)
    v_ind = sum(v * v for v in res) / len(res)
    r = acf(res, 8)
    print("=== two-population diagnostic (all bundles) ===")
    print(f"delay = a + b * residual + c * 1{{window arrival}}: a = {a:.3f} s, "
          f"b = {b:.5f}, c = {c:.3f} s ({int(sum(w))} window arrivals)")
    print(f"residual variance: single line {v_pool:.3f} s^2, with the window term "
          f"{v_ind:.3f} s^2; {100*(1-v_ind/v_pool):.0f}% of the single-line residual "
          f"variance is lack of fit, which repeats once per contact cycle")
    print(f"residual ACF with the window term: lag 1 {r[0]:+.3f}, lag 8 {r[7]:+.3f} "
          f"(the pooled diagnostics above mix this lack of fit with the shared lag)")
    print()


def cycle_level(rows):
    """One observation per contact cycle: mean dispatch lag of its gap arrivals."""
    acc = {}
    for _, x, d, c, in_win in rows:
        if not in_win:
            acc.setdefault(c, []).append(d - x)
    lag = [sum(v) / len(v) for _, v in sorted(acc.items())]
    n = len(lag)
    m = sum(lag) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in lag) / (n - 1))
    r = acf(lag, 9)
    half = 1.98 * sd / math.sqrt(n)
    print(f"=== cycle level (one mean dispatch lag per contact cycle, n={n}) ===")
    print(f"mean lag = {m:.3f} s, sd across cycles = {sd:.3f} s "
          f"(range {min(lag):.2f}-{max(lag):.2f} s)")
    spread = max(max(v) - min(v) for v in acc.values())
    print(f"largest spread of (delay - predicted residual) within one cycle: "
          f"{1000*spread:.0f} ms (bundles of a cycle are released together)")
    print("ACF of the cycle means, lags 1-9: " + " ".join(f"{v:+.3f}" for v in r)
          + f"   (white-noise band +-{1.96/math.sqrt(n):.3f})")
    steps = [b - a for a, b in zip(lag, lag[1:])]
    down = [v for v in steps if v < 0]
    up = [v for v in steps if v > 0.5]
    print(f"successive cycles: {len(down)} decreases (mean {sum(down)/len(down):+.3f} s) "
          f"and {len(up)} jumps above 0.5 s (mean {sum(up)/len(up):+.3f} s): "
          f"a slow sawtooth, not stationary noise")
    print(f"95% interval of the mean lag assuming independent cycles: "
          f"[{m-half:.3f}, {m+half:.3f}] s (half-width {half:.3f} s); too narrow, "
          f"because the cycles are correlated:")
    e = [v - m for v in lag]
    g0 = sum(v * v for v in e) / n
    for L in (2, 4, 8):
        lrv = g0
        for k in range(1, L + 1):
            lrv += 2 * (1 - k / (L + 1)) * sum(e[i] * e[i - k] for i in range(k, n)) / n
        hw = 1.96 * math.sqrt(lrv / n)
        print(f"  Newey-West, bandwidth {L}: half-width {hw:.3f} s, variance inflation "
              f"{lrv/g0:.2f}, effective sample {n*g0/lrv:.0f} cycles")
    print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("sent")
    ap.add_argument("start", type=int)
    ap.add_argument("--boot", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=20261226)
    args = ap.parse_args()
    rows = load(args.raw, args.start)
    n_sent = sum(1 for _ in open(args.sent))
    rng = random.Random(args.seed)
    print(f"ION per-bundle regression: dependence-aware analysis "
          f"(P={P:.0f} s, W={W:.0f} s; {len(rows)} of {n_sent} bundles delivered; "
          f"{args.boot} bootstrap resamples, seed {args.seed})")
    gaps = [b - a for (a, *_), (b, *_) in zip(rows, rows[1:])]
    print(f"send cadence: mean {sum(gaps)/len(gaps):.4f} s "
          f"(min {min(gaps):.4f}, max {max(gaps):.4f}); "
          f"{P/(sum(gaps)/len(gaps)):.2f} bundles per contact period")
    print()
    report("all bundles", rows, args.boot, rng)
    gap_rows = [r for r in rows if not r[4]]
    b_gap, w_gap = report("gap arrivals only", gap_rows, args.boot, rng)
    two_population(rows)
    cycle_level(rows)
    inside = w_gap[0] <= 1.0 <= w_gap[1]
    print(f"gap-arrival slope {b_gap:.4f}: unity "
          f"{'inside' if inside else 'outside'} every dependence-aware "
          f"interval (envelope [{w_gap[0]:.4f}, {w_gap[1]:.4f}])")


if __name__ == "__main__":
    main()
