#!/bin/bash
# Heterogeneous chain, relay-battery sweep over independent seeds.
# For each seed: regenerate the contact plan (make_hetero_scenario.py --seed),
# then run dtnsim once with relay energy off and once per battery capacity B
# with a finite battery at the UAV (node 2) and LEO (node 3) relays
# (harvest 0.02 copies/s, per-copy cost 1, battery initially full).
# Runs of one seed share the plan and run in parallel; seeds run in sequence
# because the generator rewrites contactPlan/hetero.txt and hetero.ini.
#
# Output: results/hetero_battery_raw.csv
#   seed,B,generated,delivered,opaoi,delay_mean        (B=inf: energy off)
# then results/hetero_battery_seeds.csv via hetero_battery_aggregate.py.
#
# Usage: ./run_hetero_battery.sh            (seeds 1..10)
#        SEEDS="7" ./run_hetero_battery.sh  (the single seed of the R1 figure)
set -eo pipefail  # fail fast; -u is enabled only after setenv (it reads unset vars)
OMNETPP_HOME="${OMNETPP_HOME:-$HOME/omnetpp-5.7.1}"
DTNSIM_ROOT="${DTNSIM_ROOT:-$HOME/dtnsim/dtnsim}"
source "$OMNETPP_HOME/setenv" -f >/dev/null 2>&1 \
  || { echo "error: cannot source $OMNETPP_HOME/setenv (set OMNETPP_HOME)" >&2; exit 1; }
set -u
cd "$(dirname "$0")" || exit 1
BIN="$DTNSIM_ROOT/dtnsim"
NED="$DTNSIM_ROOT/src:$DTNSIM_ROOT"
[ -x "$BIN" ] || { echo "error: dtnsim binary not found at $BIN (set DTNSIM_ROOT)" >&2; exit 1; }
SEEDS="${SEEDS:-1 2 3 4 5 6 7 8 9 10}"
BS="${BS:-4 8 16 32 64}"
HARVEST="${HARVEST:-0.02}"
OUT="${OUT:-results/hetero_battery_raw.csv}"
mkdir -p results

echo "seed,B,generated,delivered,opaoi,delay_mean" > "$OUT"
for SD in $SEEDS; do
  GEN=$(python3 make_hetero_scenario.py --seed "$SD" | awk '/updates;/{print $2}')
  pids=()
  rd="hb_${SD}_inf"; mkdir -p "$rd"
  $BIN -u Cmdenv -n "$NED" -f hetero.ini "--seed-0-mt=$SD" \
    --result-dir="$rd" >/dev/null 2>&1 &
  pids+=($!)
  for B in $BS; do
    rd="hb_${SD}_${B}"; mkdir -p "$rd"
    $BIN -u Cmdenv -n "$NED" -f hetero.ini "--seed-0-mt=$SD" \
      '--dtnsim.node[2..3].energy.enable=true' \
      "--dtnsim.node[2..3].energy.batteryCapacity=$B" \
      "--dtnsim.node[2..3].energy.batteryInit=$B" \
      "--dtnsim.node[2..3].energy.harvestRate=$HARVEST" \
      --result-dir="$rd" >/dev/null 2>&1 &
    pids+=($!)
  done
  for p in "${pids[@]}"; do wait "$p"; done
  for B in inf $BS; do
    rd="hb_${SD}_${B}"
    O=$(python3 aoi_from_vec.py "$rd/General-#0.vec" --dest 4 --warmup-frac 0.1 --cluster-gap 600)
    DEL=$(echo "$O" | awk '/deliveries in vector/{print $4}')
    DLY=$(echo "$O" | awk '/mean delivery delay/{print $5}')
    OPA=$(echo "$O" | awk '/mean PAoI \(per-outage\)/{print $4}')
    echo "$SD,$B,$GEN,$DEL,$OPA,$DLY" | tee -a "$OUT"
  done
done
echo "raw done -> $OUT"
python3 hetero_battery_aggregate.py "$OUT"
