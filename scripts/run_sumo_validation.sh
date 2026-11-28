#!/bin/bash
# SUMO-based validation runs (thesis Chapter 4, Section 4.4)
#
# 12 simulations (3 protocols x 4 scenarios) using the real Kathmandu OSM mobility trace
# from SUMO. The programs default to 599 vehicles whenever --useSumoTrace is given.
#
# Prerequisites:
#   1. The three .cc files copied to <ns-3.41>/scratch/ and rebuilt (./ns3 build)
#   2. kathmandu_move_renumbered.tcl at the path below
#      (it must cover the full simulation time, otherwise vehicles freeze when the trace ends)
#
# Usage: ./run_sumo_validation.sh [path-to-ns-3.41]

NS3_DIR="${1:-$HOME/ns-allinone-3.41/ns-3.41}"
SUMO_TCL="$HOME/ns-allinone-3.41/sumo_scenarios/kathmandu_move_renumbered.tcl"
RESULTS_DIR="$(pwd)/results_sumo_validation_v2"
mkdir -p "$RESULTS_DIR"

if [ ! -f "$SUMO_TCL" ]; then
    echo "ERROR: SUMO mobility trace not found at $SUMO_TCL"
    exit 1
fi

JUNCTIONS=("kalanki" "maharajgunj" "koteshwor" "corridor")
PROTOCOLS=("aodv_vanet" "sdn_vanet" "energy_aware_sdn_vanet")

SIM_TIME=300       # seconds, same as the RWP campaign
BATTERY_J=15       # joules, same as the RWP campaign (thesis Section 3.5)
SEED=1
# Diagnostic radius around the junction centre (reported only; all 599 vehicles stay active)
FILTER_JUNCTION=1000
FILTER_CORRIDOR=5000

cd "$NS3_DIR" || { echo "Cannot find $NS3_DIR"; exit 1; }

total=$((${#JUNCTIONS[@]} * ${#PROTOCOLS[@]}))
count=0

echo "============================================================"
echo "SUMO Validation Campaign: $total runs (599 vehicles, ${SIM_TIME}s, ${BATTERY_J} J)"
echo "Trace: $SUMO_TCL"
echo "============================================================"

for j in "${JUNCTIONS[@]}"; do
    if [ "$j" = "corridor" ]; then radius=$FILTER_CORRIDOR; else radius=$FILTER_JUNCTION; fi
    for p in "${PROTOCOLS[@]}"; do
        count=$((count+1))
        echo ""
        echo "[$count/$total] $p | $j | SUMO | T=${SIM_TIME}s"
        ./ns3 run "scratch/$p --junction=$j --density=low --simTime=$SIM_TIME --batteryJ=$BATTERY_J --seed=$SEED \
            --useSumoTrace=$SUMO_TCL --sumoJunction=$j \
            --sumoFilterRadius=$radius --outDir=$RESULTS_DIR/" \
            2>&1 | grep -E "===|---|SUMO|PDR|Dead|Saved|error"
        [ "${PIPESTATUS[0]}" -eq 0 ] || echo "  !! RUN FAILED (expected for AODV corridor: RERR table overflow)"

        # Rename outputs so the plotting scripts find *_low_sumo.csv
        for suffix in "" "_nodes"; do
            f="$RESULTS_DIR/${p%_vanet}_${j}_low${suffix}.csv"
            [ -f "$f" ] && mv "$f" "$RESULTS_DIR/${p%_vanet}_${j}_low_sumo${suffix}.csv"
        done
    done
done

echo ""
echo "============================================================"
echo "SUMO validation complete. Results: $RESULTS_DIR"
echo "Next: python3 compare_sumo_results.py --input-dir $RESULTS_DIR/ --output-dir plots_sumo/"
echo "      python3 compare_sumo_validation.py --rwp-dir results/ --sumo-dir $RESULTS_DIR/"
echo "============================================================"
