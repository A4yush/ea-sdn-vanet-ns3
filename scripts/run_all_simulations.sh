#!/bin/bash
# Run all VANET Random Waypoint simulations: 27 junction + 9 corridor = 36 total, all 300 s
#
# Prerequisites: copy the three .cc files to ns-3.41/scratch/ and rebuild:
#   cp aodv_vanet.cc sdn_vanet.cc energy_aware_sdn_vanet.cc ~/ns-allinone-3.41/ns-3.41/scratch/
#   cd ~/ns-allinone-3.41/ns-3.41
#   ./ns3 clean && ./ns3 configure --build-profile=optimized && ./ns3 build

# Usage: ./run_all_simulations.sh [path-to-ns-3.41]

NS3_DIR="${1:-$HOME/ns-allinone-3.41/ns-3.41}"
RESULTS_DIR="$(pwd)/results"
mkdir -p "$RESULTS_DIR"

JUNCTIONS=("kalanki" "maharajgunj" "koteshwor")
DENSITIES=("low" "medium" "high")
PROTOCOLS=("aodv_vanet" "sdn_vanet" "energy_aware_sdn_vanet")
SIM_TIME_JUNCTION=300 # seconds
SIM_TIME_CORRIDOR=300 # seconds
BATTERY_J=15 # J
SEED=1       # same seed for every run (matches the program default)

cd "$NS3_DIR"

total=$((${#JUNCTIONS[@]} * ${#DENSITIES[@]} * ${#PROTOCOLS[@]} + ${#DENSITIES[@]} * ${#PROTOCOLS[@]}))
count=0

echo "============================================================"
echo "VANET Simulation Sweep: $total runs"
echo "============================================================"

# === Junction sims (27) ===
for j in "${JUNCTIONS[@]}"; do
    for d in "${DENSITIES[@]}"; do
        for p in "${PROTOCOLS[@]}"; do
            count=$((count+1))
            echo ""
            echo "[$count/$total] $p | junction=$j | density=$d | T=${SIM_TIME_JUNCTION}s"
            ./ns3 run "scratch/$p --junction=$j --density=$d --simTime=$SIM_TIME_JUNCTION --batteryJ=$BATTERY_J --seed=$SEED --outDir=$RESULTS_DIR/" 2>&1 | grep -E "===|---|PDR|Drain|Dead|Saved|error"
            [ "${PIPESTATUS[0]}" -eq 0 ] || echo "  !! RUN FAILED"
        done
    done
done

# === Corridor sims (9) ===
for d in "${DENSITIES[@]}"; do
    for p in "${PROTOCOLS[@]}"; do
        count=$((count+1))
        echo ""
        echo "[$count/$total] $p | junction=corridor | density=$d | T=${SIM_TIME_CORRIDOR}s"
        ./ns3 run "scratch/$p --junction=corridor --density=$d --simTime=$SIM_TIME_CORRIDOR --batteryJ=$BATTERY_J --seed=$SEED --outDir=$RESULTS_DIR/" 2>&1 | grep -E "===|---|PDR|Drain|Dead|Saved|error"
            [ "${PIPESTATUS[0]}" -eq 0 ] || echo "  !! RUN FAILED"
    done
done

echo ""
echo "============================================================"
echo "Done. Results in: $RESULTS_DIR"
echo "Next: python3 compare_results.py --input-dir $RESULTS_DIR/ --output-dir plots/ --plots all"
echo "============================================================"
