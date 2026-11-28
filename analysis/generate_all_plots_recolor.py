#!/usr/bin/env python3
"""
generate_all_plots_recolor.py
=====================
Generates every plot from both the RWP and SUMO campaigns into a single
folder (PLOTS_ALL_Combined/) with a consistent numbering scheme and no collisions.

Also regenerates the SUMO dead-nodes plot with the AODV corridor "ABORTED"
annotation automatically, without modifying compare_sumo_results_recolor.py.

Usage (run from the NS-3 directory):
    python3 generate_all_plots_recolor.py

Optional flags:
    --rwp-dir    PATH    RWP results directory     (default: ./results/)
    --sumo-dir   PATH    SUMO results directory    (default: ./results_sumo/)
    --out-dir    PATH    Output folder             (default: ./PLOTS_ALL_Combined_Recolored/)
    --rwp-only           Skip SUMO plots
    --sumo-only          Skip RWP plots
    --no-pdf             Skip PDF copies (faster)

Numbering scheme in PLOTS_ALL_Combined/:
    RWP_01  through  RWP_24   — Random Waypoint plots
    SUMO_01 through  SUMO_17  — SUMO validation plots
    SUMO_11 (dead nodes) is regenerated with AODV abort annotation.

The corrected dead-nodes plot replaces what compare_sumo_results.py would
have produced for that figure number.
"""

import os, sys, shutil, subprocess, argparse, csv
import importlib.util

# ── Argument parsing ─────────────────────────────────────────────────────────

ap = argparse.ArgumentParser(formatter_class=argparse.RawDescriptionHelpFormatter,
                              epilog=__doc__)
ap.add_argument('--rwp-dir',   default='./results/',      help='RWP results directory')
ap.add_argument('--sumo-dir',  default='./results_sumo/', help='SUMO results directory')
ap.add_argument('--out-dir',   default='./PLOTS_ALL_Combined_Recolored/',  help='Output folder')
ap.add_argument('--rwp-only',  action='store_true')
ap.add_argument('--sumo-only', action='store_true')
ap.add_argument('--no-pdf',    action='store_true',       help='Skip PDF copies')
ap.add_argument('--allow-fallback', action='store_true',
                help='Use stored dead-node counts if a SUMO CSV is missing (otherwise stop)')
args = ap.parse_args()

OUT = args.out_dir
os.makedirs(OUT, exist_ok=True)

# ── Helpers ───────────────────────────────────────────────────────────────────

def sep(title):
    print(f"\n{'='*68}")
    print(f"  {title}")
    print(f"{'='*68}")

def run_plotter(script, extra_args):
    """Run a plotter script in a subprocess so its namespace stays clean."""
    cmd = [sys.executable, script] + extra_args
    result = subprocess.run(cmd, capture_output=False)
    return result.returncode == 0

def copy_with_prefix(src_dir, prefix, out_dir, no_pdf=False):
    """
    Copy all PNG (and optionally PDF) files from src_dir into out_dir,
    renaming them from e.g. '01_energy_consumed.png'
                        to  'RWP_01_energy_consumed.png'.
    """
    if not os.path.isdir(src_dir):
        print(f"  [SKIP] {src_dir} does not exist")
        return 0
    copied = 0
    for fn in sorted(os.listdir(src_dir)):
        if fn.endswith('.pdf') and no_pdf:
            continue
        if not (fn.endswith('.png') or fn.endswith('.pdf')):
            continue
        src = os.path.join(src_dir, fn)
        dst = os.path.join(out_dir, f"{prefix}_{fn}")
        shutil.copy2(src, dst)
        copied += 1
    return copied


# ── RWP plots ─────────────────────────────────────────────────────────────────

RWP_TEMP = os.path.join(OUT, '_tmp_rwp')

if not args.sumo_only:
    sep("RWP PLOTS  (compare_results_restruct.py)")
    os.makedirs(RWP_TEMP, exist_ok=True)

    # Find compare_results_restruct.py next to this script or in CWD
    script = None
    for candidate in ['./compare_results_restruct.py',
                      os.path.join(os.path.dirname(__file__), 'compare_results_restruct.py')]:
        if os.path.exists(candidate):
            script = candidate
            break
    if script is None:
        print("  [ERROR] compare_results_restruct.py not found. Place it next to this script.")
    else:
        ok = run_plotter(script, [
            '--input-dir', args.rwp_dir,
            '--output-dir', RWP_TEMP,
            '--plots', 'all',
        ])
        if ok:
            n = copy_with_prefix(RWP_TEMP, 'RWP', OUT, no_pdf=args.no_pdf)
            print(f"\n  Copied {n} RWP files → {OUT}")
        else:
            print("  [WARN] compare_results_restruct.py returned non-zero exit code")
        shutil.rmtree(RWP_TEMP, ignore_errors=True)


# ── SUMO plots ────────────────────────────────────────────────────────────────

SUMO_TEMP = os.path.join(OUT, '_tmp_sumo')

if not args.rwp_only:
    sep("SUMO PLOTS  (compare_sumo_results_recolor.py)")
    os.makedirs(SUMO_TEMP, exist_ok=True)

    script = None
    for candidate in ['./compare_sumo_results_recolor.py',
                      os.path.join(os.path.dirname(__file__), 'compare_sumo_results_recolor.py')]:
        if os.path.exists(candidate):
            script = candidate
            break
    if script is None:
        print("  [ERROR] compare_sumo_results_recolor.py not found.")
    else:
        ok = run_plotter(script, [
            '--input-dir', args.sumo_dir,
            '--output-dir', SUMO_TEMP,
            '--plots', 'all',
        ])
        if ok:
            n = copy_with_prefix(SUMO_TEMP, 'SUMO', OUT, no_pdf=args.no_pdf)
            print(f"\n  Copied {n} SUMO files → {OUT}")
        else:
            print("  [WARN] compare_sumo_results_recolor.py returned non-zero exit code")
        shutil.rmtree(SUMO_TEMP, ignore_errors=True)


# ── Corrected dead-nodes plot (replaces SUMO_11) ─────────────────────────────

if not args.rwp_only:
    sep("CORRECTED DEAD-NODES PLOT  (SUMO_11 — with AODV abort annotation)")

    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        import numpy as np
    except ImportError:
        print("  [SKIP] matplotlib not available")
        plt = None

    if plt:
        plt.rcParams.update({
            'figure.facecolor': 'white', 'axes.facecolor': '#FAFAFA',
            'font.family': 'serif', 'figure.dpi': 150,
            'savefig.dpi': 300, 'savefig.bbox': 'tight',
        })

        # ── Load dead-node counts from actual CSV files ───────────────────
        # If a CSV is missing the script stops, unless --allow-fallback is given
        # (then stored reference counts are used and a warning is printed).
        PROTOCOLS  = ['aodv', 'sdn', 'energy_aware_sdn']
        SCENARIOS  = ['kalanki', 'maharajgunj', 'koteshwor', 'corridor']
        SCEN_LABELS = ['Kalanki\n(Junction)', 'Maharajgunj\n(Junction)',
                       'Koteshwor\n(Junction)', 'Kalanki-Koteshwor\nCorridor']
        PROTO_LABELS = {'aodv': 'AODV (Baseline)', 'sdn': 'SDN (OLSR)',
                        'energy_aware_sdn': 'Energy-Aware SDN (OLSR + fleet power credit)'}
        # B&W print-safe: white///  grey...  dark-solid
        BAR_FACE  = {'aodv': '#FFFFFF', 'sdn': '#AAAAAA', 'energy_aware_sdn': '#444444'}
        BAR_HATCH = {'aodv': '///',     'sdn': '...',      'energy_aware_sdn': ''}
        BAR_EDGE  = {'aodv': '#000000', 'sdn': '#000000',  'energy_aware_sdn': '#000000'}

        def read_agg(proto, scenario, sumo_dir):
            """Return (dead_count, total) or None if file missing/aborted."""
            path = os.path.join(sumo_dir, f'{proto}_{scenario}_low_sumo.csv')
            if not os.path.exists(path):
                return None
            d = {}
            with open(path) as f:
                for row in csv.reader(f):
                    if len(row) >= 2:
                        try: d[row[0]] = float(row[1])
                        except: pass
            dead = int(d.get('DeadNodes', 0))
            total = int(d.get('NumVehicles', 599))
            return (dead, total)

        # AODV corridor is known-aborted. Mark it explicitly.
        ABORTED = {('aodv', 'corridor')}

        # Stored reference dead-node counts (used ONLY with --allow-fallback)
        FALLBACK = {
            ('aodv',             'kalanki'):     (599, 599),
            ('aodv',             'maharajgunj'): (599, 599),
            ('aodv',             'koteshwor'):   (599, 599),
            ('aodv',             'corridor'):    None,          # aborted
            ('sdn',              'kalanki'):     (599, 599),
            ('sdn',              'maharajgunj'): (599, 599),
            ('sdn',              'koteshwor'):   (599, 599),
            ('sdn',              'corridor'):    (599, 599),
            ('energy_aware_sdn', 'kalanki'):     (299, 599),
            ('energy_aware_sdn', 'maharajgunj'): (299, 599),
            ('energy_aware_sdn', 'koteshwor'):   (299, 599),
            ('energy_aware_sdn', 'corridor'):    (474, 599),
        }

        # Build data dict: prefer live CSV, fall back to constants
        dead_data = {}
        for p in PROTOCOLS:
            for s in SCENARIOS:
                if (p, s) in ABORTED:
                    dead_data[(p, s)] = None
                    continue
                live = read_agg(p, s, args.sumo_dir)
                if live is None:
                    if not args.allow_fallback:
                        sys.exit(f"  [ERROR] missing {p}_{s}_low_sumo.csv in {args.sumo_dir} "
                                 f"(use --allow-fallback to use stored counts)")
                    print(f"  [WARN] {p}/{s}: CSV missing, using stored fallback counts")
                dead_data[(p, s)] = live if live is not None else FALLBACK.get((p, s))

        # ── Draw the plot ─────────────────────────────────────────────────
        fig, ax = plt.subplots(figsize=(14, 8))
        x = np.arange(len(SCENARIOS))
        w = 0.25

        for i, p in enumerate(PROTOCOLS):
            vals   = [dead_data[(p, s)][0] if dead_data[(p, s)] else 0
                      for s in SCENARIOS]
            totals = [dead_data[(p, s)][1] if dead_data[(p, s)] else None
                      for s in SCENARIOS]

            bars = ax.bar(x + i*w, vals, w,
                          label=PROTO_LABELS[p],
                          color=BAR_FACE[p], edgecolor=BAR_EDGE[p],
                          lw=1.0, hatch=BAR_HATCH[p])

            for bar, v, tot, s in zip(bars, vals, totals, SCENARIOS):
                bx = bar.get_x() + bar.get_width() / 2
                if (p, s) in ABORTED:
                    # Special abort annotation above the zero-height bar
                    ax.text(bx, 25,
                            'ABORTED\nt=32.9s\n(RFC 3561\nRERR overflow)',
                            ha='center', va='bottom', fontsize=8,
                            fontweight='bold', color='#222222',
                            bbox=dict(boxstyle='round,pad=0.3',
                                      facecolor='#EEEEEE',
                                      edgecolor='#555555', linewidth=1.2))
                elif tot is not None:
                    ax.text(bx, bar.get_height() + 8,
                            f'{v}/{tot}',
                            ha='center', va='bottom',
                            fontsize=10, fontweight='bold')

        ax.set_xticks(x + w)
        ax.set_xticklabels(SCEN_LABELS, fontsize=11)
        ax.set_ylabel('Dead Nodes', fontsize=12)
        ax.set_title(
            'Dead Nodes on 15 J Battery — SUMO Validation (Lower is Better)\n'
            'Kathmandu OSM road network, 599 vehicles, 300 s simulation\n'
            'Labels show "dead / total"; AODV corridor unable to complete (RFC 3561 limit)',
            fontsize=12, fontweight='bold', pad=15)
        handles = [plt.Rectangle((0,0),1,1, fc=BAR_FACE[p], ec='black', lw=1.0,
                   hatch=BAR_HATCH[p]) for p in PROTOCOLS]
        ax.legend(handles=handles,
                  labels=[PROTO_LABELS[p] for p in PROTOCOLS],
                  fontsize=11, loc='upper right')
        ax.set_ylim(0, 700)
        ax.grid(True, alpha=0.3, axis='y')
        ax.set_axisbelow(True)
        plt.tight_layout()

        out_png = os.path.join(OUT, 'SUMO_11_sumo_dead_nodes.png')
        out_pdf = os.path.join(OUT, 'SUMO_11_sumo_dead_nodes.pdf')
        plt.savefig(out_png, dpi=300, bbox_inches='tight')
        if not args.no_pdf:
            plt.savefig(out_pdf, bbox_inches='tight')
        plt.close()
        print(f"  [OK] {out_png}  (replaces standard SUMO_11)")


# ── Copy CSVs ─────────────────────────────────────────────────────────────────

sep("CSV SUMMARY TABLES")
for fn, label in [
    ('summary_table.csv',          'RWP summary'),
    ('summary_table_corridor.csv', 'RWP corridor summary'),
    ('summary_table_sumo.csv',     'SUMO summary'),
]:
    for search_dir in [args.rwp_dir, args.sumo_dir]:
        src = os.path.join(search_dir, fn)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(OUT, fn))
            print(f"  [OK] {fn}  ({label})")
            break


# ── Final manifest ────────────────────────────────────────────────────────────

sep("COMPLETE — FILES IN " + os.path.abspath(OUT))

all_files = sorted(f for f in os.listdir(OUT)
                   if f.endswith('.png') or f.endswith('.pdf') or f.endswith('.csv'))

rwp_files  = [f for f in all_files if f.startswith('RWP_')]
sumo_files = [f for f in all_files if f.startswith('SUMO_')]
csv_files  = [f for f in all_files if f.endswith('.csv')]

print(f"\n  RWP plots  : {len([f for f in rwp_files if f.endswith('.png')])} PNG files")
for f in [f for f in rwp_files if f.endswith('.png')]:
    print(f"    {f}")

print(f"\n  SUMO plots : {len([f for f in sumo_files if f.endswith('.png')])} PNG files")
for f in [f for f in sumo_files if f.endswith('.png')]:
    print(f"    {f}")

print(f"\n  CSV tables : {len(csv_files)} files")
for f in csv_files:
    print(f"    {f}")

print(f"\n  Total PNG : {len([f for f in all_files if f.endswith('.png')])}")
print(f"  Total PDF : {len([f for f in all_files if f.endswith('.pdf')])}")
print(f"\n  Done.")