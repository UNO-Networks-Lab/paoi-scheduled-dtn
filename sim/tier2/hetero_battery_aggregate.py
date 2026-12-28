#!/usr/bin/env python3
"""Aggregate the heterogeneous-chain relay-battery sweep over seeds.

Input : results/hetero_battery_raw.csv (seed,B,generated,delivered,opaoi,delay_mean)
Output: results/hetero_battery_seeds.csv with, per battery capacity B,
        the across-seed mean and 95% Student-t half-width of
          - mean OPAoI in LEO periods (P = 5736 s),
          - the delivered fraction,
          - the per-seed ratio of OPAoI to the same seed's energy-off run,
        and the across-seed minimum and maximum of that ratio.
Each seed has its own realized contact plan, so the ratio is paired.

    python3 hetero_battery_aggregate.py [results/hetero_battery_raw.csv]
"""
from __future__ import annotations

import csv
import math
import os
import sys

P_LEO = 5736.0
T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447,
        7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179,
        14: 2.145, 19: 2.093}


def mean_ci(v):
    n = len(v)
    m = sum(v) / n
    if n < 2:
        return m, float("nan")
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1))
    t = T975.get(n - 1, 1.96)
    return m, t * sd / math.sqrt(n)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    raw = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        here, "results", "hetero_battery_raw.csv")
    rows = list(csv.DictReader(open(raw)))
    by = {}
    for r in rows:
        by.setdefault(r["B"], {})[int(r["seed"])] = r
    base = by["inf"]
    order = sorted((b for b in by if b != "inf"), key=float) + ["inf"]
    out = []
    print("B     n  OPAoI/P (mean +- 95% CI)   delivered frac        "
          "ratio to energy-off (mean +- CI; min..max)")
    for b in order:
        seeds = sorted(by[b])
        op = [float(by[b][s]["opaoi"]) / P_LEO for s in seeds]
        fr = [float(by[b][s]["delivered"]) / float(by[b][s]["generated"])
              for s in seeds]
        ra = [float(by[b][s]["opaoi"]) / float(base[s]["opaoi"]) for s in seeds]
        m_op, h_op = mean_ci(op)
        m_fr, h_fr = mean_ci(fr)
        m_ra, h_ra = mean_ci(ra)
        print(f"{b:>4} {len(seeds):2d}  {m_op:7.3f} +- {h_op:6.3f}       "
              f"{m_fr:.3f} +- {h_fr:.3f}     "
              f"{m_ra:6.2f} +- {h_ra:5.2f}  ({min(ra):.2f}..{max(ra):.2f})")
        out.append(dict(B=b, n_seeds=len(seeds),
                        opaoi_P_mean=round(m_op, 4), opaoi_P_ci95=round(h_op, 4),
                        opaoi_P_min=round(min(op), 4), opaoi_P_max=round(max(op), 4),
                        delivered_frac_mean=round(m_fr, 4),
                        delivered_frac_ci95=round(h_fr, 4),
                        ratio_mean=round(m_ra, 3), ratio_ci95=round(h_ra, 3),
                        ratio_min=round(min(ra), 3), ratio_max=round(max(ra), 3)))
    dst = os.path.join(os.path.dirname(raw), "hetero_battery_seeds.csv")
    with open(dst, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    print(f"-> wrote {os.path.relpath(dst, os.path.dirname(here))}")


if __name__ == "__main__":
    main()
