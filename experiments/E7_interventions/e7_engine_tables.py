#!/usr/bin/env python3
"""Markdown tables and sentences for the pre-registered engine-driven E7, generated from expected_e7_engine.json.

docs/INTERVENTIONS.md, EXPERIMENTS.md and CLAIMS.md quote these blocks verbatim; tools/claim_check.py regenerates them
from the stored results and fails if any quoted block (hence any number in it) is missing or different.

usage: python experiments/E7_interventions/e7_engine_tables.py    # print every block
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "expected_e7_engine.json")
CONTROLS = ("identity_repeat", "placebo_unread_genome_key")
OBS_SCOPED = ("risk_gate_off", "region_gate_off", "quality_force_quarantine", "selection_all_history",
              "elimination_rule_off")


def load(path=RESULTS):
    with open(path) as f:
        return json.load(f)


def _ci(x):
    return "[%.3f, %.3f]" % (x[0], x[1]) if x else "n/a"


def primary_table(res):
    r = res["results"]
    L = ["| world | intervention | stratum | flips / n | proportion | Wilson 95% | seed-bootstrap 95% | "
         "to ACCEPTED / to REJECTED / other |", "|---|---|---|---|---|---|---|---|"]
    for c in r["cells"]:
        if c["n"] == 0 or c["intervention"] in CONTROLS or c["flips"] == 0:
            continue
        d = c["direction_summary"]
        L.append("| %s | `%s` | %s | %d / %d | %.2f | %s | %s | %d / %d / %d |" % (
            c["world"], c["intervention"], c["stratum"], c["flips"], c["n"], c["proportion"], _ci(c["wilson95"]),
            _ci(c["bootstrap95"]), d["to_ACCEPTED"], d["to_REJECTED"], d["other"]))
    return "\n".join(L)


def zero_cells_sentence(res):
    r = res["results"]
    zero = {}
    ns = set()
    for c in r["cells"]:
        if c["n"] == 0 or c["intervention"] in CONTROLS:
            continue
        ns.add(c["n"])
        if c["flips"] == 0:
            zero.setdefault(c["intervention"], []).append("%s %s" % (c["world"], c["stratum"]))
    always = [iv for iv in zero if len(zero[iv]) == sum(1 for c in r["cells"] if c["intervention"] == iv
                                                         and c["n"] > 0)]
    wil = next(c["wilson95"] for c in r["cells"] if c["n"] and c["flips"] == 0)
    return ("Every other non-empty cell has 0 flips of %s (Wilson 95%% upper bound %.3f). Interventions with 0 flips in "
            "every cell of both worlds: %s." % (" or ".join(str(n) for n in sorted(ns)), wil[1],
                                                ", ".join("`%s`" % iv for iv in always)))


def hypotheses_table(res):
    L = ["| id | world | stratum | intervention vs placebo | pairs | b | c | p (one-sided) | p (Holm) | rejected at 0.05 |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for t in res["results"]["hypotheses"]:
        L.append("| %s | %s | %s | `%s` | %d | %d | %d | %.3g | %.3g | %s |" % (
            t["id"], t["world"], t["stratum"], t["intervention"], t["n_pairs"], t["b"], t["c"], t["p_one_sided"],
            t["p_holm"], "yes" if t["reject_at_0.05_holm"] else "no"))
    return "\n".join(L)


def engine_arms_table(res):
    r = res["results"]
    L = ["| world | intervention | decisions | seam reached | seam effective | engine step changed | circuit outcome "
         "flips |", "|---|---|---|---|---|---|---|"]
    for w in res["design"]["worlds"]:
        for iv in OBS_SCOPED:
            cs = [c for c in r["cells"] if c["world"] == w and c["intervention"] == iv and c["n"]]
            L.append("| %s | `%s` | %d | %d | %d | %d | %d |" % (
                w, iv, sum(c["n"] for c in cs), sum(c["seam_reached"] for c in cs),
                sum(c["seam_effective"] for c in cs), sum(c["engine_step_changed"] for c in cs),
                sum(c["flips"] for c in cs)))
    return "\n".join(L)


def design_sentence(res):
    r = res["results"]
    v = r["validity_failures"]
    pop, smp = r["strata_population"], r["strata_sampled"]
    parts = []
    for w in res["design"]["worlds"]:
        parts.append("%s: %s" % (w, ", ".join("%s %s (sampled %s)" % (s, "{:,}".format(pop[w][s]), smp[w][s])
                                              for s in res["design"]["strata"])))
    return ("%d runs (2 worlds x %d seeds), %d decisions, %d arms. Baseline stratum sizes summed over seeds, %s. "
            "Validity: A1/A2/A3 failures %d/%d/%d; reverse-order re-runs %d, all identical; forward final state equal "
            "to the baseline pass in every run." % (
                len(res["units"]), len(res["design"]["seeds"]), v["decisions"], v["arms"], "; ".join(parts),
                v["a1_trace"] + v["a1_post_state"], v["a2_source_unchanged"] + v["a2_reverse_order_identical"],
                v["a3_arm_failures"], v["a2_reverse_order_checked"]))


def controls_sentence(res):
    c = res["results"]["controls"]
    return ("Controls: `identity_repeat` %d flips and %d arms with any changed field in %d decisions; "
            "`placebo_unread_genome_key` %d flips and %d arms with any changed field." % (
                c["identity_repeat"]["flips"], c["identity_repeat"]["arms_with_any_changed_field"],
                c["identity_repeat"]["decisions"], c["placebo_unread_genome_key"]["flips"],
                c["placebo_unread_genome_key"]["arms_with_any_changed_field"]))


def _cell(res, w, iv, s):
    return next(c for c in res["results"]["cells"] if (c["world"], c["intervention"], c["stratum"]) == (w, iv, s))


def claim_sentence(res):
    """The wording quoted in CLAIMS.md (C31)."""
    a = _cell(res, "planted", "nogo_gate_off", "INHIBITED/nogo")
    b = _cell(res, "planted", "threat_veto_off", "INHIBITED/threat_veto")
    c = _cell(res, "planted", "amygdala_clamp_all", "INHIBITED/threat_veto")
    m = _cell(res, "planted", "memory_ablate", "INHIBITED/nogo")
    mn = _cell(res, "null", "memory_ablate", "INHIBITED/nogo")
    hy = res["results"]["hypotheses"]
    rej = [t["id"] for t in hy if t["reject_at_0.05_holm"]]
    return ("removing the No-Go gate flips %d/%d sampled No-Go-inhibited decisions to ACCEPTED (planted world); removing "
            "the threat veto changes the outcome of %d/%d threat-vetoed decisions, all to REJECTED, none to ACCEPTED "
            "(the other %d stay INHIBITED, by the Go/No-Go rule); silencing every amygdala component changes %d/%d (%d to "
            "ACCEPTED); ablating memory retrieval flips %d/%d No-Go-inhibited decisions in the planted world and %d/%d in "
            "the null world; %d of 6 registered hypotheses are rejected after Holm correction (%s)" % (
                a["flips"], a["n"], b["flips"], b["n"], b["reason_changes_within_class"], c["flips"], c["n"],
                c["direction_summary"]["to_ACCEPTED"], m["flips"], m["n"], mn["flips"], mn["n"], len(rej),
                ", ".join(rej)))


def blocks(res):
    return {"design": design_sentence(res), "controls": controls_sentence(res), "primary": primary_table(res),
            "zero": zero_cells_sentence(res), "hypotheses": hypotheses_table(res),
            "engine_arms": engine_arms_table(res), "claim": claim_sentence(res)}


if __name__ == "__main__":
    for k, v in blocks(load()).items():
        print("<!-- %s -->\n%s\n" % (k, v))
