#!/usr/bin/env python3
"""SUMO Validation Comparison v2 — Chapter 4 Section 4.6

Improvements over v1:
  - Handles 0% PDR junctions (marks them as 'insufficient vehicles in filter radius')
  - Separates validated scenarios from those with insufficient traffic
  - Numerical annotations on bars
  - Cleaner side-by-side visualization for the thesis

Usage:
    python3 compare_sumo_validation.py --rwp-dir ./results/ --sumo-dir ./results_sumo/
"""

import os, csv, argparse, sys
import numpy as np

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
except ImportError:
    os.system("pip install matplotlib --break-system-packages -q")
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt

plt.rcParams.update({
    'figure.facecolor': 'white', 'axes.facecolor': '#FAFAFA',
    'font.family': 'serif', 'figure.dpi': 150,
    'savefig.dpi': 300, 'savefig.bbox': 'tight',
})

PROTOCOLS = ['aodv', 'sdn', 'energy_aware_sdn']
PROTO_LABELS = {'aodv': 'AODV', 'sdn': 'SDN (OLSR)', 'energy_aware_sdn': 'EA-SDN'}
JUNCTIONS = ['kalanki', 'maharajgunj', 'koteshwor', 'corridor']
JUNC_LABELS = {'kalanki': 'Kalanki', 'maharajgunj': 'Maharajgunj',
               'koteshwor': 'Koteshwor', 'corridor': 'Corridor'}
COLORS = {'aodv': '#E74C3C', 'sdn': '#3498DB', 'energy_aware_sdn': '#27AE60'}

def load_csv(path):
    if not os.path.exists(path): return None
    d = {}
    with open(path) as f:
        next(f)
        for row in csv.reader(f):
            if len(row) >= 2:
                try: d[row[0]] = float(row[1])
                except: d[row[0]] = row[1]
    return d

def is_valid_run(csv_data):
    if not csv_data: return False
    return csv_data.get('TotalTxPackets', 0) >= 100

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rwp-dir',  default='./results/')
    ap.add_argument('--sumo-dir', default='./results_sumo/')
    ap.add_argument('--output-dir', default='./plots/')
    args = ap.parse_args()
    os.makedirs(args.output_dir, exist_ok=True)

    print("="*78)
    print("  SUMO Validation Comparison v2")
    print("="*78)

    metrics = [
        ('AvgDrainRate',        'Drain Rate (J/s)',  False),
        ('PacketDeliveryRatio', 'PDR (%)',           True),
        ('AvgEndToEndDelay',    'Delay (ms)',        False),
        ('AvgThroughput',       'Throughput (kbps)', True),
    ]

    data = {}
    for p in PROTOCOLS:
        for j in JUNCTIONS:
            rwp  = load_csv(os.path.join(args.rwp_dir,  f'{p}_{j}_low.csv'))
            sumo = load_csv(os.path.join(args.sumo_dir, f'{p}_{j}_low_sumo.csv'))
            data[(p, j)] = (rwp, sumo)

    # Classify
    valid_sumo = {}
    for j in JUNCTIONS:
        valid_sumo[j] = all(is_valid_run(data[(p,j)][1]) for p in PROTOCOLS)

    valid_scenarios   = [j for j in JUNCTIONS if valid_sumo[j]]
    invalid_scenarios = [j for j in JUNCTIONS if not valid_sumo[j]]

    print(f"\nValidatable scenarios: {len(valid_scenarios)}/4")
    for j in valid_scenarios:   print(f"  OK  {JUNC_LABELS[j]}")
    for j in invalid_scenarios: print(f"  SKIP {JUNC_LABELS[j]} (insufficient vehicles in filter radius)")

    # Comparison table
    print(f"\n{'-'*78}")
    print("  Per-Protocol Comparison — Validated Scenarios")
    print(f"{'-'*78}")
    print(f"{'Scenario':<12} {'Protocol':<10} {'Metric':<18} {'RWP':>10} {'SUMO':>10} {'Delta%':>8}")
    print(f"{'-'*78}")
    summary = []
    for j in valid_scenarios:
        for p in PROTOCOLS:
            rwp, sumo = data[(p, j)]
            for key, label, _ in metrics:
                r = rwp.get(key, 0) if rwp else 0
                s = sumo.get(key, 0) if sumo else 0
                pct = ((s-r)/r*100) if r else float('nan')
                print(f"{JUNC_LABELS[j]:<12} {PROTO_LABELS[p]:<10} {label:<18} {r:>10.3f} {s:>10.3f} {pct:>+7.1f}%")
                summary.append((JUNC_LABELS[j], PROTO_LABELS[p], label, r, s, pct))
        print()

    # Ordering preservation
    print(f"{'-'*78}")
    print("  Protocol Ordering Preservation")
    print(f"{'-'*78}")
    preserved = 0; total = 0
    for j in valid_scenarios:
        for key, label, higher_better in metrics:
            rwp_rank  = sorted([(data[(p,j)][0].get(key,0) if data[(p,j)][0] else 0, p) for p in PROTOCOLS], reverse=higher_better)
            sumo_rank = sorted([(data[(p,j)][1].get(key,0) if data[(p,j)][1] else 0, p) for p in PROTOCOLS], reverse=higher_better)
            rwp_order, sumo_order = tuple(x[1] for x in rwp_rank), tuple(x[1] for x in sumo_rank)
            total += 1
            match = rwp_order == sumo_order
            if match: preserved += 1
            mark = 'OK ' if match else 'DIF'
            print(f"  {mark}  {JUNC_LABELS[j]:<12} {label:<18} RWP: {' > '.join(PROTO_LABELS[p] for p in rwp_order)}")
            if not match:
                print(f"                                   SUMO: {' > '.join(PROTO_LABELS[p] for p in sumo_order)}")
    if total:
        print(f"\n  Overall: {preserved}/{total} metric-scenario combinations preserve ordering ({100*preserved/total:.1f}%)")

    # CSV output
    csv_path = os.path.join(args.output_dir, 'sumo_validation_summary.csv')
    with open(csv_path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Scenario','Protocol','Metric','RWP','SUMO','PercentChange'])
        for r in summary: w.writerow(list(r))
    print(f"\n  [OK] {csv_path}")

    # Plot
    if valid_scenarios:
        fig, axes = plt.subplots(2, 2, figsize=(14, 10))
        axes = axes.flatten()
        for mi, (key, label, higher_better) in enumerate(metrics):
            ax = axes[mi]
            x = np.arange(len(valid_scenarios))
            w_bar = 0.13
            for pi, p in enumerate(PROTOCOLS):
                rwp_vals  = [data[(p,j)][0].get(key, 0) if data[(p,j)][0] else 0 for j in valid_scenarios]
                sumo_vals = [data[(p,j)][1].get(key, 0) if data[(p,j)][1] else 0 for j in valid_scenarios]
                offset = (pi - 1) * 0.32
                b1 = ax.bar(x + offset - w_bar/2 - 0.01, rwp_vals, w_bar,
                            color=COLORS[p], alpha=0.65, edgecolor='white',
                            label=f'{PROTO_LABELS[p]} (RWP)' if mi == 0 else None)
                b2 = ax.bar(x + offset + w_bar/2 + 0.01, sumo_vals, w_bar,
                            color=COLORS[p], edgecolor='black', linewidth=1.2, hatch='///',
                            label=f'{PROTO_LABELS[p]} (SUMO)' if mi == 0 else None)
                for bars, vals in [(b1, rwp_vals), (b2, sumo_vals)]:
                    for rect, v in zip(bars, vals):
                        if v > 0:
                            fmt = f'{v:.1f}' if v >= 1 else f'{v:.3f}'
                            ax.text(rect.get_x()+rect.get_width()/2, rect.get_height()*1.02,
                                    fmt, ha='center', fontsize=7)
            ax.set_xticks(x)
            ax.set_xticklabels([JUNC_LABELS[j] for j in valid_scenarios], fontsize=11)
            arrow = '↑ better' if higher_better else '↓ better'
            ax.set_title(f'{label}  ({arrow})', fontsize=12, fontweight='bold')
            ax.grid(True, alpha=0.3, axis='y')
            if mi == 0: ax.legend(fontsize=8, ncol=2, loc='upper left')

        footer = f'Ordering preserved: {preserved}/{total} combinations ({100*preserved/total:.1f}%)'
        if invalid_scenarios:
            excl = ', '.join(JUNC_LABELS[j] for j in invalid_scenarios)
            footer += f'  |  Excluded: {excl} (insufficient vehicles in filter radius)'
        fig.suptitle(f'Random Waypoint vs SUMO-derived Kathmandu OSM Mobility\n{footer}',
                     fontsize=13, fontweight='bold', y=1.01)
        plt.tight_layout()
        fn = os.path.join(args.output_dir, 'sumo_validation.png')
        plt.savefig(fn); plt.savefig(fn.replace('.png','.pdf'))
        plt.close()
        print(f"  [OK] {fn}")

if __name__ == '__main__':
    main()
