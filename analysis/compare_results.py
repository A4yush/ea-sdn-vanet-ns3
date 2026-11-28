#!/usr/bin/env python3
"""
Comparative Analysis — AODV vs SDN vs Energy-Aware SDN
v8: adds corridor scenario plots (Kalanki-Koteshwor 8km, 9 RSUs).

Usage:
    python3 compare_results.py --input-dir ./results/ --output-dir ./plots/

Auto-detects corridor data and produces:
  - 01..12: junction plots (3-junction layout)
  - 13..18: corridor plots (single-scenario bar groups)
"""

import os, sys, csv, argparse
import numpy as np

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.gridspec as gridspec
    from matplotlib.ticker import MaxNLocator
except ImportError:
    os.system("pip install matplotlib numpy --break-system-packages -q")
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.gridspec as gridspec
    from matplotlib.ticker import MaxNLocator

PROTOCOLS = ['AODV', 'SDN', 'EnergyAwareSDN']
PROTO_LABELS = {'AODV': 'AODV (Baseline)', 'SDN': 'SDN (OLSR)',
                'EnergyAwareSDN': 'Energy-Aware SDN\n(OLSR + fleet power credit)'}
PROTO_FILES = {'AODV': 'aodv', 'SDN': 'sdn', 'EnergyAwareSDN': 'energy_aware_sdn'}
JUNCTIONS = ['kalanki', 'maharajgunj', 'koteshwor']
JUNC_LABELS = {'kalanki': 'Kalanki', 'maharajgunj': 'Maharajgunj', 'koteshwor': 'Koteshwor'}
DENSITIES = ['low', 'medium', 'high']
DENS_LABELS = {'low': 'Low (20)', 'medium': 'Medium (50)', 'high': 'High (100)'}
CORRIDOR_DENS_LABELS = {'low': 'Low (30)', 'medium': 'Medium (75)', 'high': 'High (150)'}

COLORS = {'AODV': '#E74C3C', 'SDN': '#3498DB', 'EnergyAwareSDN': '#27AE60'}
COLORS_L = {'AODV': '#F1948A', 'SDN': '#85C1E9', 'EnergyAwareSDN': '#82E0AA'}

plt.rcParams.update({
    'figure.facecolor': 'white', 'axes.facecolor': '#FAFAFA',
    'axes.grid': True, 'grid.alpha': 0.3, 'grid.linestyle': '--',
    'font.family': 'serif', 'font.size': 11, 'figure.dpi': 150,
    'savefig.dpi': 300, 'savefig.bbox': 'tight',
})

def load_data(indir):
    data, node_data = {}, {}
    for p in PROTOCOLS:
        data[p], node_data[p] = {}, {}
        for j in JUNCTIONS:
            data[p][j], node_data[p][j] = {}, {}
            for d in DENSITIES:
                fp = os.path.join(indir, f"{PROTO_FILES[p]}_{j}_{d}.csv")
                if os.path.exists(fp):
                    m = {}
                    with open(fp) as f:
                        rdr = csv.reader(f); next(rdr)
                        for row in rdr:
                            if len(row)>=2:
                                try: m[row[0]]=float(row[1])
                                except: m[row[0]]=row[1]
                    data[p][j][d] = m
                else: data[p][j][d] = None

                nfp = os.path.join(indir, f"{PROTO_FILES[p]}_{j}_{d}_nodes.csv")
                if os.path.exists(nfp):
                    rows = []
                    with open(nfp) as f:
                        rdr = csv.reader(f); hdr = next(rdr)
                        for row in rdr:
                            if len(row) >= 2:
                                rec = {}
                                for h, v in zip(hdr, row):
                                    try: rec[h] = float(v)
                                    except: rec[h] = v
                                rows.append(rec)
                    node_data[p][j][d] = rows
                else: node_data[p][j][d] = None
    return data, node_data

def val(data, proto, junc, dens, key):
    d = data[proto][junc][dens]
    if d and key in d: return float(d[key])
    return 0.0

def get_battery_label(data=None, cdata=None):
    """Scan loaded data for BatteryJ values and build a title-safe label.
    Warns if multiple budgets are detected (indicates inconsistent runs)."""
    budgets = set()
    if data is not None:
        for p in PROTOCOLS:
            for j in JUNCTIONS:
                for d in DENSITIES:
                    dd = data[p][j][d]
                    if dd and 'BatteryJ' in dd:
                        try: budgets.add(float(dd['BatteryJ']))
                        except: pass
    if cdata is not None:
        for p in PROTOCOLS:
            for d in DENSITIES:
                dd = cdata[p].get(d)
                if dd and 'BatteryJ' in dd:
                    try: budgets.add(float(dd['BatteryJ']))
                    except: pass
    if len(budgets) == 0:
        return 'configured'
    if len(budgets) == 1:
        b = budgets.pop()
        return f'{b:.0f} J' if b == int(b) else f'{b:.1f} J'
    lo, hi = min(budgets), max(budgets)
    print(f"  [WARN] Multiple battery budgets detected across runs: {sorted(budgets)}")
    print(f"         This indicates inconsistent simulation configuration.")
    return f'{lo:.0f}-{hi:.0f} J (MIXED)'

def _bar_group(ax, data, metric, junc, ylabel, title):
    x = np.arange(len(DENSITIES)); w = 0.25
    all_vals = []
    for i, p in enumerate(PROTOCOLS):
        vals = [val(data, p, junc, d, metric) for d in DENSITIES]
        all_vals.extend(vals)
        bars = ax.bar(x + i*w, vals, w, label=PROTO_LABELS[p].replace('\n',' '),
                      color=COLORS[p], edgecolor='white', lw=0.8)
        for b, v in zip(bars, vals):
            if v >= 1000:
                lbl = f'{v:.0f}'
            elif v >= 10:
                lbl = f'{v:.1f}'
            else:
                lbl = f'{v:.2f}'
            ax.text(b.get_x()+b.get_width()/2, b.get_height()*1.01,
                    lbl, ha='center', va='bottom', fontsize=7, fontweight='bold')
    ax.set_xticks(x + w); ax.set_xticklabels([DENS_LABELS[d] for d in DENSITIES], fontsize=9)
    ax.set_ylabel(ylabel); ax.set_title(title); ax.set_ylim(bottom=0)
    if all_vals and max(all_vals) > 0:
        ax.set_ylim(0, max(all_vals) * 1.25)

def plot_per_junction_metric(data, outdir, metric, ylabel, basename, higher_better=True):
    fig, axes = plt.subplots(1, 3, figsize=(18, 7), sharey=True)
    for idx, j in enumerate(JUNCTIONS):
        note = "(higher = better)" if higher_better else "(lower = better)"
        _bar_group(axes[idx], data, metric, j, ylabel if idx == 0 else '',
                   f'{JUNC_LABELS[j]}\n{note}')
    axes[0].legend(fontsize=9)
    fig.suptitle(ylabel, fontsize=15, fontweight='bold', y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, f'{basename}.png'))
    plt.savefig(os.path.join(outdir, f'{basename}.pdf'))
    plt.close()
    print(f"  [OK] {basename}")

def plot_drain_rate_box(data, node_data, outdir):
    """Per-node drain rate distribution — shows EA-SDN's bimodal pattern."""
    fig, axes = plt.subplots(3, 3, figsize=(18, 16), sharey='row')
    for ji, j in enumerate(JUNCTIONS):
        for di, d in enumerate(DENSITIES):
            ax = axes[ji][di]
            bdata = []
            for p in PROTOCOLS:
                rows = node_data[p][j][d]
                if rows and 'DrainRate' in rows[0]:
                    bdata.append([r['DrainRate'] for r in rows])
                else:
                    bdata.append([val(data, p, j, d, 'AvgDrainRate')])
            bp = ax.boxplot(bdata, patch_artist=True, widths=0.5, showmeans=True,
                            meanprops=dict(marker='D', markerfacecolor='gold', ms=6))
            for patch, p in zip(bp['boxes'], PROTOCOLS):
                patch.set_facecolor(COLORS_L[p]); patch.set_edgecolor(COLORS[p]); patch.set_lw(1.5)
            for med in bp['medians']: med.set_color('black'); med.set_lw(2)
            ax.set_xticklabels(['AODV', 'SDN', 'EA-SDN'], fontsize=8)
            ax.set_title(f'{JUNC_LABELS[j]} — {DENS_LABELS[d]}', fontsize=10)
            if di == 0: ax.set_ylabel('Drain Rate (J/s)')
    fig.suptitle('Per-Node Drain Rate Distribution\n(EA-SDN shows bimodal pattern: even-indexed nodes carry the power credit)',
                 fontsize=14, fontweight='bold', y=1.01)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '07_drain_rate_box.png'))
    plt.savefig(os.path.join(outdir, '07_drain_rate_box.pdf'))
    plt.close()
    print("  [OK] 07_drain_rate_box")

def plot_projected_lifetime_box(data, node_data, outdir):
    """Per-node projected lifetime on a realistic battery."""
    fig, axes = plt.subplots(3, 3, figsize=(18, 16), sharey='row')
    for ji, j in enumerate(JUNCTIONS):
        for di, d in enumerate(DENSITIES):
            ax = axes[ji][di]
            bdata = []
            for p in PROTOCOLS:
                rows = node_data[p][j][d]
                if rows and 'Lifetime' in rows[0]:
                    # Lifetime is already in seconds from v8 physical model
                    bdata.append([r['Lifetime'] for r in rows])
                else:
                    bdata.append([val(data, p, j, d, 'NetworkLifetime')])
            bp = ax.boxplot(bdata, patch_artist=True, widths=0.5, showmeans=True,
                            meanprops=dict(marker='D', markerfacecolor='gold', ms=6))
            for patch, p in zip(bp['boxes'], PROTOCOLS):
                patch.set_facecolor(COLORS_L[p]); patch.set_edgecolor(COLORS[p]); patch.set_lw(1.5)
            for med in bp['medians']: med.set_color('black'); med.set_lw(2)
            ax.set_xticklabels(['AODV', 'SDN', 'EA-SDN'], fontsize=8)
            ax.set_title(f'{JUNC_LABELS[j]} — {DENS_LABELS[d]}', fontsize=10)
            if di == 0: ax.set_ylabel('Lifetime (s)')
    fig.suptitle(f'Per-Node Lifetime on a {get_battery_label(data=data)} Battery Budget\n(physical model: E = idle_time × idle_power + active_time × active_power)',
                 fontsize=14, fontweight='bold', y=1.01)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '08_projected_lifetime_box.png'))
    plt.savefig(os.path.join(outdir, '08_projected_lifetime_box.pdf'))
    plt.close()
    print("  [OK] 08_projected_lifetime_box")

def plot_radar(data, outdir):
    metrics = [
        ('PacketDeliveryRatio', 'PDR', True),
        ('NetworkLifetime', 'Lifetime', True),
        ('AvgDrainRate', 'Low\nDrain Rate', False),
        ('AvgEnergyConsumed', 'Energy\nEfficiency', False),
        ('AvgEndToEndDelay', 'Low\nDelay', False),
        ('ControlOverhead', 'Low\nOverhead', False),
    ]
    d = 'medium'
    fig, ax = plt.subplots(figsize=(9, 9), subplot_kw=dict(polar=True))
    angles = np.linspace(0, 2*np.pi, len(metrics), endpoint=False).tolist()
    angles += angles[:1]

    for p in PROTOCOLS:
        vals = []
        for mk, _, hb in metrics:
            raw = {pp: np.mean([val(data, pp, j, d, mk) for j in JUNCTIONS]) for pp in PROTOCOLS}
            rmin, rmax = min(raw.values()), max(raw.values())
            span = rmax - rmin if rmax != rmin else 1
            v = raw[p]
            norm = (v - rmin) / span if hb else 1.0 - (v - rmin) / span
            vals.append(norm)
        vals += vals[:1]
        ax.plot(angles, vals, 'o-', lw=2.5, ms=7, color=COLORS[p],
                label=PROTO_LABELS[p].replace('\n',' '))
        ax.fill(angles, vals, alpha=0.1, color=COLORS[p])

    ax.set_xticks(angles[:-1])
    ax.set_xticklabels([m[1] for m in metrics], fontsize=10)
    ax.set_ylim(0, 1.15)
    ax.set_title('Multi-Metric Comparison (Medium Density)',
                 fontsize=13, fontweight='bold', pad=20)
    ax.legend(loc='upper right', bbox_to_anchor=(1.35, 1.1))
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '09_radar.png'))
    plt.savefig(os.path.join(outdir, '09_radar.pdf'))
    plt.close()
    print("  [OK] 09_radar")

def plot_improvement(data, outdir):
    metrics_info = [
        ('AvgDrainRate', 'Drain\nRate', False),
        ('PacketDeliveryRatio', 'PDR', True),
        ('AvgEndToEndDelay', 'E2E\nDelay', False),
        ('NetworkLifetime', 'Network\nLifetime', True),
        ('ControlOverhead', 'Control\nOverhead', False),
    ]
    d = 'medium'
    fig, axes = plt.subplots(1, 3, figsize=(20, 7))
    for ji, j in enumerate(JUNCTIONS):
        ax = axes[ji]
        x = np.arange(len(metrics_info)); w = 0.35
        imp_aodv, imp_sdn = [], []
        for mk, _, hb in metrics_info:
            ea = val(data, 'EnergyAwareSDN', j, d, mk)
            av = val(data, 'AODV', j, d, mk)
            sv = val(data, 'SDN', j, d, mk)
            if hb:
                imp_aodv.append(((ea-av)/(av+1e-9))*100)
                imp_sdn.append(((ea-sv)/(sv+1e-9))*100)
            else:
                imp_aodv.append(((av-ea)/(av+1e-9))*100)
                imp_sdn.append(((sv-ea)/(sv+1e-9))*100)
        ax.bar(x-w/2, imp_aodv, w, label='vs AODV', color='#E74C3C', alpha=0.8, edgecolor='white')
        ax.bar(x+w/2, imp_sdn, w, label='vs SDN', color='#3498DB', alpha=0.8, edgecolor='white')
        for xi, (a, s) in enumerate(zip(imp_aodv, imp_sdn)):
            ax.text(xi-w/2, a + (1 if a>=0 else -3), f'{a:+.1f}%', ha='center', fontsize=7, fontweight='bold')
            ax.text(xi+w/2, s + (1 if s>=0 else -3), f'{s:+.1f}%', ha='center', fontsize=7, fontweight='bold')
        ax.axhline(0, color='black', lw=0.8)
        ax.set_xticks(x); ax.set_xticklabels([m[1] for m in metrics_info], fontsize=9)
        ax.set_title(f'{JUNC_LABELS[j]} (medium density)', fontsize=11)
        if ji == 0: ax.set_ylabel('Improvement (%)')
        ax.legend(fontsize=8)
    fig.suptitle('Energy-Aware SDN Improvement Over Baselines', fontsize=14, fontweight='bold', y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '10_improvement.png'))
    plt.savefig(os.path.join(outdir, '10_improvement.pdf'))
    plt.close()
    print("  [OK] 10_improvement")

def plot_combined_dashboard(data, outdir):
    metrics = [
        ('AvgDrainRate', 'Avg Drain Rate (J/s)', False),
        ('NetworkLifetime', 'Projected Lifetime (s)', True),
        ('DeadNodes', 'Projected Dead Nodes', False),
        ('PacketDeliveryRatio', 'PDR (%)', True),
        ('AvgEndToEndDelay', 'Avg E2E Delay (ms)', False),
        ('ControlOverhead', 'Control Overhead (pkts)', False),
    ]
    fig = plt.figure(figsize=(20, 15))
    gs = gridspec.GridSpec(2, 3, hspace=0.4, wspace=0.3)
    x = np.arange(len(DENSITIES)); w = 0.25

    for idx, (mk, yl, hb) in enumerate(metrics):
        ax = fig.add_subplot(gs[idx // 3, idx % 3])
        all_vals = []
        for i, p in enumerate(PROTOCOLS):
            vals = [np.mean([val(data, p, j, d, mk) for j in JUNCTIONS]) for d in DENSITIES]
            all_vals.extend(vals)
            ax.bar(x + i*w, vals, w, color=COLORS[p], edgecolor='white', lw=0.5,
                   label=PROTO_LABELS[p].replace('\n',' ') if idx == 0 else '')
        note = "↑ better" if hb else "↓ better"
        ax.set_ylabel(yl, fontsize=10); ax.set_xticks(x + w)
        ax.set_xticklabels(['Low', 'Medium', 'High'], fontsize=9)
        ax.set_title(f'{yl}  ({note})', fontsize=11, fontweight='bold')
        if all_vals and max(all_vals) > 0:
            ax.set_ylim(0, max(all_vals) * 1.25)

    handles = [plt.Rectangle((0,0),1,1, fc=COLORS[p]) for p in PROTOCOLS]
    labels = [PROTO_LABELS[p].replace('\n',' ') for p in PROTOCOLS]
    fig.legend(handles, labels, loc='lower center', ncol=3, fontsize=12, bbox_to_anchor=(0.5, -0.02))
    fig.suptitle('Comprehensive Performance — Averaged Across All Junctions',
                 fontsize=16, fontweight='bold', y=1.02)
    plt.savefig(os.path.join(outdir, '11_combined_dashboard.png'))
    plt.savefig(os.path.join(outdir, '11_combined_dashboard.pdf'))
    plt.close()
    print("  [OK] 11_combined_dashboard")

def plot_dead_nodes(data, outdir):
    fig, axes = plt.subplots(1, 3, figsize=(18, 7), sharey=True)
    for idx, j in enumerate(JUNCTIONS):
        x = np.arange(len(DENSITIES)); w = 0.25
        all_vals = []
        for i, p in enumerate(PROTOCOLS):
            vals = [val(data, p, j, d, 'DeadNodes') for d in DENSITIES]
            all_vals.extend(vals)
            bars = axes[idx].bar(x + i*w, vals, w,
                label=PROTO_LABELS[p].replace('\n',' ') if idx==0 else '',
                color=COLORS[p], edgecolor='white', lw=0.8)
            for b, v in zip(bars, vals):
                if v > 0:
                    axes[idx].text(b.get_x()+b.get_width()/2, b.get_height()*1.01,
                        f'{v:.0f}', ha='center', va='bottom', fontsize=8, fontweight='bold')
        axes[idx].set_xticks(x + w)
        axes[idx].set_xticklabels([DENS_LABELS[d] for d in DENSITIES], fontsize=9)
        axes[idx].set_title(JUNC_LABELS[j], fontsize=12)
        if idx == 0: axes[idx].set_ylabel('Projected Dead Nodes')
        axes[idx].yaxis.set_major_locator(MaxNLocator(integer=True))
        if all_vals:
            axes[idx].set_ylim(0, max(max(all_vals)*1.3, 1))
    axes[0].legend(fontsize=9)
    fig.suptitle(f'Dead Nodes on a {get_battery_label(data=data)} Battery Budget (Lower is Better)\n(node is dead if lifetime < simulation time)',
                 fontsize=14, fontweight='bold', y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '12_dead_nodes.png'))
    plt.savefig(os.path.join(outdir, '12_dead_nodes.pdf'))
    plt.close()
    print("  [OK] 12_dead_nodes")

def write_summary_csv(data, outdir):
    fp = os.path.join(outdir, 'summary_table.csv')
    keys = ['BatteryJ','AvgEnergyConsumed','AvgResidualEnergy','AvgDrainRate','EnergyStdDev',
            'NetworkLifetime','PacketDeliveryRatio','AvgEndToEndDelay','AvgThroughput','ControlOverhead','DeadNodes']
    with open(fp, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Protocol','Junction','Density','Vehicles'] + keys)
        for p in PROTOCOLS:
            for j in JUNCTIONS:
                for d in DENSITIES:
                    dd = data[p][j][d]
                    if not dd: continue
                    row = [PROTO_LABELS[p].replace('\n',' '), JUNC_LABELS[j], d,
                           dd.get('NumVehicles','')]
                    for k in keys: row.append(f"{float(dd.get(k,0)):.4f}")
                    w.writerow(row)
    print(f"  [OK] summary_table.csv")

def write_corridor_summary_csv(cdata, outdir):
    fp = os.path.join(outdir, 'summary_table_corridor.csv')
    keys = ['BatteryJ','AvgEnergyConsumed','AvgResidualEnergy','AvgDrainRate','EnergyStdDev',
            'NetworkLifetime','PacketDeliveryRatio','AvgEndToEndDelay','AvgThroughput','ControlOverhead','DeadNodes']
    with open(fp, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Protocol','Scenario','Density','Vehicles','NumRsu'] + keys)
        for p in PROTOCOLS:
            for d in DENSITIES:
                dd = cdata[p].get(d)
                if not dd: continue
                row = [PROTO_LABELS[p].replace('\n',' '),
                       'Kalanki-Koteshwor Corridor', d,
                       dd.get('NumVehicles',''), dd.get('NumRsu','')]
                for k in keys: row.append(f"{float(dd.get(k,0)):.4f}")
                w.writerow(row)
    print(f"  [OK] summary_table_corridor.csv")

def load_corridor_data(indir):
    """Load corridor CSVs (junction='corridor'). Returns dict keyed by protocol/density."""
    data, node_data = {}, {}
    for p in PROTOCOLS:
        data[p], node_data[p] = {}, {}
        for d in DENSITIES:
            fp = os.path.join(indir, f"{PROTO_FILES[p]}_corridor_{d}.csv")
            if os.path.exists(fp):
                m = {}
                with open(fp) as f:
                    rdr = csv.reader(f); next(rdr)
                    for row in rdr:
                        if len(row)>=2:
                            try: m[row[0]]=float(row[1])
                            except: m[row[0]]=row[1]
                data[p][d] = m
            else: data[p][d] = None

            nfp = os.path.join(indir, f"{PROTO_FILES[p]}_corridor_{d}_nodes.csv")
            if os.path.exists(nfp):
                rows = []
                with open(nfp) as f:
                    rdr = csv.reader(f); hdr = next(rdr)
                    for row in rdr:
                        if len(row) >= 2:
                            rec = {}
                            for h, v in zip(hdr, row):
                                try: rec[h] = float(v)
                                except: rec[h] = v
                            rows.append(rec)
                node_data[p][d] = rows
            else: node_data[p][d] = None
    return data, node_data

def cval(cdata, proto, dens, key):
    d = cdata[proto].get(dens)
    if d and key in d: return float(d[key])
    return 0.0

def plot_corridor_metric(cdata, outdir, metric, ylabel, basename, higher_better=True):
    """Single-panel corridor bar group: x=density, bars=3 protocols."""
    fig, ax = plt.subplots(figsize=(10, 6.5))
    x = np.arange(len(DENSITIES)); w = 0.25
    all_vals = []
    for i, p in enumerate(PROTOCOLS):
        vals = [cval(cdata, p, d, metric) for d in DENSITIES]
        all_vals.extend(vals)
        bars = ax.bar(x + i*w, vals, w, label=PROTO_LABELS[p].replace('\n',' '),
                      color=COLORS[p], edgecolor='white', lw=0.8)
        for b, v in zip(bars, vals):
            if v >= 1000:   lbl = f'{v:.0f}'
            elif v >= 10:   lbl = f'{v:.1f}'
            else:           lbl = f'{v:.2f}'
            ax.text(b.get_x()+b.get_width()/2, b.get_height()*1.01,
                    lbl, ha='center', va='bottom', fontsize=8, fontweight='bold')
    ax.set_xticks(x + w)
    ax.set_xticklabels([CORRIDOR_DENS_LABELS[d] for d in DENSITIES], fontsize=10)
    ax.set_ylabel(ylabel, fontsize=11)
    note = "(higher = better)" if higher_better else "(lower = better)"
    ax.set_title(f'{ylabel}\nKalanki–Koteshwor Corridor (8 km, 9 RSUs) — {note}',
                 fontsize=12, fontweight='bold')
    ax.legend(fontsize=9)
    if all_vals and max(all_vals) > 0:
        ax.set_ylim(0, max(all_vals) * 1.25)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, f'{basename}.png'))
    plt.savefig(os.path.join(outdir, f'{basename}.pdf'))
    plt.close()
    print(f"  [OK] {basename}")

def plot_corridor_dashboard(cdata, outdir):
    metrics = [
        ('AvgDrainRate',         'Avg Drain Rate (J/s)',  False),
        ('NetworkLifetime',      'Projected Lifetime (s)', True),
        ('DeadNodes',            'Projected Dead Nodes',   False),
        ('PacketDeliveryRatio',  'PDR (%)',                True),
        ('AvgEndToEndDelay',     'Avg E2E Delay (ms)',     False),
        ('ControlOverhead',      'Control Overhead (pkts)', False),
    ]
    fig = plt.figure(figsize=(20, 13))
    gs = gridspec.GridSpec(2, 3, hspace=0.42, wspace=0.3)
    x = np.arange(len(DENSITIES)); w = 0.25
    for idx, (mk, yl, hb) in enumerate(metrics):
        ax = fig.add_subplot(gs[idx // 3, idx % 3])
        all_vals = []
        for i, p in enumerate(PROTOCOLS):
            vals = [cval(cdata, p, d, mk) for d in DENSITIES]
            all_vals.extend(vals)
            ax.bar(x + i*w, vals, w, color=COLORS[p], edgecolor='white', lw=0.5,
                   label=PROTO_LABELS[p].replace('\n',' ') if idx == 0 else '')
        note = "↑ better" if hb else "↓ better"
        ax.set_ylabel(yl, fontsize=10)
        ax.set_xticks(x + w)
        ax.set_xticklabels([CORRIDOR_DENS_LABELS[d] for d in DENSITIES], fontsize=9)
        ax.set_title(f'{yl}  ({note})', fontsize=11, fontweight='bold')
        if all_vals and max(all_vals) > 0:
            ax.set_ylim(0, max(all_vals) * 1.25)
    handles = [plt.Rectangle((0,0),1,1, fc=COLORS[p]) for p in PROTOCOLS]
    labels = [PROTO_LABELS[p].replace('\n',' ') for p in PROTOCOLS]
    fig.legend(handles, labels, loc='lower center', ncol=3, fontsize=12, bbox_to_anchor=(0.5, -0.02))
    fig.suptitle('Kalanki–Koteshwor Corridor Performance (8 km × 30 m, 9 RSUs)',
                 fontsize=16, fontweight='bold', y=1.00)
    plt.savefig(os.path.join(outdir, '19_corridor_dashboard.png'))
    plt.savefig(os.path.join(outdir, '19_corridor_dashboard.pdf'))
    plt.close()
    print("  [OK] 19_corridor_dashboard")

def plot_heatmap(data, outdir, scope='junction'):
    """Heatmap: rows=protocol, cols=density, color=metric value. One panel per metric."""
    metrics = [
        ('AvgDrainRate',        'Drain Rate (J/s)',  'Reds',   False),
        ('PacketDeliveryRatio', 'PDR (%)',           'Greens', True),
        ('AvgEndToEndDelay',    'Delay (ms)',        'Reds',   False),
        ('NetworkLifetime',     'Lifetime (s)',      'Greens', True),
    ]
    fig, axes = plt.subplots(1, 4, figsize=(22, 5.5))
    for ax, (mk, lbl, cmap, hb) in zip(axes, metrics):
        mat = np.zeros((len(PROTOCOLS), len(DENSITIES)))
        for i, p in enumerate(PROTOCOLS):
            for j, d in enumerate(DENSITIES):
                if scope == 'junction':
                    mat[i,j] = np.mean([val(data, p, jn, d, mk) for jn in JUNCTIONS])
                else:
                    mat[i,j] = cval(data, p, d, mk)
        im = ax.imshow(mat, cmap=cmap, aspect='auto')
        ax.set_xticks(range(len(DENSITIES)))
        labels = [DENS_LABELS[d] for d in DENSITIES] if scope == 'junction' \
                 else [CORRIDOR_DENS_LABELS[d] for d in DENSITIES]
        ax.set_xticklabels(labels, fontsize=9)
        ax.set_yticks(range(len(PROTOCOLS)))
        ax.set_yticklabels(['AODV','SDN','EA-SDN'], fontsize=10)
        for i in range(len(PROTOCOLS)):
            for j in range(len(DENSITIES)):
                ax.text(j, i, f'{mat[i,j]:.2f}' if mat[i,j] < 100 else f'{mat[i,j]:.0f}',
                        ha='center', va='center', fontsize=10, fontweight='bold',
                        color='white' if mat[i,j] > mat.mean() else 'black')
        arrow = '↑' if hb else '↓'
        ax.set_title(f'{lbl}  ({arrow} better)', fontsize=11, fontweight='bold')
        plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    title = 'Performance Heatmap — Junction Average' if scope == 'junction' \
            else 'Performance Heatmap — Corridor (Kalanki–Koteshwor)'
    fig.suptitle(title, fontsize=14, fontweight='bold', y=1.05)
    plt.tight_layout()
    suffix = '' if scope == 'junction' else '_corridor'
    plt.savefig(os.path.join(outdir, f'20_heatmap{suffix}.png'))
    plt.savefig(os.path.join(outdir, f'20_heatmap{suffix}.pdf'))
    plt.close()
    print(f"  [OK] 20_heatmap{suffix}")

def plot_cdf(node_data, outdir, scope='junction'):
    """CDF of per-node drain rate. Tells you what fraction of nodes are below a threshold."""
    fig, axes = plt.subplots(1, 3, figsize=(18, 6), sharey=True)
    for di, d in enumerate(DENSITIES):
        ax = axes[di]
        for p in PROTOCOLS:
            all_drains = []
            if scope == 'junction':
                for j in JUNCTIONS:
                    rows = node_data[p][j][d]
                    if rows: all_drains.extend([r['DrainRate'] for r in rows])
            else:
                rows = node_data[p].get(d)
                if rows: all_drains.extend([r['DrainRate'] for r in rows])
            if not all_drains: continue
            xs = np.sort(all_drains)
            ys = np.arange(1, len(xs)+1) / len(xs)
            ax.plot(xs, ys, lw=2.5, color=COLORS[p], label=PROTO_LABELS[p].replace('\n',' '))
        labels = DENS_LABELS if scope == 'junction' else CORRIDOR_DENS_LABELS
        ax.set_title(f'{labels[d]}', fontsize=11, fontweight='bold')
        ax.set_xlabel('Drain Rate (J/s)', fontsize=10)
        if di == 0: ax.set_ylabel('Cumulative Fraction of Nodes', fontsize=10)
        ax.legend(fontsize=8, loc='lower right')
        ax.set_ylim(0, 1.02)
    title = 'Per-Node Drain Rate CDF — Junctions' if scope == 'junction' \
            else 'Per-Node Drain Rate CDF — Corridor'
    fig.suptitle(title + '\n(curves further LEFT = better; flat plateau = many nodes at same drain)',
                 fontsize=13, fontweight='bold', y=1.04)
    plt.tight_layout()
    suffix = '' if scope == 'junction' else '_corridor'
    plt.savefig(os.path.join(outdir, f'21_cdf_drain{suffix}.png'))
    plt.savefig(os.path.join(outdir, f'21_cdf_drain{suffix}.pdf'))
    plt.close()
    print(f"  [OK] 21_cdf_drain{suffix}")

def plot_tradeoff_scatter(data, outdir, scope='junction'):
    """Energy-vs-PDR Pareto scatter. Lower-right corner = best tradeoff."""
    fig, ax = plt.subplots(figsize=(10, 7))
    markers = {'low': 'o', 'medium': 's', 'high': '^'}
    for p in PROTOCOLS:
        for d in DENSITIES:
            if scope == 'junction':
                e = np.mean([val(data, p, j, d, 'AvgDrainRate') for j in JUNCTIONS])
                pdr = np.mean([val(data, p, j, d, 'PacketDeliveryRatio') for j in JUNCTIONS])
            else:
                e = cval(data, p, d, 'AvgDrainRate')
                pdr = cval(data, p, d, 'PacketDeliveryRatio')
            if e == 0 and pdr == 0: continue
            ax.scatter(e, pdr, s=260, c=COLORS[p], marker=markers[d],
                       edgecolors='black', lw=1.5, alpha=0.85, zorder=3)
    # Legend
    proto_handles = [plt.Line2D([0],[0], marker='o', color='w',
                     markerfacecolor=COLORS[p], ms=12, mec='black',
                     label=PROTO_LABELS[p].replace('\n',' ')) for p in PROTOCOLS]
    dens_handles = [plt.Line2D([0],[0], marker=markers[d], color='w',
                     markerfacecolor='gray', ms=12, mec='black',
                     label=DENS_LABELS[d] if scope == 'junction' else CORRIDOR_DENS_LABELS[d])
                    for d in DENSITIES]
    leg1 = ax.legend(handles=proto_handles, loc='upper right', title='Protocol', fontsize=9)
    ax.add_artist(leg1)
    ax.legend(handles=dens_handles, loc='lower left', title='Density', fontsize=9)
    ax.set_xlabel('Drain Rate (J/s)  ← lower is better', fontsize=11)
    ax.set_ylabel('Packet Delivery Ratio (%)  → higher is better', fontsize=11)
    title = 'Energy–PDR Tradeoff — Junctions' if scope == 'junction' \
            else 'Energy–PDR Tradeoff — Corridor'
    ax.set_title(title + '\n(top-left corner = ideal)', fontsize=13, fontweight='bold')
    plt.tight_layout()
    suffix = '' if scope == 'junction' else '_corridor'
    plt.savefig(os.path.join(outdir, f'22_tradeoff{suffix}.png'))
    plt.savefig(os.path.join(outdir, f'22_tradeoff{suffix}.pdf'))
    plt.close()
    print(f"  [OK] 22_tradeoff{suffix}")

def plot_violin(node_data, outdir, scope='junction'):
    """Violin plot of per-node drain rate (richer than boxplot — shows distribution shape)."""
    fig, axes = plt.subplots(1, 3, figsize=(18, 6), sharey=True)
    for di, d in enumerate(DENSITIES):
        ax = axes[di]
        bdata = []
        for p in PROTOCOLS:
            vals = []
            if scope == 'junction':
                for j in JUNCTIONS:
                    rows = node_data[p][j][d]
                    if rows: vals.extend([r['DrainRate'] for r in rows])
            else:
                rows = node_data[p].get(d)
                if rows: vals = [r['DrainRate'] for r in rows]
            bdata.append(vals if vals else [0])
        parts = ax.violinplot(bdata, showmeans=True, showmedians=True, widths=0.7)
        for i, pc in enumerate(parts['bodies']):
            pc.set_facecolor(COLORS_L[PROTOCOLS[i]])
            pc.set_edgecolor(COLORS[PROTOCOLS[i]])
            pc.set_alpha(0.85); pc.set_linewidth(1.5)
        for partname in ('cbars','cmins','cmaxes','cmeans','cmedians'):
            if partname in parts: parts[partname].set_color('black')
        ax.set_xticks([1,2,3])
        ax.set_xticklabels(['AODV','SDN','EA-SDN'], fontsize=10)
        labels = DENS_LABELS if scope == 'junction' else CORRIDOR_DENS_LABELS
        ax.set_title(f'{labels[d]}', fontsize=11, fontweight='bold')
        if di == 0: ax.set_ylabel('Drain Rate (J/s)', fontsize=10)
    title = 'Per-Node Drain Rate Violin — Junctions' if scope == 'junction' \
            else 'Per-Node Drain Rate Violin — Corridor'
    fig.suptitle(title + '\n(width = density of nodes at that drain rate; bimodal shape = energy-aware split)',
                 fontsize=13, fontweight='bold', y=1.04)
    plt.tight_layout()
    suffix = '' if scope == 'junction' else '_corridor'
    plt.savefig(os.path.join(outdir, f'23_violin{suffix}.png'))
    plt.savefig(os.path.join(outdir, f'23_violin{suffix}.pdf'))
    plt.close()
    print(f"  [OK] 23_violin{suffix}")

def plot_density_lines(data, outdir, scope='junction'):
    """Line plot: x=density, y=metric, one line per protocol. Trend visualization."""
    metrics = [
        ('AvgDrainRate',        'Drain Rate (J/s)',     False),
        ('PacketDeliveryRatio', 'PDR (%)',              True),
        ('AvgEndToEndDelay',    'Delay (ms)',           False),
        ('ControlOverhead',     'Control Overhead',     False),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(14, 11))
    axes = axes.flatten()
    x = np.arange(len(DENSITIES))
    labels = [DENS_LABELS[d] for d in DENSITIES] if scope == 'junction' \
             else [CORRIDOR_DENS_LABELS[d] for d in DENSITIES]
    for ax, (mk, lbl, hb) in zip(axes, metrics):
        for p in PROTOCOLS:
            if scope == 'junction':
                ys = [np.mean([val(data, p, j, d, mk) for j in JUNCTIONS]) for d in DENSITIES]
            else:
                ys = [cval(data, p, d, mk) for d in DENSITIES]
            ax.plot(x, ys, marker='o', ms=11, lw=2.8, color=COLORS[p],
                    label=PROTO_LABELS[p].replace('\n',' '),
                    markeredgecolor='black', markeredgewidth=1.2)
            for xi, yi in zip(x, ys):
                offset = max(ys) * 0.025 if max(ys) > 0 else 0.01
                ax.text(xi, yi + offset, f'{yi:.2f}' if yi < 100 else f'{yi:.0f}',
                        ha='center', fontsize=8, fontweight='bold')
        ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=9)
        arrow = '↑ better' if hb else '↓ better'
        ax.set_title(f'{lbl}  ({arrow})', fontsize=12, fontweight='bold')
        ax.legend(fontsize=8, loc='best')
        ax.grid(True, alpha=0.3)
    title = 'Trend Across Density — Junctions' if scope == 'junction' \
            else 'Trend Across Density — Corridor'
    fig.suptitle(title, fontsize=15, fontweight='bold', y=1.00)
    plt.tight_layout()
    suffix = '' if scope == 'junction' else '_corridor'
    plt.savefig(os.path.join(outdir, f'24_density_lines{suffix}.png'))
    plt.savefig(os.path.join(outdir, f'24_density_lines{suffix}.pdf'))
    plt.close()
    print(f"  [OK] 24_density_lines{suffix}")

# ========================================================================
# Plot registry: maps friendly names to (function, requires_node_data)
# ========================================================================
EXTRA_PLOTS = {
    'heatmap':  ('Performance heatmap (protocol × density)', plot_heatmap, False),
    'cdf':      ('CDF of per-node drain rate',                plot_cdf,    True),
    'tradeoff': ('Energy–PDR tradeoff scatter',               plot_tradeoff_scatter, False),
    'violin':   ('Per-node drain rate violin plot',           plot_violin, True),
    'lines':    ('Trend across density (line plot)',          plot_density_lines, False),
}

def main():
    parser = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Optional plot types (use --plots):
  heatmap   Performance heatmap (protocol x density grid)
  cdf       CDF of per-node drain rate
  tradeoff  Energy-PDR tradeoff scatter (Pareto-style)
  violin    Per-node drain rate violin plot
  lines     Trend across density (line plot)
  all       All of the above

Examples:
  python3 compare_results.py --input-dir ./results/ --output-dir ./plots/
  python3 compare_results.py --input-dir ./results/ --plots heatmap,cdf
  python3 compare_results.py --input-dir ./results/ --plots all
  python3 compare_results.py --list-plots
""")
    parser.add_argument('--input-dir', default='./results/')
    parser.add_argument('--output-dir', default='./plots/')
    parser.add_argument('--plots', default='',
                        help='Comma-separated optional plots: heatmap,cdf,tradeoff,violin,lines (or "all")')
    parser.add_argument('--list-plots', action='store_true',
                        help='List available optional plot types and exit')
    args = parser.parse_args()

    if args.list_plots:
        print("\nAvailable optional plot types:\n")
        for k, (desc, _, needs_node) in EXTRA_PLOTS.items():
            tag = ' (needs *_nodes.csv)' if needs_node else ''
            print(f"  {k:10s} — {desc}{tag}")
        print("\nUsage: --plots heatmap,cdf,tradeoff   (or 'all')\n")
        sys.exit(0)

    os.makedirs(args.output_dir, exist_ok=True)

    print("=" * 60)
    print("  VANET Comparative Analysis v8")
    print("  AODV vs SDN (OLSR) vs Energy-Aware SDN")
    print("=" * 60)

    data, node_data = load_data(args.input_dir)
    has = any(data[p][j][d] is not None for p in PROTOCOLS for j in JUNCTIONS for d in DENSITIES)
    if not has:
        print("\n  [ERROR] No CSVs found in", args.input_dir)
        sys.exit(1)

    print("\n  Generating standard plots...\n")

    plot_per_junction_metric(data, args.output_dir, 'AvgEnergyConsumed',
                             'Avg Energy Consumed (J)', '01_energy_consumed', False)
    plot_per_junction_metric(data, args.output_dir, 'AvgDrainRate',
                             'Avg Drain Rate (J/s)', '02_drain_rate', False)
    plot_per_junction_metric(data, args.output_dir, 'NetworkLifetime',
                             'Projected Lifetime (s)', '03_network_lifetime', True)
    plot_per_junction_metric(data, args.output_dir, 'PacketDeliveryRatio',
                             'Packet Delivery Ratio (%)', '04_pdr', True)
    plot_per_junction_metric(data, args.output_dir, 'AvgThroughput',
                             'Avg Throughput (kbps)', '04b_throughput', True)
    plot_per_junction_metric(data, args.output_dir, 'AvgEndToEndDelay',
                             'Avg End-to-End Delay (ms)', '05_delay', False)
    plot_per_junction_metric(data, args.output_dir, 'ControlOverhead',
                             'Control Overhead (pkts)', '06_control_overhead', False)

    plot_drain_rate_box(data, node_data, args.output_dir)
    plot_projected_lifetime_box(data, node_data, args.output_dir)
    plot_radar(data, args.output_dir)
    plot_improvement(data, args.output_dir)
    plot_combined_dashboard(data, args.output_dir)
    plot_dead_nodes(data, args.output_dir)
    write_summary_csv(data, args.output_dir)

    # === Corridor scenario (auto-detect) ===
    cdata, cnode = load_corridor_data(args.input_dir)
    has_corridor = any(cdata[p][d] is not None for p in PROTOCOLS for d in DENSITIES)
    if has_corridor:
        print("\n  Corridor data detected — generating corridor plots...\n")
        plot_corridor_metric(cdata, args.output_dir, 'AvgEnergyConsumed',
                             'Avg Energy Consumed (J)', '13_corridor_energy', False)
        plot_corridor_metric(cdata, args.output_dir, 'AvgDrainRate',
                             'Avg Drain Rate (J/s)', '14_corridor_drain', False)
        plot_corridor_metric(cdata, args.output_dir, 'NetworkLifetime',
                             'Projected Lifetime (s)', '15_corridor_lifetime', True)
        plot_corridor_metric(cdata, args.output_dir, 'PacketDeliveryRatio',
                             'Packet Delivery Ratio (%)', '16_corridor_pdr', True)
        plot_corridor_metric(cdata, args.output_dir, 'AvgThroughput',
                             'Avg Throughput (kbps)', '16b_corridor_throughput', True)
        plot_corridor_metric(cdata, args.output_dir, 'AvgEndToEndDelay',
                             'Avg End-to-End Delay (ms)', '17_corridor_delay', False)
        plot_corridor_metric(cdata, args.output_dir, 'ControlOverhead',
                             'Control Overhead (pkts)', '18_corridor_ctrl', False)
        plot_corridor_dashboard(cdata, args.output_dir)
        write_corridor_summary_csv(cdata, args.output_dir)

    # === Optional plots (--plots flag) ===
    if args.plots:
        requested = [p.strip() for p in args.plots.split(',') if p.strip()]
        if 'all' in requested:
            requested = list(EXTRA_PLOTS.keys())
        unknown = [p for p in requested if p not in EXTRA_PLOTS]
        if unknown:
            print(f"\n  [WARN] Unknown plot types: {unknown}")
            print(f"  Available: {list(EXTRA_PLOTS.keys())}, or 'all'")
        valid = [p for p in requested if p in EXTRA_PLOTS]
        if valid:
            print(f"\n  Generating optional plots: {', '.join(valid)}\n")
            for name in valid:
                _, fn, needs_node = EXTRA_PLOTS[name]
                src = node_data if needs_node else data
                fn(src, args.output_dir, scope='junction')
                if has_corridor:
                    csrc = cnode if needs_node else cdata
                    fn(csrc, args.output_dir, scope='corridor')

    print(f"\n  All outputs in: {os.path.abspath(args.output_dir)}/")
    print("=" * 60)

if __name__ == '__main__':
    main()
