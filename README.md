# EA-SDN VANET (NS-3.41)
Code for my MCS thesis: AODV vs SDN (OLSR) vs Energy-Aware SDN on Kathmandu junctions and the Kalanki–Koteshwor corridor.

## Layout
- ns3/        – aodv_vanet.cc, sdn_vanet.cc, energy_aware_sdn_vanet.cc
- scripts/    – run_all_simulations.sh (Random Waypoint, 36 runs), run_sumo_validation.sh (SUMO, 12 runs)
- analysis/   – plotting and comparison scripts

## Requirements
- Linux (developed on Ubuntu under WSL2 on Windows; any recent Ubuntu works)
- NS-3.41 (https://www.nsnam.org) with g++ and cmake, built with ./ns3 build
- Python 3 with numpy and matplotlib (for analysis/)
- Optional, SUMO validation only: SUMO + the Kathmandu NS-2 mobility trace
  (kathmandu_move_renumbered.tcl, not included because of its size)

## Windows users
The scripts are bash and NS-3 builds on Linux, so use WSL2:
1. In PowerShell (admin): `wsl --install -d Ubuntu`, then restart.
2. Inside Ubuntu: `sudo apt update && sudo apt install -y g++ cmake python3 python3-pip git`
3. Download and build NS-3.41 inside your Linux home folder (~/), not under /mnt/c, because builds there are very slow.
4. Clone this repo inside WSL too and follow "Run" below.


## Run
1. cp ns3/*.cc <ns-3.41>/scratch/ && ./ns3 build
2. ./scripts/run_all_simulations.sh <ns-3.41>
3. ./scripts/run_sumo_validation.sh <ns-3.41>   (needs the SUMO .tcl trace)
4. python3 analysis/compare_results.py --input-dir results/ --output-dir plots/ --plots all