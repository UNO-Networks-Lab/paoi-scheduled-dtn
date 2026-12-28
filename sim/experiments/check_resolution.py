#!/usr/bin/env python3
"""Resolution of the recorded experiments: which reported differences the
seed counts can and cannot resolve.

Seed counts were not set by a power analysis. This script does the
after-the-fact equivalent that does not depend on the observed effect: a
SENSITIVITY analysis. For the comparisons between two schemes for which
across-seed intervals or per-seed values are recorded, it reads the
recorded means and 95% half-widths and reports

  * the observed difference, in percent of the second-named (reference)
    scheme, and its standard error (Welch, unpaired, from the two recorded
    half-widths with pooled degrees of freedom 2n-2; where the two arms
    share seeds this is conservative if the arms are positively
    correlated across seeds; paired per-seed differences where the raw
    per-seed rows exist),
  * the minimum detectable difference (MDD) of that design at a two-sided
    5% level and 80% power,  MDD = (t_.975 + t_.80) * SE_diff,
  * a verdict: RESOLVED if the 95% interval of the difference excludes
    zero, UNRESOLVED otherwise.

No multiplicity adjustment is applied. Not covered, because only means
are recorded: the prediction-error experiment (robust_kstar.csv) and the
experiments listed as means-only in VALIDATION.md. The delivery-versus-
copies illustration (e_rucop.py) is an exact computation, not a sample.

No simulation is run: the inputs are the CSV files under results/ and
tier2/results/.

    python3 experiments/check_resolution.py
"""
from __future__ import annotations

import csv
import math
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R1 = os.path.join(HERE, "results")
R2 = os.path.join(HERE, "tier2", "results")

# two-sided 97.5% and one-sided 80% Student-t quantiles
T975 = {2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306,
        9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 14: 2.145, 16: 2.120,
        18: 2.101, 19: 2.093, 22: 2.074, 38: 2.024}
T80 = {2: 1.061, 3: 0.978, 4: 0.941, 5: 0.920, 6: 0.906, 7: 0.896, 8: 0.889,
       9: 0.883, 10: 0.879, 11: 0.876, 12: 0.873, 14: 0.868, 16: 0.865,
       18: 0.862, 19: 0.861, 22: 0.858, 38: 0.851}


def tq(table, df):
    keys = sorted(table)
    best = max((k for k in keys if k <= df), default=keys[0])
    return table[best]


def rows(path):
    return list(csv.DictReader(open(path)))


def unpaired(name, m1, h1, m2, h2, n, label1, label2):
    """Two arms recorded as mean and 95% half-width over n seeds each."""
    se1, se2 = h1 / tq(T975, n - 1), h2 / tq(T975, n - 1)
    se = math.hypot(se1, se2)
    df = 2 * n - 2
    d = m1 - m2
    half = tq(T975, df) * se
    mdd = (tq(T975, df) + tq(T80, df)) * se
    ref = m2          # differences are relative to the second (reference) arm
    verdict = "RESOLVED" if abs(d) > half else "UNRESOLVED"
    print(f"{name:<46} {label1}={m1:.4f} {label2}={m2:.4f}  "
          f"diff {100*d/ref:+6.2f}% +- {100*half/ref:.2f}%  "
          f"MDD {100*mdd/ref:.2f}%  n={n}  {verdict}")
    return verdict


def paired(name, diffs, ref, unit="%"):
    n = len(diffs)
    m = sum(diffs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in diffs) / (n - 1))
    se = sd / math.sqrt(n)
    half = tq(T975, n - 1) * se
    mdd = (tq(T975, n - 1) + tq(T80, n - 1)) * se
    verdict = "RESOLVED" if abs(m) > half else "UNRESOLVED"
    print(f"{name:<46} paired diff {100*m/ref:+6.2f}% +- {100*half/ref:.2f}%  "
          f"MDD {100*mdd/ref:.2f}%  n={n}  {verdict}")
    return verdict


def main():
    print("Sensitivity (resolution) of the recorded comparisons; "
          "two-sided 5% level, 80% power\n")

    print("-- matched-budget baselines (Tier 1, q=2/3, B=12, K_max=3) --")
    b = {float(r["eta"]): r for r in rows(os.path.join(R1, "baselines_paoi.csv"))}
    for eta in (2.0, 2.5, 3.0):
        r = b[eta]
        unpaired(f"set-point vs single-copy CGR, eta={eta}",
                 float(r["kstar_mean"]), float(r["kstar_ci"]),
                 float(r["ea_mean"]), float(r["ea_ci"]), 10, "rule", "k=1")
    r = b[2.0]
    unpaired("set-point vs delivery-max, eta=2.0",
             float(r["kstar_mean"]), float(r["kstar_ci"]),
             float(r["rucop_mean"]), float(r["rucop_ci"]), 10, "rule", "k=3")

    for eta in (0.5, 1.0):
        r = b[eta]
        unpaired(f"delivery-max vs set-point, eta={eta}",
                 float(r["rucop_mean"]), float(r["rucop_ci"]),
                 float(r["kstar_mean"]), float(r["kstar_ci"]), 10, "k=3", "rule")

    print("\n-- partial-firing rules vs the fixed set-point (same harness) --")
    a = {float(r["eta"]): r for r in rows(os.path.join(R1, "baselines_adaptive.csv"))}
    for eta, col, lab in ((1.0, "greedy", "greedy"), (2.0, "floorg", "floor-greedy"),
                          (2.5, "floorg", "floor-greedy"), (3.0, "greedy", "greedy"),
                          (3.0, "thresh", "earliest-K"), (4.0, "greedy", "greedy")):
        r = a[eta]
        unpaired(f"{lab} vs set-point, eta={eta}",
                 float(r[f"{col}_mean"]), float(r[f"{col}_ci"]),
                 float(r["kstar_mean"]), float(r["kstar_ci"]), 10, lab[:6], "rule")

    print("\n-- route sets (two-route plan) --")
    for r in rows(os.path.join(R1, "routeset_phase.csv")):
        q = float(r["q"])
        unpaired(f"k=2 vs single copy, q={q:.2f}, {r['phase_set']}",
                 float(r["k2_mean"]), float(r["k2_ci"]),
                 float(r["ea1_mean"]), float(r["ea1_ci"]), 10, "k=2", "k=1")

    print("\n-- CGR-family instance (single-hop diamond, K_max=4, B=12) --")
    c = {float(r["eta"]): r for r in rows(os.path.join(R1, "cgr_family.csv"))}
    for eta in (1.0, 2.0, 3.0):
        r = c[eta]
        unpaired(f"degree rule vs E-CGR-style rule, eta={eta}",
                 float(r["ours_mean"]), float(r["ours_ci"]),
                 float(r["ecgr_res0_mean"]), float(r["ecgr_res0_ci"]), 10, "rule", "ecgr")
    for eta in (1.0, 2.0, 2.5, 3.0, 4.0):
        r = c[eta]
        unpaired(f"phase-aware placement vs degree rule, eta={eta}",
                 float(r["ours_joint_mean"]), float(r["ours_joint_ci"]),
                 float(r["ours_mean"]), float(r["ours_ci"]), 10, "place", "rule")
    for eta in (1.0, 2.0, 2.5, 3.0):
        r = c[eta]
        unpaired(f"RUCoP-style set + cap vs degree rule, eta={eta}",
                 float(r["rucop_cap_mean"]), float(r["rucop_cap_ci"]),
                 float(r["ours_mean"]), float(r["ours_ci"]), 10, "rucop", "rule")

    r = c[0.5]
    unpaired("RUCoP-style rule vs E-CGR-style rule, eta=0.5",
             float(r["rucop_mean"]), float(r["rucop_ci"]),
             float(r["ecgr_res0_mean"]), float(r["ecgr_res0_ci"]), 10, "rucop", "ecgr")

    print("\n-- bursty route faults (E19): single copy vs the best degree --")
    for r in rows(os.path.join(R1, "e19_bursty_faults.csv")):
        ko = r["k_opt"]
        unpaired(f"k=1 vs k={ko}, eta={r['eta']}, rho={r['rho']}",
                 float(r["paoi_k1"]), float(r["ci_k1"]),
                 float(r[f"paoi_k{ko}"]), float(r[f"ci_k{ko}"]), 10, "k=1", f"k={ko}")

    print("\n-- bursty route faults (E19), eta=3: k=2 vs k=3 --")
    for r in rows(os.path.join(R1, "e19_bursty_faults.csv")):
        if float(r["eta"]) == 3.0:
            unpaired(f"k=2 vs k=3, rho={r['rho']}",
                     float(r["paoi_k2"]), float(r["ci_k2"]),
                     float(r["paoi_k3"]), float(r["ci_k3"]), 10, "k=2", "k=3")

    p = os.path.join(R1, "e21_estimator_raw.csv")
    if os.path.exists(p):
        print("\n-- bursty harvest, eta=3: best fixed degree vs the rule's k=3 "
              "(paired per seed; E21 seeds, E15's process) --")
        raw = [r for r in rows(p) if r["scenario"] == "B"
               and float(r["gamma"]) == 0.05 and float(r["band"]) == 0.1]
        for dwell in sorted({float(r["param"]) for r in raw}):
            cell = [r for r in raw if float(r["param"]) == dwell]
            d = [float(r["paoi_best_fixed"]) - float(r["paoi_known"]) for r in cell]
            ref = sum(float(r["paoi_known"]) for r in cell) / len(cell)
            if any(abs(x) > 0 for x in d):
                paired(f"best fixed degree vs k=3, dwell {dwell:g}", d, ref)
                # the same difference on E15's basis: excess of k=3 over the winner
                win = sum(float(r["paoi_best_fixed"]) for r in cell) / len(cell)
                paired(f"  k=3 vs best fixed degree (E15 basis), dwell {dwell:g}",
                       [-x for x in d], win)
            else:
                print(f"{'best fixed degree vs k=3, dwell %g' % dwell:<46} "
                      "best fixed degree is k=3 (no difference)")

    p = os.path.join(R1, "policy_sweep_ci.csv")
    if os.path.exists(p):
        print("\n-- policy sweep (Fig. 11): optimum vs runner-up degree "
              "(paired per seed, recorded margin and half-width) --")
        for r in rows(p):
            n = int(r["n_seeds"])
            m, h = float(r["margin_pct"]), float(r["margin_ci95_pct"])
            se = h / tq(T975, n - 1)
            mdd = (tq(T975, n - 1) + tq(T80, n - 1)) * se
            print(f"{'runner-up k=%s vs optimum k=%s, eta=%s' % (r['runner_up'], r['k_opt'], r['eta']):<46} "
                  f"paired diff {m:+6.2f}% +- {h:.2f}%  MDD {mdd:.2f}%  n={n}  "
                  f"{'RESOLVED' if abs(m) > h else 'UNRESOLVED'}")

    p = os.path.join(R1, "e21_estimator.csv")
    if os.path.exists(p):
        print("\n-- estimator-driven rule vs the rule with eta known "
              "(E21, stationary harvest; paired per seed, recorded) --")
        for r in rows(p):
            if r["scenario"] != "A" or float(r["gamma"]) != 0.05 or float(r["band"]) != 0.1:
                continue
            n = int(r["n_seeds"])
            m, h = float(r["cost_vs_known_pct"]), float(r["cost_vs_known_ci95"])
            if h == 0.0:
                continue
            se = h / tq(T975, n - 1)
            mdd = (tq(T975, n - 1) + tq(T80, n - 1)) * se
            print(f"{'estimator vs known eta, eta=%s' % r['param']:<46} "
                  f"paired diff {m:+6.2f}% +- {h:.2f}%  MDD {mdd:.2f}%  n={n}  "
                  f"{'RESOLVED' if abs(m) > h else 'UNRESOLVED'}")

    print("\n-- Tier-2 atomic all-or-nothing experiment (paired per seed) --")
    raw = rows(os.path.join(R2, "r3_atomic_raw.csv"))
    at = {(float(r["eta"]), int(r["k"]), int(r["seed"])): float(r["paoi"]) for r in raw}
    seeds = sorted({int(r["seed"]) for r in raw})
    for eta in sorted({float(r["eta"]) for r in raw}):
        for k in (2, 3):
            d = [at[(eta, k, s)] - at[(eta, 1, s)] for s in seeds]
            ref = sum(at[(eta, 1, s)] for s in seeds) / len(seeds)
            paired(f"k={k} vs k=1, eta={eta}", d, ref)

    p = os.path.join(R2, "r3_cgr_control_raw.csv")
    if os.path.exists(p):
        print("\n-- two-relay controlled comparison, same router "
              "(paired per seed) --")
        raw = rows(p)
        tc = {(r["cap"], r["eta_g"], r["strategy"], int(r["seed"])): float(r["paoi"])
              for r in raw}
        seeds = sorted({int(r["seed"]) for r in raw})
        for cap in ("5", "32"):
            for eg in sorted({r["eta_g"] for r in raw}, key=float):
                if not all((cap, eg, st, s) in tc for st in ("kc1", "kc2") for s in seeds):
                    continue
                d = [tc[(cap, eg, "kc2", s)] - tc[(cap, eg, "kc1", s)] for s in seeds]
                ref = sum(tc[(cap, eg, "kc1", s)] for s in seeds) / len(seeds)
                paired(f"k=2 vs k=1, battery {cap}, eta_g={eg}", d, ref)

    print("\n-- unified Tier-2 experiment (E16; paired per seed) --")
    raw = rows(os.path.join(R2, "e16_unified_raw.csv"))
    by = {}
    for r in raw:
        by[(float(r["eta"]), int(r["k"]), int(r["seed"]))] = float(r["paoi_per"])
    seeds = sorted({int(r["seed"]) for r in raw})
    for eta, k_hi, k_lo in ((1.0, 2, 1), (1.0, 3, 1), (2.0, 3, 2), (2.0, 2, 1),
                            (3.0, 2, 1), (3.0, 3, 2), (6.0, 2, 1), (6.0, 3, 2)):
        d = [by[(eta, k_hi, s)] - by[(eta, k_lo, s)] for s in seeds]
        ref = sum(by[(eta, k_lo, s)] for s in seeds) / len(seeds)
        paired(f"k={k_hi} vs k={k_lo}, eta={eta}", d, ref)

    p = os.path.join(R2, "hetero_battery_raw.csv")
    if os.path.exists(p):
        print("\n-- heterogeneous chain, relay battery (paired per seed) --")
        raw = rows(p)
        hb = {(r["B"], int(r["seed"])): float(r["opaoi"]) for r in raw}
        seeds = sorted({int(r["seed"]) for r in raw})
        ref = sum(hb[("inf", s)] for s in seeds) / len(seeds)
        for B in ("4", "8", "16", "32", "64"):
            d = [hb[(B, s)] - hb[("inf", s)] for s in seeds]
            paired(f"battery {B} vs energy-unconstrained", d, ref)


if __name__ == "__main__":
    main()
