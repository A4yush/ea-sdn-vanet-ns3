#!/usr/bin/env python3
"""SUMO Results Plotter — standard plot set for the SUMO validation campaign.

Generates the same families of plots as compare_results.py (drain rate, PDR,
dead nodes, lifetime, delay, control overhead, throughput, heatmap, CDF,
violin, tradeoff scatter) but for the SUMO validation CSVs at low density
across all four scenarios (3 junctions + corridor).

Expected input filenames: {protocol}_{scenario}_low_sumo.csv
Where protocol in {aodv, sdn, energy_aware_sdn}
      scenario in {kalanki, maharajgunj, koteshwor, corridor}

Usage:
    python3 compare_sumo_results.py --input-dir ./results_sumo/ --output-dir ./plots_sumo/
    python3 compare_sumo_results.py --input-dir ./results_sumo/ --plots all
"""

import os, sys, csv, argparse

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator
    import numpy as np
except ImportError:
    os.system("pip install matplotlib numpy --break-system-packages -q")
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator
    import numpy as np

plt.rcParams.update({
    'figure.facecolor': 'white', 'axes.facecolor': '#FAFAFA',
    'font.family': 'serif', 'figure.dpi': 150,
    'savefig.dpi': 300, 'savefig.bbox': 'tight',
})

PROTOCOLS = ['aodv', 'sdn', 'energy_aware_sdn']
PROTO_LABELS = {'aodv': 'AODV (Baseline)',
                'sdn': 'SDN (OLSR)',
                'energy_aware_sdn': 'Energy-Aware SDN (OLSR + fleet power credit)'}
PROTO_FILES = {'aodv': 'aodv', 'sdn': 'sdn', 'energy_aware_sdn': 'energy_aware_sdn'}

SCENARIOS = ['kalanki', 'maharajgunj', 'koteshwor', 'corridor']
SCEN_LABELS = {'kalanki': 'Kalanki (Junction)',
               'maharajgunj': 'Maharajgunj (Junction)',
               'koteshwor': 'Koteshwor (Junction)',
               'corridor': 'Kalanki-Koteshwor\nCorridor'}

COLORS  = {'aodv': '#E74C3C', 'sdn': '#3498DB', 'energy_aware_sdn': '#27AE60'}
COLORS_L = {'aodv': '#F5B7B1', 'sdn': '#AED6F1', 'energy_aware_sdn': '#ABEBC6'}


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


def load_node_csv(path):
    if not os.path.exists(path): return None
    rows = []
    with open(path) as f:
        hdr = next(csv.reader(f))
        for row in csv.reader(f):
            if len(row) >= 2:
                rec = {}
                for h, v in zip(hdr, row):
                    try: rec[h] = float(v)
                    except: rec[h] = v
                rows.append(rec)
    return rows


def load_data(indir):
    data, node_data = {}, {}
    for p in PROTOCOLS:
        data[p], node_data[p] = {}, {}
        for s in SCENARIOS:
            agg = os.path.join(indir, f'{PROTO_FILES[p]}_{s}_low_sumo.csv')
            nds = os.path.join(indir, f'{PROTO_FILES[p]}_{s}_low_sumo_nodes.csv')
            data[p][s] = load_csv(agg)
            node_data[p][s] = load_node_csv(nds)
    return data, node_data


def val(data, p, s, key):
    d = data[p].get(s)
    if d and key in d: return float(d[key])
    return 0.0


def get_battery(data):
    budgets = set()
    for p in PROTOCOLS:
        for s in SCENARIOS:
            if data[p][s] and 'BatteryJ' in data[p][s]:
                try: budgets.add(float(data[p][s]['BatteryJ']))
                except: pass
    if not budgets: return 'configured'
    if len(budgets) == 1:
        b = budgets.pop()
        return f'{b:.0f} J' if b == int(b) else f'{b:.1f} J'
    return f'{min(budgets):.0f}-{max(budgets):.0f} J (MIXED)'


# ============ Core plots ============

def plot_metric_bar(data, outdir, metric, ylabel, basename, higher_better=True):
    """One panel, scenarios on x-axis, protocol groups."""
    fig, ax = plt.subplots(figsize=(13, 7))
    x = np.arange(len(SCENARIOS)); w = 0.25
    all_vals = []
    for i, p in enumerate(PROTOCOLS):
        vals = [val(data, p, s, metric) for s in SCENARIOS]
        all_vals.extend(vals)
        bars = ax.bar(x + i*w, vals, w, label=PROTO_LABELS[p],
                      color=COLORS[p], edgecolor='white', lw=0.8)
        for b, v in zip(bars, vals):
            if v > 0:
                if v >= 1000:   lbl = f'{v:.0f}'
                elif v >= 10:   lbl = f'{v:.1f}'
                else:           lbl = f'{v:.3f}'
                ax.text(b.get_x()+b.get_width()/2, b.get_height()*1.01,
                        lbl, ha='center', va='bottom', fontsize=8, fontweight='bold')
    ax.set_xticks(x + w)
    ax.set_xticklabels([SCEN_LABELS[s] for s in SCENARIOS], fontsize=10)
    ax.set_ylabel(ylabel, fontsize=11)
    note = "(higher = better)" if higher_better else "(lower = better)"
    ax.set_title(f'{ylabel} — SUMO Validation {note}\n'
                 f'Kathmandu OSM road network, 599 vehicles, 300 s',
                 fontsize=12, fontweight='bold')
    ax.legend(fontsize=9)
    if all_vals and max(all_vals) > 0:
        ax.set_ylim(0, max(all_vals) * 1.25)
    ax.grid(True, alpha=0.3, axis='y')
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, f'{basename}.png'))
    plt.savefig(os.path.join(outdir, f'{basename}.pdf'))
    plt.close()
    print(f"  [OK] {basename}")


def plot_dashboard(data, outdir):
    """Combined 2x3 dashboard."""
    metrics = [
        ('AvgEnergyConsumed',   'Energy Consumed (J)',    False),
        ('AvgDrainRate',        'Drain Rate (J/s)',       False),
        ('NetworkLifetime',     'Projected Lifetime (s)', True),
        ('PacketDeliveryRatio', 'PDR (%)',                True),
        ('AvgEndToEndDelay',    'Delay (ms)',             False),
        ('ControlOverhead',     'Control Overhead',       False),
    ]
    fig, axes = plt.subplots(2, 3, figsize=(20, 12))
    axes = axes.flatten()
    x = np.arange(len(SCENARIOS)); w = 0.25
    for idx, (mk, yl, hb) in enumerate(metrics):
        ax = axes[idx]
        all_vals = []
        for i, p in enumerate(PROTOCOLS):
            vals = [val(data, p, s, mk) for s in SCENARIOS]
            all_vals.extend(vals)
            ax.bar(x + i*w, vals, w, color=COLORS[p], edgecolor='white', lw=0.5,
                   label=PROTO_LABELS[p] if idx == 0 else '')
        arrow = '↑ better' if hb else '↓ better'
        ax.set_ylabel(yl, fontsize=10)
        ax.set_xticks(x + w)
        ax.set_xticklabels([SCEN_LABELS[s] for s in SCENARIOS], fontsize=8)
        ax.set_title(f'{yl}  ({arrow})', fontsize=11, fontweight='bold')
        if all_vals and max(all_vals) > 0:
            ax.set_ylim(0, max(all_vals) * 1.25)
        ax.grid(True, alpha=0.3, axis='y')
    handles = [plt.Rectangle((0,0),1,1, fc=COLORS[p]) for p in PROTOCOLS]
    labels = [PROTO_LABELS[p] for p in PROTOCOLS]
    fig.legend(handles, labels, loc='lower center', ncol=3, fontsize=12, bbox_to_anchor=(0.5, -0.02))
    fig.suptitle('SUMO Validation Dashboard — Kathmandu OSM Road Network\n'
                 '(599 vehicles, 300 s, low-density traffic generation)',
                 fontsize=15, fontweight='bold', y=1.00)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '10_sumo_dashboard.png'))
    plt.savefig(os.path.join(outdir, '10_sumo_dashboard.pdf'))
    plt.close()
    print("  [OK] 10_sumo_dashboard")


def plot_dead_nodes(data, outdir):
    budget = get_battery(data)
    fig, ax = plt.subplots(figsize=(13, 7))
    x = np.arange(len(SCENARIOS)); w = 0.25
    all_vals = []
    for i, p in enumerate(PROTOCOLS):
        vals = [val(data, p, s, 'DeadNodes') for s in SCENARIOS]
        all_vals.extend(vals)
        bars = ax.bar(x + i*w, vals, w, label=PROTO_LABELS[p],
                      color=COLORS[p], edgecolor='white', lw=0.8)
        for b, v in zip(bars, vals):
            if v > 0:
                ax.text(b.get_x()+b.get_width()/2, b.get_height()*1.01,
                        f'{v:.0f}', ha='center', va='bottom', fontsize=9, fontweight='bold')
    ax.set_xticks(x + w)
    ax.set_xticklabels([SCEN_LABELS[s] for s in SCENARIOS], fontsize=10)
    ax.set_ylabel('Dead Nodes', fontsize=11)
    ax.set_title(f'Dead Nodes on {budget} Battery — SUMO Validation (Lower is Better)\n'
                 f'Kathmandu OSM road network, 599 vehicles, 300 s',
                 fontsize=12, fontweight='bold')
    ax.legend(fontsize=10)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    if all_vals and max(all_vals) > 0:
        ax.set_ylim(0, max(all_vals) * 1.15)
    ax.grid(True, alpha=0.3, axis='y')
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '11_sumo_dead_nodes.png'))
    plt.savefig(os.path.join(outdir, '11_sumo_dead_nodes.pdf'))
    plt.close()
    print("  [OK] 11_sumo_dead_nodes")


def plot_heatmap(data, outdir):
    metrics = [
        ('AvgDrainRate',        'Drain Rate (J/s)',  'Reds',   False),
        ('PacketDeliveryRatio', 'PDR (%)',           'Greens', True),
        ('AvgEndToEndDelay',    'Delay (ms)',        'Reds',   False),
        ('NetworkLifetime',     'Lifetime (s)',      'Greens', True),
    ]
    fig, axes = plt.subplots(1, 4, figsize=(24, 6))
    for ax, (mk, lbl, cmap, hb) in zip(axes, metrics):
        mat = np.zeros((len(PROTOCOLS), len(SCENARIOS)))
        for i, p in enumerate(PROTOCOLS):
            for j, s in enumerate(SCENARIOS):
                mat[i,j] = val(data, p, s, mk)
        im = ax.imshow(mat, cmap=cmap, aspect='auto')
        ax.set_xticks(range(len(SCENARIOS)))
        ax.set_xticklabels([SCEN_LABELS[s] for s in SCENARIOS], fontsize=9, rotation=20, ha='right')
        ax.set_yticks(range(len(PROTOCOLS)))
        ax.set_yticklabels(['AODV','SDN','EA-SDN'], fontsize=10)
        for i in range(len(PROTOCOLS)):
            for j in range(len(SCENARIOS)):
                v = mat[i,j]
                lbl_v = f'{v:.3f}' if v < 1 else (f'{v:.1f}' if v < 100 else f'{v:.0f}')
                ax.text(j, i, lbl_v, ha='center', va='center', fontsize=10, fontweight='bold',
                        color='white' if v > mat.mean() else 'black')
        arrow = '↑ better' if hb else '↓ better'
        ax.set_title(f'{lbl}  ({arrow})', fontsize=11, fontweight='bold')
        plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.suptitle('SUMO Validation — Performance Heatmap (Protocol × Scenario)',
                 fontsize=14, fontweight='bold', y=1.03)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '12_sumo_heatmap.png'))
    plt.savefig(os.path.join(outdir, '12_sumo_heatmap.pdf'))
    plt.close()
    print("  [OK] 12_sumo_heatmap")


def plot_tradeoff(data, outdir):
    fig, ax = plt.subplots(figsize=(11, 8))
    markers = {'kalanki':'o','maharajgunj':'s','koteshwor':'^','corridor':'D'}
    for p in PROTOCOLS:
        for s in SCENARIOS:
            drain = val(data, p, s, 'AvgDrainRate')
            pdr = val(data, p, s, 'PacketDeliveryRatio')
            if drain == 0 and pdr == 0: continue
            ax.scatter(drain, pdr, s=300, c=COLORS[p], marker=markers[s],
                       edgecolors='black', lw=1.5, alpha=0.85, zorder=3)
    from matplotlib.lines import Line2D
    proto_h = [Line2D([0],[0], marker='o', color='w', markerfacecolor=COLORS[p],
                      ms=13, mec='black', label=PROTO_LABELS[p]) for p in PROTOCOLS]
    scen_h = [Line2D([0],[0], marker=markers[s], color='w', markerfacecolor='gray',
                     ms=12, mec='black', label=SCEN_LABELS[s].replace('\n',' ')) for s in SCENARIOS]
    leg1 = ax.legend(handles=proto_h, loc='lower right', title='Protocol', fontsize=9)
    ax.add_artist(leg1)
    ax.legend(handles=scen_h, loc='upper right', title='Scenario', fontsize=9)
    ax.set_xlabel('Drain Rate (J/s)  ← lower is better', fontsize=11)
    ax.set_ylabel('Packet Delivery Ratio (%)  → higher is better', fontsize=11)
    ax.set_title('Energy–PDR Tradeoff — SUMO Validation\n'
                 '(top-left = ideal; Kathmandu OSM, 599 vehicles)',
                 fontsize=13, fontweight='bold')
    ax.grid(True, alpha=0.3, linestyle=':')
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '13_sumo_tradeoff.png'))
    plt.savefig(os.path.join(outdir, '13_sumo_tradeoff.pdf'))
    plt.close()
    print("  [OK] 13_sumo_tradeoff")


def plot_drain_rate_box(node_data, outdir):
    fig, axes = plt.subplots(1, 4, figsize=(20, 6), sharey=True)
    for si, s in enumerate(SCENARIOS):
        ax = axes[si]
        bdata = []
        for p in PROTOCOLS:
            rows = node_data[p].get(s)
            vals = [r['DrainRate'] for r in rows] if rows else [0]
            bdata.append(vals)
        bp = ax.boxplot(bdata, patch_artist=True, widths=0.55, showmeans=True,
                        meanprops=dict(marker='D', markerfacecolor='gold', ms=7,
                                       markeredgecolor='black'))
        for patch, p in zip(bp['boxes'], PROTOCOLS):
            patch.set_facecolor(COLORS_L[p]); patch.set_edgecolor(COLORS[p]); patch.set_lw(1.5)
        for med in bp['medians']: med.set_color('black'); med.set_lw(2)
        ax.set_xticklabels(['AODV','SDN','EA-SDN'], fontsize=9)
        ax.set_title(SCEN_LABELS[s], fontsize=10, fontweight='bold')
        if si == 0: ax.set_ylabel('Drain Rate (J/s)', fontsize=11)
        ax.grid(True, alpha=0.3, axis='y')
    fig.suptitle('Per-Node Drain Rate Distribution — SUMO Validation\n'
                 '(box: IQR, line: median, diamond: mean; Kathmandu OSM, 599 vehicles)',
                 fontsize=13, fontweight='bold', y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '14_sumo_drain_box.png'))
    plt.savefig(os.path.join(outdir, '14_sumo_drain_box.pdf'))
    plt.close()
    print("  [OK] 14_sumo_drain_box")


def plot_violin(node_data, outdir):
    fig, axes = plt.subplots(1, 4, figsize=(20, 6), sharey=True)
    for si, s in enumerate(SCENARIOS):
        ax = axes[si]
        bdata = []
        for p in PROTOCOLS:
            rows = node_data[p].get(s)
            vals = [r['DrainRate'] for r in rows] if rows else [0]
            bdata.append(vals if vals else [0])
        parts = ax.violinplot(bdata, showmeans=True, showmedians=True, widths=0.7)
        for i, pc in enumerate(parts['bodies']):
            pc.set_facecolor(COLORS_L[PROTOCOLS[i]])
            pc.set_edgecolor(COLORS[PROTOCOLS[i]]); pc.set_alpha(0.85); pc.set_linewidth(1.5)
        for partname in ('cbars','cmins','cmaxes','cmeans','cmedians'):
            if partname in parts: parts[partname].set_color('black')
        ax.set_xticks([1,2,3])
        ax.set_xticklabels(['AODV','SDN','EA-SDN'], fontsize=9)
        ax.set_title(SCEN_LABELS[s], fontsize=10, fontweight='bold')
        if si == 0: ax.set_ylabel('Drain Rate (J/s)', fontsize=11)
        ax.grid(True, alpha=0.3, axis='y')
    fig.suptitle('Per-Node Drain Rate Violin Plot — SUMO Validation\n'
                 '(bimodal shape indicates energy-aware node split; Kathmandu OSM)',
                 fontsize=13, fontweight='bold', y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '15_sumo_violin.png'))
    plt.savefig(os.path.join(outdir, '15_sumo_violin.pdf'))
    plt.close()
    print("  [OK] 15_sumo_violin")


def plot_cdf(node_data, outdir):
    fig, axes = plt.subplots(1, 4, figsize=(20, 6), sharey=True)
    for si, s in enumerate(SCENARIOS):
        ax = axes[si]
        for p in PROTOCOLS:
            rows = node_data[p].get(s)
            if not rows: continue
            drains = sorted([r['DrainRate'] for r in rows])
            if not drains: continue
            ys = np.arange(1, len(drains)+1) / len(drains)
            ax.plot(drains, ys, lw=2.5, color=COLORS[p], label=PROTO_LABELS[p])
        ax.set_title(SCEN_LABELS[s], fontsize=10, fontweight='bold')
        ax.set_xlabel('Drain Rate (J/s)', fontsize=10)
        if si == 0: ax.set_ylabel('Cumulative Fraction of Nodes', fontsize=11)
        ax.legend(fontsize=8, loc='lower right')
        ax.grid(True, alpha=0.3)
        ax.set_ylim(0, 1.02)
    fig.suptitle('Per-Node Drain Rate CDF — SUMO Validation\n'
                 '(curves further left = better; flat plateaus = many nodes at same drain)',
                 fontsize=13, fontweight='bold', y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '16_sumo_cdf.png'))
    plt.savefig(os.path.join(outdir, '16_sumo_cdf.pdf'))
    plt.close()
    print("  [OK] 16_sumo_cdf")


def plot_radar(data, outdir):
    """Radar/spider plot of normalised metrics per protocol (averaged across scenarios)."""
    metrics = [
        ('AvgDrainRate', True, 'Low drain'),
        ('NetworkLifetime', False, 'Long lifetime'),
        ('PacketDeliveryRatio', False, 'High PDR'),
        ('AvgEndToEndDelay', True, 'Low delay'),
        ('ControlOverhead', True, 'Low overhead'),
        ('AvgThroughput', False, 'High throughput'),
    ]
    # Compute average for each protocol across scenarios
    raw = {p: [] for p in PROTOCOLS}
    for mk, _, _ in metrics:
        vals = {p: [val(data, p, s, mk) for s in SCENARIOS] for p in PROTOCOLS}
        for p in PROTOCOLS:
            valid = [v for v in vals[p] if v > 0]
            raw[p].append(np.mean(valid) if valid else 0)

    # Normalize each metric to [0, 1] with 1=best
    n = len(metrics)
    norm = {p: [] for p in PROTOCOLS}
    for mi, (_, lower_is_better, _) in enumerate(metrics):
        all_v = [raw[p][mi] for p in PROTOCOLS if raw[p][mi] > 0]
        if not all_v:
            for p in PROTOCOLS: norm[p].append(0)
            continue
        mn, mx = min(all_v), max(all_v)
        for p in PROTOCOLS:
            v = raw[p][mi]
            if mx == mn:
                norm[p].append(0.5)
            else:
                if lower_is_better:
                    norm[p].append((mx - v) / (mx - mn))
                else:
                    norm[p].append((v - mn) / (mx - mn))

    angles = np.linspace(0, 2*np.pi, n, endpoint=False).tolist()
    angles += angles[:1]

    fig, ax = plt.subplots(figsize=(10, 10), subplot_kw=dict(polar=True))
    for p in PROTOCOLS:
        vals = norm[p] + norm[p][:1]
        ax.plot(angles, vals, lw=2.5, color=COLORS[p], label=PROTO_LABELS[p])
        ax.fill(angles, vals, alpha=0.15, color=COLORS[p])
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels([m[2] for m in metrics], fontsize=10)
    ax.set_ylim(0, 1)
    ax.set_yticks([0.25, 0.5, 0.75, 1.0])
    ax.set_yticklabels(['0.25','0.50','0.75','1.00'], fontsize=8)
    ax.legend(loc='upper right', bbox_to_anchor=(1.3, 1.0), fontsize=10)
    ax.set_title('SUMO Validation — Protocol Comparison Radar\n'
                 '(values normalised; larger polygon = better overall)',
                 fontsize=13, fontweight='bold', pad=30)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '17_sumo_radar.png'))
    plt.savefig(os.path.join(outdir, '17_sumo_radar.pdf'))
    plt.close()
    print("  [OK] 17_sumo_radar")


def write_summary_csv(data, outdir):
    fp = os.path.join(outdir, 'summary_table_sumo.csv')
    keys = ['BatteryJ','AvgEnergyConsumed','AvgResidualEnergy','AvgDrainRate','EnergyStdDev',
            'NetworkLifetime','PacketDeliveryRatio','AvgEndToEndDelay','AvgThroughput',
            'ControlOverhead','DeadNodes']
    with open(fp, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Protocol','Scenario','Vehicles','NumRsu'] + keys)
        for p in PROTOCOLS:
            for s in SCENARIOS:
                dd = data[p][s]
                if not dd: continue
                row = [PROTO_LABELS[p], s, dd.get('NumVehicles',''), dd.get('NumRsu','')]
                for k in keys: row.append(f"{float(dd.get(k, 0)):.4f}")
                w.writerow(row)
    print(f"  [OK] summary_table_sumo.csv")


EXTRA_PLOTS = {
    'heatmap':  plot_heatmap,
    'tradeoff': plot_tradeoff,
    'box':      plot_drain_rate_box,
    'violin':   plot_violin,
    'cdf':      plot_cdf,
    'radar':    plot_radar,
}


def main():
    ap = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Plot types (--plots flag):
  heatmap    Performance heatmap (protocol x scenario)
  tradeoff   Energy-PDR tradeoff scatter
  box        Per-node drain rate boxplot (needs _nodes.csv files)
  violin     Per-node drain rate violin plot (needs _nodes.csv files)
  cdf        Per-node drain rate CDF (needs _nodes.csv files)
  radar      Radar/spider comparison across metrics
  all        All of the above

Examples:
  python3 compare_sumo_results.py --input-dir ./results_sumo/ --plots all
  python3 compare_sumo_results.py --input-dir ./results_sumo/ --plots heatmap,tradeoff
""")
    ap.add_argument('--input-dir', default='./results_sumo/')
    ap.add_argument('--output-dir', default='./plots_sumo/')
    ap.add_argument('--plots', default='all',
                    help='Comma-separated plot types: heatmap,tradeoff,box,violin,cdf,radar (or "all" or "none")')
    args = ap.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    print("=" * 60)
    print("  SUMO Results Plotter")
    print("  AODV vs SDN (OLSR) vs Energy-Aware SDN")
    print("=" * 60)

    data, node_data = load_data(args.input_dir)
    has = any(data[p][s] is not None for p in PROTOCOLS for s in SCENARIOS)
    if not has:
        print(f"\n  [ERROR] No CSVs found in {args.input_dir}")
        print(f"  Expected: {{protocol}}_{{scenario}}_low_sumo.csv")
        sys.exit(1)

    print("\n  Core plots...\n")
    plot_metric_bar(data, args.output_dir, 'AvgEnergyConsumed',
                    'Avg Energy Consumed (J)', '01_sumo_energy_consumed', False)
    plot_metric_bar(data, args.output_dir, 'AvgDrainRate',
                    'Avg Drain Rate (J/s)', '02_sumo_drain_rate', False)
    plot_metric_bar(data, args.output_dir, 'NetworkLifetime',
                    'Projected Lifetime (s)', '03_sumo_lifetime', True)
    plot_metric_bar(data, args.output_dir, 'PacketDeliveryRatio',
                    'Packet Delivery Ratio (%)', '04_sumo_pdr', True)
    plot_metric_bar(data, args.output_dir, 'AvgEndToEndDelay',
                    'Avg End-to-End Delay (ms)', '05_sumo_delay', False)
    plot_metric_bar(data, args.output_dir, 'ControlOverhead',
                    'Control Overhead (pkts)', '06_sumo_control_overhead', False)
    plot_metric_bar(data, args.output_dir, 'AvgThroughput',
                    'Avg Throughput (kbps)', '07_sumo_throughput', True)

    plot_dashboard(data, args.output_dir)
    plot_dead_nodes(data, args.output_dir)
    write_summary_csv(data, args.output_dir)

    if args.plots and args.plots.lower() != 'none':
        requested = [x.strip() for x in args.plots.split(',') if x.strip()]
        if 'all' in requested: requested = list(EXTRA_PLOTS.keys())
        valid = [r for r in requested if r in EXTRA_PLOTS]
        unknown = [r for r in requested if r not in EXTRA_PLOTS]
        if unknown: print(f"\n  [WARN] Unknown plot types ignored: {unknown}")
        if valid:
            print(f"\n  Optional plots: {', '.join(valid)}\n")
            for name in valid:
                fn = EXTRA_PLOTS[name]
                if name in ('box','violin','cdf'): fn(node_data, args.output_dir)
                else: fn(data, args.output_dir)

    print(f"\n  All outputs in: {os.path.abspath(args.output_dir)}/")
    print("=" * 60)


if __name__ == '__main__':
    main()
