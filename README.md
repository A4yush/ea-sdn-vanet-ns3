# This was what I did for my thesis for masters, tweak for your need after downloading.
# EA-SDN VANET: AODV vs SDN (OLSR) vs Energy-Aware SDN in NS-3.41

NS-3 simulation code and analysis scripts for the Master of Computer Science research project
**"Design and Performance Evaluation of a 5G-Enabled SDN-Based Energy-Efficient Vehicular Network Using NS-3"**
(Aayush Khatiwada, Phoenix College of Management / Lincoln University College, Malaysia, 2026).

The project compares three routing architectures under identical PHY/MAC, traffic and mobility on real
Kathmandu road geometry (Kalanki, Maharajgunj and Koteshwor junctions, and the 8 km Kalanki-Koteshwor corridor):

| Name in code | What it is |
|---|---|
| `aodv_vanet.cc` | AODV, reactive distributed baseline (Hello 2 s) |
| `sdn_vanet.cc` | "SDN-style" network approximated with OLSR (Hello 1 s, TC 3 s) |
| `energy_aware_sdn_vanet.cc` | Same OLSR with faster timers (Hello 0.5 s, TC 1.5 s) plus a per-node power credit (see below) |

Metrics per run: packet delivery ratio, end-to-end delay, throughput, control overhead, average energy consumed,
drain rate, projected lifetime and dead nodes.

## Please read: what "energy-aware" means here
EA-SDN does **not** change routing decisions based on battery state. Its two differences from standard SDN are:
1. faster OLSR Hello/TC intervals (fresher routes, slightly lower delay), and
2. a **post-processing power credit**: even-indexed nodes are billed 0.75x idle power and 0.90x active power,
   modelling a fleet in which half the vehicles carry power-saving hardware.

No sleep mode or TX-power scaling is simulated. Because of this, the halving of dead nodes in the results is a
direct consequence of the credit and not evidence of an energy-aware routing algorithm. A genuinely
battery-aware routing cost function is future work.

## Repository layout
```
ns3/        aodv_vanet.cc, sdn_vanet.cc, energy_aware_sdn_vanet.cc
scripts/    run_all_simulations.sh   (Random Waypoint campaign, 36 runs)
            run_sumo_validation.sh   (SUMO campaign, 12 runs)
analysis/   compare_results.py, compare_sumo_results.py, compare_sumo_results_recolor.py,
            compare_sumo_validation.py, generate_all_plots.py, generate_all_plots_recolor.py
results/    (optional) CSV outputs, use your own o/p path if needed.
```

## Requirements
- Linux (developed on Ubuntu; on Windows use WSL2, see below)
- NS-3.41 with g++ and cmake, built with `./ns3 build`
- Python 3 with `numpy` and `matplotlib` (for `analysis/`)
- SUMO validation only: the Kathmandu NS-2 mobility trace (`kathmandu_move_renumbered.tcl`) and, to regenerate it, SUMO

**Windows (WSL2):** in PowerShell run `wsl --install -d Ubuntu`, restart, then in Ubuntu:
`sudo apt update && sudo apt install -y g++ cmake python3 python3-pip git`. Install NS-3 and clone this repo inside
your Linux home folder (`~/`), not under `/mnt/c`, because builds there are very slow.

## Quick start
```bash
# 1. Copy the programs into NS-3 and build
cp ns3/*.cc ~/ns-allinone-3.41/ns-3.41/scratch/
cd ~/ns-allinone-3.41/ns-3.41 && ./ns3 configure --build-profile=optimized && ./ns3 build

# 2. Random Waypoint campaign (3 protocols x 3 junctions x 3 densities + 3 protocols x corridor x 3 densities = 36 runs)
./run_all_simulations.sh            # from the folder holding scripts/, or pass the NS-3 path as argument

# 3. SUMO campaign (12 runs)
./run_sumo_validation.sh

# 4. Plots
python3 analysis/compare_results.py --input-dir results/ --output-dir plots/ --plots all
python3 analysis/compare_sumo_results.py --input-dir results_sumo_validation_v2/ --output-dir plots_sumo/ --plots all
python3 analysis/compare_sumo_validation.py --rwp-dir results/ --sumo-dir results_sumo_validation_v2/
```
`generate_all_plots.py` runs both plotters and collects everything into one folder
(`--rwp-dir`, `--sumo-dir`, `--out-dir`). The `_recolor` variants produce black-and-white, hatch-styled figures
for print.

## Running a single simulation
```bash
./ns3 run "scratch/energy_aware_sdn_vanet --junction=kalanki --density=medium --simTime=300 --seed=1 --outDir=results/"
```

| Option | Meaning | Default |
|---|---|---|
| `--junction` | `kalanki`, `maharajgunj`, `koteshwor` or `corridor` | `kalanki` |
| `--density` | `low`, `medium`, `high` | `low` |
| `--simTime` | simulation time in seconds (thesis uses 300) | 200 |
| `--seed` | RNG seed (fixes runs for reproducibility) | 1 |
| `--batteryJ` | battery budget per node in joules (thesis uses 15) | 15 |
| `--outDir` | output folder (must end with `/`) | `./` |
| `--useSumoTrace` | path to an NS-2 `.tcl` mobility trace; switches to SUMO mode | none |
| `--sumoJunction` | junction used for RSU placement in SUMO mode | `kalanki` |
| `--sumoFilterRadius` | diagnostic radius in metres (reported only; all vehicles stay active) | 400 |
| `--nVeh` | override vehicle count (SUMO mode defaults to 599) | scenario default |

Note: pass `--simTime=300` explicitly; the program default is 200 s.

## Scenarios
| Scenario | Area | RSUs | TX power / path-loss exp. | Vehicles low / medium / high (RWP) |
|---|---|---|---|---|
| Kalanki | 600 x 40 m | 1 | 20 dBm / 2.7 | 20 / 50 / 100 |
| Maharajgunj | 500 x 35 m | 1 | 20 dBm / 2.7 | 20 / 50 / 100 |
| Koteshwor | 700 x 45 m | 1 | 20 dBm / 2.7 | 20 / 50 / 100 |
| Corridor | 8000 x 30 m | 9 (1 km apart) | 23 dBm / 2.4 | 30 / 75 / 150 |

SUMO mode: 599 vehicles from the full Kathmandu trace, in every scenario.
Traffic: every vehicle sends 10 kbps of 500-byte packets to its nearest RSU from t = 10 s (V2I); about one vehicle in five
(one in ten on the corridor) also sends a 5 kbps stream of 250-byte packets to another vehicle from t = 15 s (V2V).
PHY/MAC: IEEE 802.11p, 6 Mbps data / 3 Mbps control, 10 MHz, receiver sensitivity -82 dBm.

## Energy model (post-processing, not live)
Transmissions are counted with the `PhyTxBegin` trace. After the run, for each node:
`active_time = (txCount + 0.20 x average txCount) x 500 us` (with +/-8% Gaussian jitter, clipped to 0.7-1.3),
`idle_time = T - active_time`, `E = active_time x 1.254 W + idle_time x 0.050 W`,
`drain rate = E / T`, `lifetime = battery / drain rate`. A node is **dead** if its projected lifetime is shorter than
the simulation time. Battery death is not simulated during the run, so routing results are not disturbed by nodes
disappearing mid-run. Control overhead is the number of transmitted packets under 290 bytes.

## Output files
Each run writes two CSVs to `--outDir`:
- `<protocol>_<junction>_<density>.csv`: aggregate metrics (`Metric,Value` rows: PDR, delay, throughput, overhead, energy, lifetime, dead nodes)
- `<protocol>_<junction>_<density>_nodes.csv`: per-node energy, drain rate, lifetime and TX count

`protocol` is `aodv`, `sdn` or `energy_aware_sdn`. `run_sumo_validation.sh` renames its outputs to `*_low_sumo.csv`.

## Regenerating the SUMO mobility trace
> TODO: replace with the exact commands, versions and seed you used.

Pipeline: OpenStreetMap export -> `netconvert` (SUMO network) -> `randomTrips.py` / routes -> `sumo --fcd-output` ->
`traceExporter.py --ns2mobility-output` -> renumber node IDs to 0..598 -> `kathmandu_move_renumbered.tcl`.
The trace must cover the full simulation time, otherwise vehicles stop moving when it ends. The trace file is not
included here because of its size (see the Releases page / Zenodo link: TODO).

## Known limitations
- **AODV on the corridor under SUMO (599 vehicles) aborts at about t = 32.9 s** because of a route-error (RERR) table overflow in
  NS-3's AODV implementation. No CSV is produced; the plotting scripts show this run as "N/A*".
- Energy is computed after the run from transmit counts; it is a model, not a measured radio.
- The "SDN" architectures are OLSR-based approximations of centralised control, not a real SDN controller.
- 5G NR is approximated by calibrating 802.11p parameters; no 3GPP NR PHY is implemented.

## Citation
If you use this code, please cite the project report (add the DOI or Zenodo link here once available):
> A. Khatiwada, "Design and Performance Evaluation of a 5G-Enabled SDN-Based Energy-Efficient Vehicular Network Using NS-3,"
> MCS research project, Lincoln University College, Malaysia, 2026.

## License
TODO: add a `LICENSE` file (for example MIT, or CC BY 4.0 if you want credit required).

## Contact
Aayush Khatiwada, Kathmandu, Nepal. TODO: add the e-mail or GitHub profile you want to share.
