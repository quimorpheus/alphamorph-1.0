#!/usr/bin/env python3
"""Draw the three figures of "What Actually Transfers in Self-Improving Systems" from aggregate.csv.

Reads only aggregate.csv in the same directory as this script and writes figures/fig-{1,2,3}.{svg,png}
next to it (or to the directory named by the environment variable FIG_OUT). Deterministic for a fixed
matplotlib version. Requires Python 3 and matplotlib. Run: python3 figures.py
Licence: this script Apache-2.0 (the repository code licence); the generated figures CC BY 4.0. AlphaMorph Research.
"""
import csv
import os
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, "aggregate.csv")
OUT = os.environ.get("FIG_OUT") or os.path.join(HERE, "figures")

plt.rcParams.update({
    "svg.hashsalt": "track-g-what-transfers",
    "svg.fonttype": "path",
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.dpi": 100,
})

C_POS = "#1b7837"     # interval excludes 0 in the favourable direction
C_NEG = "#b2182b"     # interval excludes 0 in the unfavourable direction
C_INC = "#4d4d4d"     # interval includes 0
C_CONV = "#c27c0e"    # reduces to a conventional method / fixed setting
C_RET = "#b2182b"
C_NT = "#bdbdbd"
NOTE = "Exploratory development data; no sealed held-out confirmation. Source: aggregate.csv (CC BY 4.0, AlphaMorph Research)."


def load():
    with open(CSV, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    return rows, {r["row_id"]: r for r in rows}


def f(x):
    return float(x) if x not in ("", None) else None


def foot(fig, text, width=175):
    fig.text(0.01, 0.01, "\n".join(textwrap.wrap(text, width)), fontsize=6.8, color="#555555", va="bottom")


def save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    fig.savefig(os.path.join(OUT, name + ".svg"), metadata={"Date": None, "Creator": None})
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=150, metadata={"Software": None})
    plt.close(fig)


# ------------------------------------------------------------------ Figure 1: evidence map
LINES = [("learned-optimizers", "Learned optimizers\n(G-CTSQ; Dec 8 studies)"),
         ("hybrid-optimizer-class", "Hybrid optimizer class\n(G-CMALES1)"),
         ("proposal-priors", "Proposal priors,\nprogram synthesis (G-PROPOSE1)"),
         ("search-strategies", "Search strategies,\nprogram synthesis (G-PROPOSE3)"),
         ("improvement-procedures", "Executable improvement\nprocedures, bin packing (G-PROC1)"),
         ("experimentation-knowledge", "Experimentation knowledge,\nHPO-B and BBOB (G-EXPACQ)")]
CATS = [("repair", "Repair of\ndeficient\nmechanisms"),
        ("configuration", "Fixed setting /\noperator choice"),
        ("solution-transfer", "Solution transfer\n(archives,\nportfolios)"),
        ("operator-frequency", "Operator\nfrequencies"),
        ("within-family-knowledge", "Task knowledge\nwithin a family"),
        ("cross-mechanism", "Transfer to a\ndifferent\nmechanism"),
        ("self-experience-or-recursion", "Own experience\nor recursion"),
        ("beyond-competent-reference", "Beyond a competent\nreference at\nmatched cost")]
STYLE = {
    "shown": dict(marker="o", color=C_POS, label="shown (scoped, development data)"),
    "conditional": dict(marker="o", color="#7fbf7b", label="conditional / narrow scope"),
    "conventional": dict(marker="s", color=C_CONV, label="present, but not shown to exceed a conventional method or fixed setting"),
    "not-shown": dict(marker="o", color=C_INC, label="not shown (inconclusive or negative): not equivalence, not absence of effect"),
    "retracted": dict(marker="X", color=C_RET, label="retracted claim"),
    "not-tested": dict(marker="o", color=C_NT, label="not tested (stage not run)"),
}


def fig1(rows):
    maprows = [r for r in rows if r["stage"] == "evidence map"]
    li = {k: i for i, (k, _) in enumerate(LINES)}
    ci = {k: j for j, (k, _) in enumerate(CATS)}
    fig, ax = plt.subplots(figsize=(13.2, 7.0))
    for i in range(len(LINES)):
        ax.axhline(i, color="#eeeeee", lw=0.6, zorder=0)
    for j in range(len(CATS)):
        ax.axvline(j, color="#eeeeee", lw=0.6, zorder=0)
    for r in maprows:
        y = len(LINES) - 1 - li[r["line"]]
        x = ci[r["transfer_category"]]
        s = STYLE[r["map_status"]]
        filled = r["map_status"] not in ("not-tested",)
        ax.plot([x], [y], s["marker"], ms=17 if s["marker"] != "X" else 19, color=s["color"],
                mfc=s["color"] if filled else "white", mec=s["color"], mew=1.8, zorder=3)
        ax.text(x, y - 0.30, "\n".join(textwrap.wrap(r["contrast"], 22)), ha="center", va="top", fontsize=5.6,
                color="#333333", zorder=4)
    ax.set_xlim(-0.6, len(CATS) - 0.4)
    ax.set_ylim(-1.0, len(LINES) - 0.45)
    ax.set_xticks(range(len(CATS)))
    ax.set_xticklabels([c[1] for c in CATS], fontsize=7.6)
    ax.xaxis.tick_top()
    ax.set_yticks(range(len(LINES)))
    ax.set_yticklabels([l[1] for l in reversed(LINES)], fontsize=7.8)
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    handles = [Line2D([0], [0], marker=v["marker"], color="white", mfc=v["color"] if k != "not-tested" else "white",
                      mec=v["color"], mew=1.6, ms=9, label=v["label"]) for k, v in STYLE.items()]
    fig.legend(handles=handles, loc="lower center", ncol=3, fontsize=7.2, frameon=False, bbox_to_anchor=(0.5, 0.06))
    fig.suptitle("What transferred, by kind of improvement knowledge (Track G, six lines of study)",
                 x=0.01, ha="left", fontsize=11)
    foot(fig, "Each mark classifies existing results; it is not a new estimate. Rows for the first four lines summarize the "
              "published December 8 and December 11 Track G reports; rows for G-PROC1 and G-EXPACQ cite the contrasts in "
              "aggregate.csv (column 'evidence'). Blank cells: not assessed. 'Not shown' marks a failure to demonstrate, "
              "not evidence of equivalence or of absence of an effect. " + NOTE, width=190)
    fig.tight_layout(rect=(0, 0.13, 1, 0.95))
    save(fig, "fig-1")


# ------------------------------------------------------------------ forest helper
def colour(r, lower_better=False):
    lo, hi = f(r["ci_low"]), f(r["ci_high"])
    if lo is None:
        return C_INC
    if lower_better:
        lo, hi = -hi, -lo
    if lo > 0:
        return C_POS
    if hi < 0:
        return C_NEG
    return C_INC


def forest(ax, rows, labels, title, xlabel, lower_better=False, fmt="%+.2f", marks=None):
    n = len(rows)
    for i, (r, lab) in enumerate(zip(rows, labels)):
        y = n - 1 - i
        c = colour(r, lower_better)
        if marks and r["row_id"] in marks:
            c = marks[r["row_id"]]
        if r["ci2_low"]:
            ax.plot([f(r["ci2_low"]), f(r["ci2_high"])], [y, y], color=c, lw=1, alpha=0.65)
        ax.plot([f(r["ci_low"]), f(r["ci_high"])], [y, y], color=c, lw=3.2, solid_capstyle="butt")
        ax.plot([f(r["estimate"])], [y], "o", color="white", mec=c, mew=1.6, ms=6, zorder=3)
        ax.text(1.01, y, fmt % f(r["estimate"]), transform=ax.get_yaxis_transform(), va="center", fontsize=7.6, color=c)
    ax.axvline(0, color="#999999", lw=0.8, zorder=0)
    ax.set_yticks(range(n))
    ax.set_yticklabels(list(reversed(labels)), fontsize=7.6)
    ax.set_title(title, loc="left", fontsize=9.2, fontweight="bold")
    ax.set_xlabel(xlabel, fontsize=7.8)


# ------------------------------------------------------------------ Figure 2: G-PROC1
def fig2(d):
    fig, axes = plt.subplots(1, 2, figsize=(13.4, 6.0), gridspec_kw={"width_ratios": [1.25, 1]})
    a_ids = ["PC-S1-LIB-LS", "PC-S1-PF-LS", "PC-S1-BLOCKS-LS", "PC-S1-LIB-ARCH",
             "PC-S2-ARCH-LS", "PC-S2-MS-ARCH",
             "PC-S3-ARCH-LS", "PC-S3-MH-LS", "PC-S3-MH0-LS", "PC-S3-MP-ARCH", "PC-S3-HIST", "PC-S3-CPS-ARCH"]
    a_lab = ["S1  acquired-library procedure − local search",
             "S1  best archived heuristic, no search − local search*",
             "S1  library as building blocks only − local search*",
             "S1  acquired-library procedure − archive + local search*",
             "S2  archive + local search − local search",
             "S2  meta-searched procedure − archive + local search",
             "S3  archive + local search − local search",
             "S3  model heuristics as archive + local search − local search",
             "S3  best single model heuristic, no search − local search",
             "S3  model-written procedure − archive + local search",
             "S3  model procedure with history − without",
             "S3  conventional procedure search − archive + local search"]
    forest(axes[0], [d[i] for i in a_ids], a_lab, "(a) Archive transfer vs procedure search (bin packing)",
           "difference in % of bins saved vs best fit (percentage points)\n(positive favours the first-named arm)")
    for yv in (3.5, 5.5):
        axes[0].axhline(len(a_ids) - 1 - yv + 0.0, color="#dddddd", lw=0.8, ls="--")
    b_ids = ["PC-T-FREQ", "PC-T-COMP-FREQ", "PC-T-CL", "PC-T-CL-SAME", "PC-T2-COMP-PREC", "PC-T2-ALL-PREC", "PC-T2-TBF-PREC"]
    b_lab = ["operator frequencies − random order",
             "competent parents: frequencies − random*",
             "conditional rules − frequencies (new mechanisms)",
             "conditional rules − frequencies (same mechanisms)",
             "competent parents: effect model − frequencies",
             "all parents: effect model − frequencies",
             "effect model − unlearned move toward best fit"]
    forest(axes[1], [d[i] for i in b_ids], b_lab, "(b) Which edits improve? (top-5 precision)",
           "difference in share of top-5 ranked edits that improve\n(positive favours the first-named)", fmt="%+.3f",
           marks={"PC-T2-ALL-PREC": C_CONV})
    fig.suptitle("G-PROC1: archive transfer is large; no procedure was shown to exceed archive + local search (not evidence of equivalence)",
                 x=0.01, ha="left", fontsize=10.5)
    foot(fig, "Bars: 95% intervals ((a) normal or t over paired cells; thin line on the S3 model-procedure row: family-level interval; "
              "(b) parent-cluster bootstrap). Green/red: interval excludes 0; grey: interval includes 0 (not shown; not evidence "
              "of equivalence or of no effect). *Post hoc. In (b) the orange row is the precision gain "
              "that is matched by an unlearned 'move toward best fit' rule (last row); the related gain claim is retracted. "
              "Equal evaluation budgets within each stage (600 per run in S1-S2, 300 in S3). " + NOTE, width=200)
    fig.tight_layout(rect=(0, 0.09, 0.95, 0.94))
    save(fig, "fig-2")


# ------------------------------------------------------------------ Figure 3: G-EXPACQ
def fig3(d):
    fig, axes = plt.subplots(1, 2, figsize=(13.4, 5.8), gridspec_kw={"width_ratios": [1.1, 1]})
    a_ids = ["EA-EX1-CL-GP", "EA-EX1-CL-RANDH", "EA-EX1-SH-GP", "EA-EX1-PF-GP", "EA-EX1-PF-RANDH",
             "EA-EX1-COLL-EXCL", "EA-G1-PF", "EA-G1-CL"]
    a_lab = ["EX1 conditional learner, GP-EI's own histories − GP-EI",
             "EX1 conditional learner, random-search histories − GP-EI",
             "EX1 conditional learner, shuffled histories − GP-EI",
             "EX1 portfolio, GP-EI's own histories − GP-EI",
             "EX1 portfolio, random-search histories − GP-EI",
             "EX1 portfolio, GP-EI − random histories (artefact removed)",
             "G1 portfolio, GP-EI − random-search histories",
             "G1 conditional, GP-EI − random-search histories"]
    forest(axes[0], [d[i] for i in a_ids], a_lab, "(a) HPO-B v3 meta-train CV (752 tasks)",
           "difference in mean normalized regret, trials 1-10\n(negative favours the first-named)", lower_better=True, fmt="%+.4f")
    b_ids = ["EA-LOC-KH-GP", "EA-LOC-KHRS-GP", "EA-LOC-ONPOL", "EA-LC1-PRIMARY", "EA-LC1-SOBOL", "EA-LC1-SH", "EA-LC1-FIXED"]
    b_lab = ["LOC GP-EI + prior from GP-EI histories − GP-EI",
             "LOC GP-EI + prior from random histories − GP-EI",
             "LOC prior from GP-EI − from random histories",
             "LC1 CMA-ES + knowledge from GP-EI histories − CMA-ES",
             "LC1 CMA-ES + knowledge from space-filling histories − CMA-ES",
             "LC1 CMA-ES + content-free (shuffled) knowledge − CMA-ES",
             "LC1 one fixed generic configuration − CMA-ES*"]
    forest(axes[1], [d[i] for i in b_ids], b_lab, "(b) BBOB, 24 functions (d = 5)",
           "difference in mean log10 regret (LOC: trials 1-20; LC1: trials 1-45)\n(negative favours the first-named)",
           lower_better=True, fmt="%+.3f")
    fig.suptitle("G-EXPACQ: experimentation knowledge transfers within a search space; random-search histories give most of the gain",
                 x=0.01, ha="left", fontsize=10.5)
    foot(fig, "Thick bars: 95% intervals (EX1: dataset-cluster bootstrap; G1: 97.5% crossed bootstrap over datasets and collection runs, "
              "thin line: also resampling the 16 search spaces; BBOB: crossed bootstrap over functions, thin line: 5-group cluster). "
              "Green: interval excludes 0 favouring the first-named; red: against it; grey: includes 0 (not shown; not "
              "evidence of equivalence or of no effect). Equal query budgets within each comparison. "
              "*Post hoc. " + NOTE, width=200)
    fig.tight_layout(rect=(0, 0.09, 0.95, 0.94))
    save(fig, "fig-3")


if __name__ == "__main__":
    rows, data = load()
    fig1(rows)
    fig2(data)
    fig3(data)
    print("ok")
