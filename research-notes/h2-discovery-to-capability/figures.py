#!/usr/bin/env python3
"""Figures for "From Discovery to Capability: Reusing Programs to Solve New Problems".

Reads only aggregate.csv in this folder and writes figures/fig-{1,2,3}.{svg,png} next to it
(or into the folder given as the first argument). Requires matplotlib.
Licence: this script Apache-2.0 (the repository code licence); the generated figures CC BY 4.0. AlphaMorph Research.
"""
import csv
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, "aggregate.csv")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "figures")

plt.rcParams.update({
    "svg.hashsalt": "alphamorph-h2-discovery-to-capability",
    "svg.fonttype": "path",
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
})
COL = {"confirmed": "#1a7f37", "contradicted": "#b42318", "positive-scoped": "#1f6fb4",
       "inconclusive": "#8a8f98", "descriptive": "#2c3e50"}
LOST = "#c9ccd1"
MARK = {"confirmed": "o", "development": "s"}


def load():
    with open(CSV, newline="", encoding="utf-8") as fh:
        return {r["id"]: r for r in csv.DictReader(fh)}


def f(x):
    return float(x) if x not in ("", None) else None


def save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    fig.savefig(os.path.join(OUT, name + ".svg"), metadata={"Date": None, "Creator": None})
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=150, metadata={"Software": None})
    plt.close(fig)


# ------------------------------------------------------------------ figure 1: contrasts on never-opened panels
def fig1(d):
    panels = [("H-CONF1: synthetic panel, 420 tasks", ["CONF1-01", "CONF1-02", "CONF1-03", "CONF1-04"]),
              ("H-TRANS3: OEIS panel, 3,240 tasks", ["TRANS3-01", "TRANS3-02", "TRANS3-03"])]
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.2), gridspec_kw={"wspace": 0.95})
    for ax, (title, ids) in zip(axes, panels):
        ys = list(range(len(ids)))[::-1]
        xmax = max(max(f(d[i]["gained"]), f(d[i]["lost"])) for i in ids)
        for y, i in zip(ys, ids):
            r = d[i]
            g, l_ = f(r["gained"]), f(r["lost"])
            cls = r["finding_class"]
            ax.barh(y, g, color=COL[cls], height=0.6)
            ax.barh(y, -l_, color=LOST, height=0.6, edgecolor=COL[cls], linewidth=0.8)
            sec = "" if r["stage"] == "confirmation" else " (secondary)"
            ax.text(xmax * 1.2, y, f"net {int(f(r['net'])):+d}\n{cls}{sec}", va="center", fontsize=8, clip_on=False)
            ax.text(g + xmax * 0.02, y, f"+{int(g)}", fontsize=7.5, va="center")
            ax.text(-l_ - xmax * 0.02, y, f"−{int(l_)}", fontsize=7.5, va="center", ha="right")
        ax.set_yticks(ys)
        ax.set_yticklabels([d[i]["contrast"] for i in ids])
        ax.axvline(0, color="black", linewidth=0.8)
        ax.set_xlim(-xmax * 0.5, xmax * 1.15)
        ax.set_xlabel("tasks lost (left) and gained (right) by the first-named arm")
        ax.set_title(title, fontsize=9.5, loc="left")
    handles = [Patch(color=COL[c], label=c) for c in ("confirmed", "contradicted", "positive-scoped")]
    handles.append(Patch(facecolor=LOST, edgecolor="#555555", label="tasks lost"))
    fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, -0.02))
    fig.suptitle("Pre-declared contrasts on never-opened panels (confirmed solves: visible and withheld terms "
                 "reproduced; equal processor time)", fontsize=10.5, x=0.02, ha="left")
    fig.subplots_adjust(left=0.15, right=0.86, bottom=0.25, top=0.84)
    save(fig, "fig-1")


# ------------------------------------------------------------------ figure 2: activation on development data
def fig2(d):
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.5, 4.6), gridspec_kw={"width_ratios": [1.0, 1.25], "wspace": 0.95})
    arms = [("FIRST-ROUND", "ENDO1-L{h}-G1", "#9aa3ad"), ("SCHED", "ENDO1-L{h}-SCHED", "#5b6570"),
            ("COMPOUND", "ENDO1-L{h}-COMPOUND", "#1f6fb4"), ("AMOUNT (= OFF)", "ENDO1-L{h}-AMOUNT", "#2c3e50"),
            ("OWN", "ENDO2-L{h}-OWN", "#0b4f8a"), ("CONV-S", "ENDO3-L{h}", "#b7791f")]
    ys = list(range(len(arms)))[::-1]
    lo_all, hi_all = [], []
    for y, (name, key, col) in zip(ys, arms):
        va, vb = (f(d[key.format(h=h)]["arm_count"]) for h in "AB")
        lo_all += [va, vb]
        hi_all += [va, vb]
        a1.plot([va, vb], [y, y], color="#d0d4da", linewidth=1.2, zorder=1)
        a1.plot(va, y, "o", color=col, markersize=6.5, zorder=2)
        a1.plot(vb, y, "s", color=col, markersize=6.5, markerfacecolor="white", markeredgewidth=1.6, zorder=2)
        a1.text(max(va, vb) + 3, y, f"{int(va)} / {int(vb)}", va="center", fontsize=7.5)
    a1.set_yticks(ys)
    a1.set_yticklabels([a[0] for a in arms], fontsize=8)
    a1.set_xlim(min(lo_all) - 10, max(hi_all) + 30)
    a1.set_ylim(-0.8, len(arms) - 0.2)
    a1.set_xlabel("development solves per arm (dot plot; axis does not start at zero)")
    a1.set_title("Solved per arm, equal acquisition processor time", fontsize=9.5, loc="left")
    na, nb = d["ENDO1-LA-G1"]["n"], d["ENDO1-LB-G1"]["n"]
    hist = [Line2D([], [], color="#444444", marker="o", linestyle="", label=f"history A ({na} targets)"),
            Line2D([], [], color="#444444", marker="s", markerfacecolor="white", linestyle="",
                   label=f"history B ({nb} targets)")]
    a1.legend(handles=hist, loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=2, fontsize=7.5, frameon=False)

    rows = [("ENDO1-01", "COMPOUND vs SCHED (H-ENDO1, causal)"),
            ("ENDO1-02", "COMPOUND vs AMOUNT (H-ENDO1)"),
            ("ENDO1-07", "SCHED vs AMOUNT (H-ENDO1, restart cost)"),
            ("ENDO2-01", "OWN vs OFF (H-ENDO2)"),
            ("ENDO2-02", "OWN vs CONV (H-ENDO2, history A)"),
            ("ENDO3-01", "OWN vs CONV-S, equal time (H-ENDO3)"),
            ("ENDO3-04", "OWN vs CONV-S, equal evaluations (H-ENDO3)")]
    ys = list(range(len(rows)))[::-1]
    for y, (rid, lab) in zip(ys, rows):
        r = d[rid]
        net, lo, hi = f(r["net"]), f(r["ci_low"]), f(r["ci_high"])
        col = COL[r["finding_class"]]
        a2.plot([lo, hi], [y, y], color=col, linewidth=2)
        a2.plot(net, y, "o", color=col, markersize=6)
        a2.text(hi + 1.5, y, f"+{int(f(r['gained']))}/−{int(f(r['lost']))}", va="center", fontsize=7.5)
    thr = f(d["ENDO1-01"]["threshold_net"])
    a2.axvline(0, color="black", linewidth=0.8)
    a2.axvline(thr, color="#444444", linestyle="--", linewidth=0.8)
    a2.text(thr + 0.6, len(rows) - 0.45, "frozen minimum\nmeaningful net", fontsize=7)
    a2.set_yticks(ys)
    a2.set_yticklabels([lab for _, lab in rows], fontsize=8)
    a2.set_xlim(-45, 95)
    a2.set_ylim(-0.7, len(rows) + 0.2)
    a2.set_xlabel("net targets (gained − lost), 95% family-bootstrap interval")
    a2.set_title("Activation contrasts (development solves)", fontsize=9.5, loc="left")
    handles = [Line2D([], [], color=COL[c], marker="o", label=c) for c in ("positive-scoped", "inconclusive", "descriptive")]
    a2.legend(handles=handles, loc="lower right", fontsize=7.5, frameon=False)
    fig.subplots_adjust(left=0.1, right=0.98, bottom=0.2, top=0.9)
    save(fig, "fig-2")


# ------------------------------------------------------------------ figure 3: evidence ladder
SHORT = {"CONF1-09": "RETAIN vs CACHE (retention)", "CONF1-10": "RETAIN vs CAPACITY (retention)",
         "ENDO1-D1": "own corpus A vs BASE (downstream)", "ENDO1-D5": "own corpus A vs ENUM-L (downstream)",
         "ENDO1-D8": "inherited sample vs own corpus A (downstream)",
         "ENDO3-04": "OWN vs CONV-S, equal evaluations"}


def fig3(d):
    groups = [("Never-opened panels", ["CONF1-01", "CONF1-02", "CONF1-03", "CONF1-04", "CONF1-09", "CONF1-10",
                                       "TRANS3-01", "TRANS3-02", "TRANS3-03"]),
              ("Opened development data", ["ENDO1-01", "ENDO1-02", "ENDO1-D1", "ENDO1-D5", "ENDO1-D8",
                                           "ENDO2-01", "ENDO2-02", "ENDO3-01", "ENDO3-04"])]
    fig, ax = plt.subplots(figsize=(9.5, 6.6))
    y = 0
    ticks, labels = [], []
    for gname, ids in groups[::-1]:
        start = y
        for rid in ids[::-1]:
            r = d[rid]
            n = f(r["n"])
            net = f(r["net"]) / n * 100
            col = COL[r["finding_class"]]
            if r["ci_low"]:
                ax.plot([f(r["ci_low"]) / n * 100, f(r["ci_high"]) / n * 100], [y, y], color=col, linewidth=2)
            ax.plot(net, y, MARK[r["solve_standard"]], color=col, markersize=6,
                    markerfacecolor=col if r["ci_low"] else "white", markeredgewidth=1.5)
            ticks.append(y)
            labels.append(f"{r['study']}: {SHORT.get(rid, r['contrast'])}")
            y += 1
        ax.axhspan(start - 0.5, y - 0.5, color="#f3f4f6" if gname.startswith("Never") else "white", zorder=-1)
        ax.text(-8.6, y - 0.4, gname, fontsize=9, fontweight="bold")
        y += 1
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_yticks(ticks)
    ax.set_yticklabels(labels, fontsize=7.5)
    ax.set_xlim(-9, 36)
    ax.set_xlabel("net effect, % of tasks in the comparison (filled: with 95% interval; open: test only)")
    handles = [Line2D([], [], color=COL[c], linestyle="-", linewidth=2, label=c)
               for c in ("confirmed", "contradicted", "positive-scoped", "inconclusive")]
    handles += [Line2D([], [], color="#444444", marker="o", linestyle="", label="confirmed solves"),
                Line2D([], [], color="#444444", marker="s", linestyle="", label="development solves")]
    ax.legend(handles=handles, loc="center right", fontsize=8, frameon=True, framealpha=0.95)
    ax.set_title("Evidence ladder: class and solve standard of each key contrast", fontsize=10.5, loc="left")
    fig.subplots_adjust(left=0.36, right=0.98, bottom=0.09, top=0.94)
    save(fig, "fig-3")


if __name__ == "__main__":
    D = load()
    fig1(D)
    fig2(D)
    fig3(D)
    print("figures.py: wrote fig-1 to fig-3 (svg, png)")
