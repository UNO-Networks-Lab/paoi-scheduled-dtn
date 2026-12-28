# ION cross-check — residual law in the reference Bundle Protocol implementation

**Status: completed.** A two-node ION-DTN 4.1.4 (BPv7) run over a
scheduled ON/OFF contact plan reproduces the Result-1 residual-wait law
per bundle; recorded output in `results.txt`. The manuscript reports
this as a reference-implementation cross-check (flight-software
lineage), not a sweep.

## What was run

Two ION nodes on one host (UDP convergence layer, loopback), contact
plan = one W=6 s window per P=60 s period (δ=0.10, scaled so a
~1000-bundle run fits in two hours of wall clock; the law is scale-free in
G²/2P). `bpsource` sends a timestamped bundle every 7.3 s
(incommensurate with P → phase-mixed arrivals); `bpsink` logs receive
epochs. 120 periods (two hours) → 974 bundles.

## Recorded outcome (`results.txt`)

- **974/974 delivered, zero loss** (store-and-forward over 54 s gaps).
- Mean delay 26.65 s = predicted residual (24.34 s realized-phase mean;
  closed form G²/2P = 24.30 s) **+ a measured dispatch lag of
  2.50 ± 0.51 s** — the model's per-segment service term T_s.
- Delay histogram: ≈δ atom near 0 + uniform slab over (0, G] — the
  mixed residual law; max 57.1 s ≈ G.
- **Non-circular per-bundle check:** regressing measured delay on the
  per-bundle *predicted* residual (from each bundle's send phase) gives
  slope 1.016 (law exact iff 1; tolerance 0.05) with intercept 1.92 s.
  The 1.6% excess over 1 is a two-population effect: window arrivals are
  dispatched after 0.55 s, gap arrivals after 2.50 s, and regressing
  across both adds p_w·Δlag·E[R]/Var(R) ≈ 0.016 to the slope. At
  operational periods (P ≈ 5.7×10³ s) that lag is ~0.04% of the period.
- **The bundles are not independent observations** (`dependence.py`,
  output in `results_dependence.txt`). The regression residuals are
  serially correlated (autocorrelation 0.39 at lag 1 and 0.71 at lag 8,
  the number of bundles per contact cycle; Durbin–Watson 1.2; intraclass
  correlation within a cycle 0.34). These pooled figures mix two things:
  47% of the single-line residual variance is the lack of fit of one
  line to two populations (window and gap arrivals), which repeats once
  per cycle; the rest is the activation lag shared by the bundles that
  wait for one window. With a window-arrival indicator the slope is
  0.9997 and the indicator −1.96 s.
- Dependence-aware 95% intervals for the slope: Newey–West HAC (lags
  6–32), cluster-robust by contact cycle, moving-block bootstrap (blocks
  of 8/16/32) and cycle bootstrap (20,000 resamples). The nine intervals
  all lie within [1.0131, 1.0187]; the narrowest is [1.0141, 1.0178]
  (cycle bootstrap) and none is wider than the classical
  [1.0132, 1.0188]. The intercept's half-width grows from 0.08 s to as
  much as 0.13 s.
- For gap arrivals only (n = 879) the slope is 0.9997 and every interval
  contains 1. This is close to an identity: ION releases the bundles that
  wait for one window together (delay minus predicted residual agrees to
  22 ms within a cycle), so inside a cycle the delay is the predicted
  residual plus one constant. The check is that windows open when the
  plan says and that the lag does not vary with the residual.
- The sample that informs the lag is the 120 cycles (mean 2.51 s, sd
  0.51 s), and consecutive cycles are dependent: the per-cycle lag is a
  slow sawtooth (typically −0.16 s per cycle, reset by about +1 s;
  autocorrelation 0.52 at lag 1, −0.39 at lag 9). The cluster-robust and
  cycle-bootstrap intervals treat cycles as independent, which is
  adequate for the slope but too narrow for the lag: a Newey–West
  interval for the mean lag is 2.51 ± 0.14 s (about 50 effective
  cycles), against ± 0.09 s under independence.
- This is **one run of one contact plan on one host**: a descriptive
  cross-check, not an inferential validation of the model.

## Files

- `gen_plan.py` — emits the `ionadmin` contact-plan commands for a
  given start epoch and period count.
- `node1/`, `node2/` — complete ION config sets (`.ionconfig`,
  `.ionrc`, `.ionsecrc`, `.bprc`, `.ipnrc`): two ipn nodes, UDP
  in/outducts on 127.0.0.1:5551/5552, no crypto.
- `start_ion.sh` / `stop_ion.sh` — bring the pair up (loads
  `global.ionrc` written by `gen_plan.py`) and stop it gracefully
  (node-scoped; no `killm`).
- `run_capture.sh <n_periods> <raw_log> <results_file>` — one full
  experiment: generate plan → start ION → capture `bpsink` with receive
  timestamps → drive `bpsource` on the 7.3 s cadence → stop →
  `summarize.py`.
- `summarize.py` — delay statistics, histogram, phase-decomposition,
  and the per-bundle regression; writes `results.txt`.
- `dependence.py <raw_log> <sent_log> <start_epoch>` — dependence-aware
  analysis of that regression (residual autocorrelation, Ljung–Box,
  Durbin–Watson, intraclass correlation, Newey–West, cluster-robust,
  moving-block and cycle bootstrap; stdlib only). The recorded run is
  reproduced with
  `python3 dependence.py data/delays_raw.log data/delays_raw_sent.log 1783303657`.
- `data/` — the raw per-bundle receive and send logs of the recorded
  run; `results_dependence.txt` — the recorded analysis output.
- `run_bping_smoke.sh` — optional: ION's own `bping` regression test as
  an install sanity check.
- `results.txt` — the recorded run backing the manuscript's numbers.

## Reproducing

ION-DTN 4.1.4 (tag `ion-open-source-4.1.4`,
github.com/nasa-jpl/ION-DTN), default autotools build, BPv7:

```bash
git clone https://github.com/nasa-jpl/ION-DTN.git ~/src/ION-DTN
cd ~/src/ION-DTN && git checkout ion-open-source-4.1.4
autoreconf -fi && ./configure --prefix=/usr/local
make -j"$(nproc)" && sudo make install && sudo ldconfig
```

Then, from this directory (needs ~2 h wall clock for 120 periods —
the contact plan runs in real time):

```bash
./run_capture.sh 120 delays_raw.log results.txt
```

The scripts are path-relative (`ION_NODE_LIST_DIR` is set to this
directory) and stop only their own two nodes. A short smoke run first:
`./run_capture.sh 5 smoke_raw.log smoke_results.txt`.
