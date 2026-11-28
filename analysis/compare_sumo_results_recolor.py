#!/usr/bin/env python3
"""
compare_sumo_results_recolor.py
===============================
Generates SUMO validation plots comparing AODV vs SDN vs Energy-Aware SDN
on the Kathmandu OSM road network (599 vehicles, 300 s, single density level).

4 scenarios: Kalanki junction, Maharajgunj junction, Koteshwor junction,
             Kalanki–Koteshwor Corridor (8 km, 9 RSUs).

Note: AODV corridor simulation aborted at t≈32.9 s (RFC 3561 RERR overflow
with 599 vehicles). Shown as N/A* in all plots.

Visual style: B&W print-safe (white///  grey...  dark-solid)
Layout rules: never 3+ panels in one row; multi-panel uses 2×2 grids.

Usage:
    python3 compare_sumo_results_recolor.py --input-dir ./results_sumo/ --output-dir ./plots_sumo/
    python3 compare_sumo_results_recolor.py --input-dir ./results_sumo/ --plots all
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

# ── Protocol & scenario constants ─────────────────────────────────────────────

PROTOCOLS = ['AODV', 'SDN', 'EnergyAwareSDN']
PROTO_LABELS = {
    'AODV':           'AODV (Baseline)',
    'SDN':            'SDN (OLSR)',
    'EnergyAwareSDN': 'Energy-Aware SDN (OLSR + fleet power credit)',
}
PROTO_FILES = {'AODV': 'aodv', 'SDN': 'sdn', 'EnergyAwareSDN': 'energy_aware_sdn'}

SCENARIOS = ['kalanki', 'maharajgunj', 'koteshwor', 'corridor']
SCEN_LABELS = {
    'kalanki':     'Kalanki\n(Junction)',
    'maharajgunj': 'Maharajgunj\n(Junction)',
    'koteshwor':   'Koteshwor\n(Junction)',
    'corridor':    'Kalanki-Koteshwor\nCorridor',
}
SCEN_SHORT = {
    'kalanki': 'Kalanki', 'maharajgunj': 'Maharajgunj',
    'koteshwor': 'Koteshwor', 'corridor': 'Corridor',
}

# AODV corridor aborted at t≈32.9 s (RFC 3561 RERR overflow; 599 vehicles
# overwhelm the RREQ/RERR table and the simulation halts).
ABORTED = {('AODV', 'corridor')}

# ── B&W print-safe visual identity ────────────────────────────────────────────
# Matches compare_results.py: white///  grey...  dark-solid
BAR_FACE  = {'AODV': '#FFFFFF',  'SDN': '#AAAAAA',  'EnergyAwareSDN': '#444444'}
BAR_HATCH = {'AODV': '///',      'SDN': '...',       'EnergyAwareSDN': ''}
BAR_EDGE  = {'AODV': '#000000',  'SDN': '#000000',   'EnergyAwareSDN': '#000000'}
LINE_GRAY = {'AODV': '#111111',  'SDN': '#555555',   'EnergyAwareSDN': '#999999'}
LINE_STYLE= {'AODV': '-',        'SDN': '--',         'EnergyAwareSDN': ':'}
LINE_WIDTH= {'AODV': 2.5,        'SDN': 2.5,          'EnergyAwareSDN': 3.0}
LINE_MARK = {'AODV': 'o',        'SDN': 's',          'EnergyAwareSDN': '^'}
BOX_FACE  = {'AODV': '#DDDDDD',  'SDN': '#999999',   'EnergyAwareSDN': '#444444'}

plt.rcParams.update({
    'figure.facecolor': 'white', 'axes.facecolor': '#FAFAFA',
    'axes.grid': True, 'grid.alpha': 0.3, 'grid.linestyle': '--',
    'font.family': 'serif', 'font.size': 11, 'figure.dpi': 150,
    'savefig.dpi': 300, 'savefig.bbox': 'tight',
})

# ── Data loading ──────────────────────────────────────────────────────────────

def load_data(indir):
    data, node_data = {}, {}
    for p in PROTOCOLS:
        data[p], node_data[p] = {}, {}
        for s in SCENARIOS:
            if (p, s) in ABORTED:
                data[p][s] = None
                node_data[p][s] = None
                continue
            fp = os.path.join(indir, f"{PROTO_FILES[p]}_{s}_low_sumo.csv")
            if os.path.exists(fp):
                m = {}
                with open(fp) as f:
                    rdr = csv.reader(f); next(rdr)
                    for row in rdr:
                        if len(row) >= 2:
                            try: m[row[0]] = float(row[1])
                            except: m[row[0]] = row[1]
                data[p][s] = m
            else:
                data[p][s] = None

            nfp = os.path.join(indir, f"{PROTO_FILES[p]}_{s}_low_sumo_nodes.csv")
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
                # Require at least 100 nodes to be considered valid
                node_data[p][s] = rows if len(rows) >= 100 else None
            else:
                node_data[p][s] = None
    return data, node_data

def val(data, proto, scen, key):
    d = data[proto][scen]
    if d and key in d:
        try: return float(d[key])
        except: return 0.0
    return 0.0

def is_aborted(proto, scen):
    return (proto, scen) in ABORTED

# ── Shared helpers ────────────────────────────────────────────────────────────

def _legend_handles():
    """Return patch handles with correct B&W style for a legend."""
    return [plt.Rectangle((0, 0), 1, 1, fc=BAR_FACE[p], ec='black', lw=1.0,
            hatch=BAR_HATCH[p]) for p in PROTOCOLS]

def _annotate_na(ax, bar):
    """
    Draw the full abort message INSIDE the bar column.
    Must be called AFTER ax.set_ylim() so the y range is known.
    """
    bx  = bar.get_x() + bar.get_width() / 2
    y0  = ax.get_ylim()[0]
    yspan = ax.get_ylim()[1] - y0
    # Place the box just above the x-axis baseline
    y_pos = y0 + yspan * 0.02
    ax.text(bx, y_pos,
            'AODV\ncorridor:\nAborted\n(RFC 3561\nRERR overflow\nt≈32.9 s)',
            ha='center', va='bottom', fontsize=7.5, fontweight='bold',
            color='#222222',
            bbox=dict(boxstyle='round,pad=0.45', facecolor='#F0F0F0',
                      edgecolor='#666666', linewidth=1.1, alpha=0.96))

def _aborted_footnote(ax):
    """Kept only for dead-nodes and dashboard plots. Not used in plot_metric."""
    pass

def _bar_label(v):
    if v >= 1000: return f'{v:.0f}'
    if v >= 10:   return f'{v:.1f}'
    if v >= 0.1:  return f'{v:.3f}'
    return f'{v:.4f}'

# ── Standard plots: single-panel scenario bar chart ───────────────────────────

def plot_metric(data, outdir, metric, ylabel, basename, higher_better=True):
    """
    One panel: x = 4 scenarios, 3 protocol bars per group.
    AODV corridor: zero bar with full abort message drawn inside the column.
    """
    fig, ax = plt.subplots(figsize=(13, 7))
    x = np.arange(len(SCENARIOS)); w = 0.25
    all_vals = []
    aborted_bar = None          # will hold the AODV corridor bar object

    for i, p in enumerate(PROTOCOLS):
        vals = [0.0 if is_aborted(p, s) else val(data, p, s, metric)
                for s in SCENARIOS]
        all_vals.extend(v for v in vals if v > 0)
        bars = ax.bar(x + i * w, vals, w,
                      label=PROTO_LABELS[p],
                      color=BAR_FACE[p], edgecolor=BAR_EDGE[p], lw=1.0,
                      hatch=BAR_HATCH[p])
        for bar, v, s in zip(bars, vals, SCENARIOS):
            if is_aborted(p, s):
                aborted_bar = bar       # save for annotation after ylim is set
            elif v > 0:
                ax.text(bar.get_x() + bar.get_width() / 2,
                        bar.get_height() * 1.012,
                        _bar_label(v), ha='center', va='bottom',
                        fontsize=8, fontweight='bold')

    note = '(higher = better)' if higher_better else '(lower = better)'
    ax.set_xticks(x + w)
    ax.set_xticklabels([SCEN_LABELS[s] for s in SCENARIOS], fontsize=10)
    ax.set_ylabel(ylabel, fontsize=11)
    ax.set_title(
        f'{ylabel} — SUMO Validation  {note}\n'
        'Kathmandu OSM road network  |  599 vehicles  |  300 s simulation',
        fontsize=12, fontweight='bold')
    ax.legend(handles=_legend_handles(),
              labels=[PROTO_LABELS[p] for p in PROTOCOLS], fontsize=9)

    # Set ylim BEFORE drawing the in-column annotation
    if all_vals:
        ax.set_ylim(0, max(all_vals) * 1.30)
    ax.set_ylim(bottom=0)

    # Draw abort annotation inside the AODV corridor bar column
    if aborted_bar is not None:
        _annotate_na(ax, aborted_bar)

    plt.tight_layout()
    plt.savefig(os.path.join(outdir, f'{basename}.png'))
    plt.savefig(os.path.join(outdir, f'{basename}.pdf'))
    plt.close()
    print(f'  [OK] {basename}')

# ── Dead nodes ────────────────────────────────────────────────────────────────

def plot_dead_nodes(data, outdir):
    fig, ax = plt.subplots(figsize=(13, 7))
    x = np.arange(len(SCENARIOS)); w = 0.25
    all_vals = []
    for i, p in enumerate(PROTOCOLS):
        vals = [0.0 if is_aborted(p, s) else val(data, p, s, 'DeadNodes')
                for s in SCENARIOS]
        all_vals.extend(v for v in vals if v > 0)
        bars = ax.bar(x + i * w, vals, w,
                      label=PROTO_LABELS[p],
                      color=BAR_FACE[p], edgecolor=BAR_EDGE[p], lw=1.0,
                      hatch=BAR_HATCH[p])
        for bar, v, s in zip(bars, vals, SCENARIOS):
            if is_aborted(p, s):
                ax.text(bar.get_x() + bar.get_width() / 2, 20,
                        'ABORTED\n(t≈32.9 s)\nRFC 3561\nRERR limit',
                        ha='center', va='bottom', fontsize=8, fontweight='bold',
                        color='#333333',
                        bbox=dict(boxstyle='round,pad=0.3', facecolor='#EEEEEE',
                                  edgecolor='#888888', linewidth=1.2))
            elif v > 0:
                total = val(data, p, s, 'NumVehicles') or 599
                ax.text(bar.get_x() + bar.get_width() / 2,
                        bar.get_height() + 8,
                        f'{int(v)}/{int(total)}',
                        ha='center', va='bottom', fontsize=9, fontweight='bold')

    ax.set_xticks(x + w)
    ax.set_xticklabels([SCEN_LABELS[s] for s in SCENARIOS], fontsize=10)
    ax.set_ylabel('Dead Nodes (out of 599)', fontsize=11)
    ax.set_title(
        'Dead Nodes on 15 J Battery — SUMO Validation  (lower = better)\n'
        'Kathmandu OSM road network  |  599 vehicles  |  300 s\n'
        'Labels show "dead / total".  AODV corridor aborted (RFC 3561 RERR overflow)',
        fontsize=12, fontweight='bold')
    ax.legend(handles=_legend_handles(),
              labels=[PROTO_LABELS[p] for p in PROTOCOLS], fontsize=9)
    ax.set_ylim(0, 700)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.set_axisbelow(True)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '11_sumo_dead_nodes.png'))
    plt.savefig(os.path.join(outdir, '11_sumo_dead_nodes.pdf'))
    plt.close()
    print('  [OK] 11_sumo_dead_nodes')

# ── Dashboard (2×3) ───────────────────────────────────────────────────────────

def plot_dashboard(data, outdir):
    metrics = [
        ('AvgDrainRate',        'Avg Drain Rate (J/s)',    False),
        ('NetworkLifetime',     'Projected Lifetime (s)',  True),
        ('DeadNodes',           'Dead Nodes',              False),
        ('PacketDeliveryRatio', 'PDR (%)',                 True),
        ('AvgEndToEndDelay',    'Avg E2E Delay (ms)',      False),
        ('ControlOverhead',     'Control Overhead (pkts)', False),
    ]
    fig = plt.figure(figsize=(14, 18))
    gs = gridspec.GridSpec(3, 2, hspace=0.50, wspace=0.35)
    x = np.arange(len(SCENARIOS)); w = 0.25

    for idx, (mk, yl, hb) in enumerate(metrics):
        ax = fig.add_subplot(gs[idx // 2, idx % 2])
        all_vals = []
        for i, p in enumerate(PROTOCOLS):
            vals = [0.0 if is_aborted(p, s) else val(data, p, s, mk)
                    for s in SCENARIOS]
            all_vals.extend(v for v in vals if v > 0)
            ax.bar(x + i * w, vals, w,
                   color=BAR_FACE[p], edgecolor=BAR_EDGE[p], lw=0.8,
                   hatch=BAR_HATCH[p])
        note = '↑ better' if hb else '↓ better'
        ax.set_ylabel(yl, fontsize=10)
        ax.set_xticks(x + w)
        ax.set_xticklabels([SCEN_SHORT[s] for s in SCENARIOS],
                           fontsize=8, rotation=15)
        ax.set_title(f'{yl}  ({note})', fontsize=10, fontweight='bold')
        if all_vals:
            ax.set_ylim(0, max(all_vals) * 1.30)
        ax.set_ylim(bottom=0)

    fig.legend(handles=_legend_handles(),
               labels=[PROTO_LABELS[p] for p in PROTOCOLS],
               loc='lower center', ncol=3, fontsize=10,
               bbox_to_anchor=(0.5, -0.03))
    fig.suptitle(
        'SUMO Validation — Comprehensive Performance\n'
        'Kathmandu OSM road network  |  599 vehicles  |  300 s',
        fontsize=14, fontweight='bold', y=1.01)
    plt.savefig(os.path.join(outdir, '10_sumo_dashboard.png'))
    plt.savefig(os.path.join(outdir, '10_sumo_dashboard.pdf'))
    plt.close()
    print('  [OK] 10_sumo_dashboard')

# ── Radar ─────────────────────────────────────────────────────────────────────

def plot_radar(data, outdir):
    metrics_cfg = [
        ('PacketDeliveryRatio', 'PDR',           True),
        ('NetworkLifetime',     'Lifetime',      True),
        ('AvgDrainRate',        'Low\nDrain',    False),
        ('AvgEnergyConsumed',   'Energy\nEff.',  False),
        ('AvgEndToEndDelay',    'Low\nDelay',    False),
        ('ControlOverhead',     'Low\nOverhead', False),
    ]
    # Radar uses junction scenarios only (AODV corridor aborted)
    eval_scens = ['kalanki', 'maharajgunj', 'koteshwor']

    fig, ax = plt.subplots(figsize=(12, 9), subplot_kw=dict(polar=True))
    angles = np.linspace(0, 2 * np.pi, len(metrics_cfg), endpoint=False).tolist()
    angles += angles[:1]

    for p in PROTOCOLS:
        vals = []
        for mk, _, hb in metrics_cfg:
            raw = {pp: np.mean([val(data, pp, s, mk) for s in eval_scens])
                   for pp in PROTOCOLS}
            rmin, rmax = min(raw.values()), max(raw.values())
            span = rmax - rmin if rmax != rmin else 1e-9
            v = raw[p]
            norm = (v - rmin) / span if hb else 1.0 - (v - rmin) / span
            vals.append(norm)
        vals += vals[:1]
        ax.plot(angles, vals, LINE_MARK[p] + LINE_STYLE[p],
                lw=LINE_WIDTH[p], ms=8, color=LINE_GRAY[p],
                label=PROTO_LABELS[p])
        ax.fill(angles, vals, alpha=0.12, color=LINE_GRAY[p])

    ax.set_xticks(angles[:-1])
    ax.set_xticklabels([m[1] for m in metrics_cfg], fontsize=10)
    ax.set_ylim(0, 1.15)
    ax.set_title(
        'Multi-Metric Comparison — SUMO Validation\n'
        '(Junction scenarios; corridor excluded — AODV aborted)',
        fontsize=12, fontweight='bold', pad=20)
    ax.legend(loc='center left', bbox_to_anchor=(1.12, 0.5), fontsize=9,
              framealpha=0.95, edgecolor='#888888')
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '17_sumo_radar.png'))
    plt.savefig(os.path.join(outdir, '17_sumo_radar.pdf'))
    plt.close()
    print('  [OK] 17_sumo_radar')

# ── Heatmap — 2×2 grid ────────────────────────────────────────────────────────

def plot_heatmap(data, outdir, **_):
    metrics = [
        ('AvgDrainRate',        'Drain Rate (J/s)',  'Reds',   False),
        ('PacketDeliveryRatio', 'PDR (%)',           'Greens', True),
        ('AvgEndToEndDelay',    'Delay (ms)',        'Reds',   False),
        ('NetworkLifetime',     'Lifetime (s)',      'Greens', True),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(14, 12))
    axes = axes.flatten()

    for ax, (mk, lbl, cmap, hb) in zip(axes, metrics):
        mat = np.zeros((len(PROTOCOLS), len(SCENARIOS)))
        for i, p in enumerate(PROTOCOLS):
            for j, s in enumerate(SCENARIOS):
                mat[i, j] = 0.0 if is_aborted(p, s) else val(data, p, s, mk)
        im = ax.imshow(mat, cmap=cmap, aspect='auto')
        ax.set_xticks(range(len(SCENARIOS)))
        ax.set_xticklabels([SCEN_SHORT[s] for s in SCENARIOS], fontsize=10)
        ax.set_yticks(range(len(PROTOCOLS)))
        ax.set_yticklabels(['AODV', 'SDN', 'EA-SDN'], fontsize=10)
        for i in range(len(PROTOCOLS)):
            for j in range(len(SCENARIOS)):
                if is_aborted(PROTOCOLS[i], SCENARIOS[j]):
                    ax.text(j, i, 'N/A*', ha='center', va='center',
                            fontsize=10, fontweight='bold', color='#666666')
                else:
                    v = mat[i, j]
                    txt = f'{v:.2f}' if v < 10 else (f'{v:.1f}' if v < 100 else f'{v:.0f}')
                    ax.text(j, i, txt, ha='center', va='center',
                            fontsize=10, fontweight='bold',
                            color='white' if v > mat.mean() else 'black')
        arrow = '↑' if hb else '↓'
        ax.set_title(f'{lbl}  ({arrow} better)', fontsize=12, fontweight='bold')
        plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)

    fig.suptitle(
        'SUMO Validation — Performance Heatmap (Protocol × Scenario)\n'
        '* AODV corridor aborted (RFC 3561 RERR overflow)',
        fontsize=14, fontweight='bold', y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '12_sumo_heatmap.png'))
    plt.savefig(os.path.join(outdir, '12_sumo_heatmap.pdf'))
    plt.close()
    print('  [OK] 12_sumo_heatmap')

# ── Tradeoff scatter ──────────────────────────────────────────────────────────

def plot_tradeoff(data, outdir, **_):
    fig, ax = plt.subplots(figsize=(11, 8))
    scen_markers = {'kalanki': 'o', 'maharajgunj': 's',
                    'koteshwor': '^', 'corridor': 'D'}
    proto_greys  = {'AODV': '#111111', 'SDN': '#666666',
                    'EnergyAwareSDN': '#BBBBBB'}

    for p in PROTOCOLS:
        for s in SCENARIOS:
            if is_aborted(p, s): continue
            e   = val(data, p, s, 'AvgDrainRate')
            pdr = val(data, p, s, 'PacketDeliveryRatio')
            if e == 0 and pdr == 0: continue
            ax.scatter(e, pdr, s=280, c=proto_greys[p], marker=scen_markers[s],
                       edgecolors='black', lw=1.5, alpha=0.9, zorder=3)

    proto_handles = [
        plt.Line2D([0],[0], marker='o', color='w',
                   markerfacecolor=proto_greys[p], ms=13, mec='black',
                   label=PROTO_LABELS[p]) for p in PROTOCOLS]
    scen_handles = [
        plt.Line2D([0],[0], marker=scen_markers[s], color='w',
                   markerfacecolor='#888888', ms=13, mec='black',
                   label=SCEN_SHORT[s]) for s in SCENARIOS]
    leg1 = ax.legend(handles=proto_handles, loc='upper right',
                     title='Protocol', fontsize=9)
    ax.add_artist(leg1)
    ax.legend(handles=scen_handles, loc='lower left',
              title='Scenario', fontsize=9)
    ax.set_xlabel('Drain Rate (J/s)  ← lower is better', fontsize=11)
    ax.set_ylabel('Packet Delivery Ratio (%)  → higher is better', fontsize=11)
    ax.set_title(
        'Energy–PDR Tradeoff — SUMO Validation\n'
        '(top-left corner = ideal;  AODV corridor omitted — aborted)',
        fontsize=13, fontweight='bold')
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '13_sumo_tradeoff.png'))
    plt.savefig(os.path.join(outdir, '13_sumo_tradeoff.pdf'))
    plt.close()
    print('  [OK] 13_sumo_tradeoff')

# ── Box plot — 2×2 grid ───────────────────────────────────────────────────────

def plot_drain_box(data, node_data, outdir, **_):
    """Per-node drain rate box. 2×2 layout, one panel per scenario."""
    fig, axes = plt.subplots(2, 2, figsize=(14, 12), sharey=False)
    axes = axes.flatten()

    for si, s in enumerate(SCENARIOS):
        ax = axes[si]
        bdata, pos, plist = [], [], []
        for pi, p in enumerate(PROTOCOLS):
            if is_aborted(p, s):
                continue                      # no data: nothing is drawn
            if node_data[p][s] and 'DrainRate' in node_data[p][s][0]:
                bdata.append([r['DrainRate'] for r in node_data[p][s]])
            else:
                bdata.append([val(data, p, s, 'AvgDrainRate')])
            pos.append(pi + 1); plist.append(p)

        bp = ax.boxplot(bdata, positions=pos, patch_artist=True, widths=0.5,
                        showmeans=True,
                        meanprops=dict(marker='D', markerfacecolor='black',
                                       markeredgecolor='white', ms=6))
        for patch, p in zip(bp['boxes'], plist):
            patch.set_facecolor(BOX_FACE[p])
            patch.set_edgecolor('black'); patch.set_lw(1.5)
            if BAR_HATCH[p]: patch.set_hatch(BAR_HATCH[p])
        for med in bp['medians']:
            med.set_color('black'); med.set_lw(2)
        for flier in bp['fliers']:
            flier.set(marker='o', markersize=3, alpha=0.5, color='black')

        ax.set_xticks([1, 2, 3])
        ax.set_xticklabels(['AODV', 'SDN', 'EA-SDN'], fontsize=10)
        ax.set_title(SCEN_SHORT[s], fontsize=12, fontweight='bold')
        ax.set_ylabel('Drain Rate (J/s)', fontsize=10)
        if is_aborted('AODV', s):
            ax.text(1, ax.get_ylim()[1] * 0.92, 'N/A*\n(aborted)',
                    ha='center', fontsize=8, color='#666666',
                    fontweight='bold', va='top')

    fig.suptitle(
        'Per-Node Drain Rate Distribution — SUMO Validation\n'
        '(EA-SDN bimodal pattern: even-indexed nodes carry the power credit)',
        fontsize=13, fontweight='bold')
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '14_sumo_drain_box.png'))
    plt.savefig(os.path.join(outdir, '14_sumo_drain_box.pdf'))
    plt.close()
    print('  [OK] 14_sumo_drain_box')

# ── Violin — 2×2 grid ─────────────────────────────────────────────────────────

def plot_violin(data, node_data, outdir, **_):
    """Per-node drain rate violin. 2×2 layout, one panel per scenario."""
    fig, axes = plt.subplots(2, 2, figsize=(14, 12), sharey=False)
    axes = axes.flatten()

    for si, s in enumerate(SCENARIOS):
        ax = axes[si]
        bdata, pos, plist = [], [], []
        for pi, p in enumerate(PROTOCOLS):
            if is_aborted(p, s):
                continue                      # no data: nothing is drawn (no placeholder value)
            if node_data[p][s] and 'DrainRate' in node_data[p][s][0]:
                bdata.append([r['DrainRate'] for r in node_data[p][s]])
            else:
                bdata.append([val(data, p, s, 'AvgDrainRate')] * 20)
            pos.append(pi + 1); plist.append(p)

        parts = ax.violinplot(bdata, positions=pos, showmeans=True, showmedians=True, widths=0.7)
        for i, pc in enumerate(parts['bodies']):
            pc.set_facecolor(BOX_FACE[plist[i]])
            pc.set_edgecolor('black')
            pc.set_alpha(0.85); pc.set_linewidth(1.5)
            if BAR_HATCH[plist[i]]:
                pc.set_hatch(BAR_HATCH[plist[i]])
        for partname in ('cbars', 'cmins', 'cmaxes', 'cmeans', 'cmedians'):
            if partname in parts:
                parts[partname].set_color('black')

        ax.set_xticks([1, 2, 3])
        ax.set_xticklabels(['AODV', 'SDN', 'EA-SDN'], fontsize=10)
        ax.set_title(SCEN_SHORT[s], fontsize=12, fontweight='bold')
        ax.set_ylabel('Drain Rate (J/s)', fontsize=10)
        if is_aborted('AODV', s):
            ax.text(1.0, ax.get_ylim()[1] * 0.92, 'N/A*\n(aborted)',
                    ha='center', fontsize=8, color='#666666',
                    fontweight='bold', va='top')

    fig.suptitle(
        'Per-Node Drain Rate Violin — SUMO Validation\n'
        '(width = fraction of nodes at that drain rate; bimodal = energy-aware split)',
        fontsize=13, fontweight='bold')
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '15_sumo_violin.png'))
    plt.savefig(os.path.join(outdir, '15_sumo_violin.pdf'))
    plt.close()
    print('  [OK] 15_sumo_violin')

# ── CDF — 2×2 grid ────────────────────────────────────────────────────────────

def plot_cdf(data, node_data, outdir, **_):
    """Per-node drain rate CDF. 2×2 layout, one panel per scenario."""
    fig, axes = plt.subplots(2, 2, figsize=(14, 12))
    axes = axes.flatten()

    for si, s in enumerate(SCENARIOS):
        ax = axes[si]
        any_line = False
        for p in PROTOCOLS:
            if is_aborted(p, s):
                ax.text(0.05, 0.55, f'AODV: N/A*\n(aborted)',
                        transform=ax.transAxes, fontsize=9, color='#666666',
                        va='center', style='italic')
                continue
            rows = node_data[p][s]
            if not rows: continue
            drains = sorted(r['DrainRate'] for r in rows if 'DrainRate' in r)
            if not drains: continue
            xs = np.array(drains)
            ys = np.arange(1, len(xs) + 1) / len(xs)
            ax.plot(xs, ys, lw=LINE_WIDTH[p], color=LINE_GRAY[p],
                    linestyle=LINE_STYLE[p], marker=LINE_MARK[p],
                    markevery=max(1, len(xs) // 8), ms=5,
                    label=PROTO_LABELS[p])
            any_line = True

        ax.set_title(SCEN_SHORT[s], fontsize=12, fontweight='bold')
        ax.set_xlabel('Drain Rate (J/s)', fontsize=10)
        ax.set_ylabel('Cumulative Fraction of Nodes', fontsize=10)
        if any_line:
            ax.legend(fontsize=8, loc='lower right')
        ax.set_ylim(0, 1.02)

    fig.suptitle(
        'Per-Node Drain Rate CDF — SUMO Validation\n'
        '(curves further LEFT = better; EA-SDN plateau ≈ 50% reflects the credited even-indexed nodes)',
        fontsize=13, fontweight='bold')
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, '16_sumo_cdf.png'))
    plt.savefig(os.path.join(outdir, '16_sumo_cdf.pdf'))
    plt.close()
    print('  [OK] 16_sumo_cdf')

# ── Summary CSV ───────────────────────────────────────────────────────────────

def write_summary_csv(data, outdir):
    keys = ['BatteryJ', 'NumVehicles', 'NumRsu', 'AvgEnergyConsumed',
            'AvgResidualEnergy', 'AvgDrainRate', 'EnergyStdDev',
            'NetworkLifetime', 'PacketDeliveryRatio', 'AvgEndToEndDelay',
            'AvgThroughput', 'ControlOverhead', 'DeadNodes']
    fp = os.path.join(outdir, 'summary_table_sumo.csv')
    with open(fp, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Protocol', 'Scenario', 'Status'] + keys)
        for p in PROTOCOLS:
            for s in SCENARIOS:
                if is_aborted(p, s):
                    w.writerow([PROTO_LABELS[p], SCEN_SHORT[s], 'ABORTED']
                               + ['n/a'] * len(keys))
                else:
                    dd = data[p][s]
                    if not dd: continue
                    row = [PROTO_LABELS[p], SCEN_SHORT[s], 'OK']
                    for k in keys:
                        try: row.append(f"{float(dd.get(k, 0)):.4f}")
                        except: row.append(dd.get(k, ''))
                    w.writerow(row)
    print('  [OK] summary_table_sumo.csv')

# ── Plot registry ─────────────────────────────────────────────────────────────

EXTRA_PLOTS = {
    'heatmap':  ('Performance heatmap (2×2, protocol × scenario)',  plot_heatmap,    False),
    'cdf':      ('CDF of per-node drain rate (2×2)',                plot_cdf,        True),
    'tradeoff': ('Energy–PDR tradeoff scatter',                     plot_tradeoff,   False),
    'violin':   ('Per-node drain rate violin (2×2)',                plot_violin,     True),
}

# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Optional plot types (use --plots):
  heatmap   Performance heatmap — 2x2 grid (protocol x scenario)
  cdf       CDF of per-node drain rate — 2x2 grid
  tradeoff  Energy-PDR tradeoff scatter
  violin    Per-node drain rate violin — 2x2 grid
  all       All of the above

Examples:
  python3 compare_sumo_results.py --input-dir ./results_sumo/ --output-dir ./plots_sumo/
  python3 compare_sumo_results.py --input-dir ./results_sumo/ --plots heatmap,cdf
  python3 compare_sumo_results.py --input-dir ./results_sumo/ --plots all
  python3 compare_sumo_results.py --list-plots
""")
    parser.add_argument('--input-dir',  default='./results_sumo/')
    parser.add_argument('--output-dir', default='./plots_sumo/')
    parser.add_argument('--plots', default='',
                        help='Comma-separated: heatmap,cdf,tradeoff,violin (or "all")')
    parser.add_argument('--list-plots', action='store_true')
    args = parser.parse_args()

    if args.list_plots:
        print('\nAvailable optional plot types:\n')
        for k, (desc, _, needs_node) in EXTRA_PLOTS.items():
            tag = ' (needs *_nodes.csv)' if needs_node else ''
            print(f'  {k:10s} — {desc}{tag}')
        print()
        sys.exit(0)

    os.makedirs(args.output_dir, exist_ok=True)

    print('=' * 64)
    print('  SUMO Validation — Comparative Analysis')
    print('  AODV  vs  SDN (OLSR)  vs  Energy-Aware SDN')
    print('  Kathmandu OSM network  |  599 vehicles  |  300 s')
    print('=' * 64)

    data, node_data = load_data(args.input_dir)
    has = any(data[p][s] is not None
              for p in PROTOCOLS for s in SCENARIOS)
    if not has:
        print('\n  [ERROR] No SUMO CSVs found in', args.input_dir)
        print('  Expected filenames like: aodv_kalanki_low_sumo.csv')
        sys.exit(1)

    print('\n  Generating standard plots...\n')

    plot_metric(data, args.output_dir, 'AvgEnergyConsumed',
                'Avg Energy Consumed (J)', '01_sumo_energy_consumed', False)
    plot_metric(data, args.output_dir, 'AvgDrainRate',
                'Avg Drain Rate (J/s)', '02_sumo_drain_rate', False)
    plot_metric(data, args.output_dir, 'NetworkLifetime',
                'Projected Network Lifetime (s)', '03_sumo_lifetime', True)
    plot_metric(data, args.output_dir, 'PacketDeliveryRatio',
                'Packet Delivery Ratio (%)', '04_sumo_pdr', True)
    plot_metric(data, args.output_dir, 'AvgEndToEndDelay',
                'Avg End-to-End Delay (ms)', '05_sumo_delay', False)
    plot_metric(data, args.output_dir, 'ControlOverhead',
                'Control Overhead (pkts)', '06_sumo_control_overhead', False)
    plot_metric(data, args.output_dir, 'AvgThroughput',
                'Avg Throughput (kbps)', '07_sumo_throughput', True)

    plot_dashboard(data, args.output_dir)
    plot_dead_nodes(data, args.output_dir)
    plot_drain_box(data, node_data, args.output_dir)
    plot_radar(data, args.output_dir)
    write_summary_csv(data, args.output_dir)

    if args.plots:
        requested = [p.strip() for p in args.plots.split(',') if p.strip()]
        if 'all' in requested:
            requested = list(EXTRA_PLOTS.keys())
        unknown = [p for p in requested if p not in EXTRA_PLOTS]
        if unknown:
            print(f'\n  [WARN] Unknown plot types: {unknown}')
            print(f'  Available: {list(EXTRA_PLOTS.keys())} or "all"')
        valid = [p for p in requested if p in EXTRA_PLOTS]
        if valid:
            print(f'\n  Generating optional plots: {", ".join(valid)}\n')
            for name in valid:
                _, fn, needs_node = EXTRA_PLOTS[name]
                if needs_node:
                    fn(data, node_data, args.output_dir)
                else:
                    fn(data, args.output_dir)

    print(f'\n  All outputs in: {os.path.abspath(args.output_dir)}/')
    print('=' * 64)


if __name__ == '__main__':
    main()