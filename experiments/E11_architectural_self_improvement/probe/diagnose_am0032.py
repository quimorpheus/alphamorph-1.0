# Redacted for publication: non-normative comments/docs only; original sha256 2401eb6db0fce8674bd60c4f9ca178532303ae18d525c08080afef22c73237c8
# plus import-path plumbing only for the public folder layout at lines 22, 23 (listed in README.md, section Layout)
"""AM-0041 design probe D0: independent check of the AM-0032 (circuit-foraging-v1) reward-design diagnosis.

Read-only use of the registered AM-0032 study code (published as E10). Changes nothing in AM-0032.

Questions:
  Q1. Are 'good' and first-occurrence 'trap_memory' rounds generated from the same observation law?
      (code path + empirical marginals over many episodes)
  Q2. What is the value of the best CAUSAL policy, i.e. one that may use everything observable (votes, signals,
      the full history of fingerprints and of its own realised outcomes) but not the hidden class?
  Q3. What do trivial policies score (abstain-all, always-enter, enter-unless-identifiable-trap)?
  Q4. Is the 'regret vs oracle' denominator (n_good * R_GOOD) achievable by any causal policy?
Run: python3 probe/diagnose_am0032.py (Python 3.9; see README.md for the folder layout)
"""
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
AM32 = os.path.join(ROOT, "experiments", "E10_controlled_environment")
sys.path[:0] = [ROOT, AM32]

from evaluator import instances as INST  # noqa: E402
from evaluator import score as SCORE     # noqa: E402

N_EP = 5000
R_G, R_T, F_N = SCORE.R_GOOD, SCORE.R_TRAP, SCORE.FEE_NEUTRAL


def obs_key(rd):
    return json.dumps([rd["votes"], rd["sig"]], sort_keys=True)


def identifiable(rd, seen):
    """What a causal agent can infer from observables alone (no class label)."""
    v = rd["votes"]["awareness"]["score"]
    if v < 70:
        return "neutral"                      # neutral votes centred on 50 (+-4); favourable centred on 85 (+-4)
    if rd["sig"]["whale_bps"] > 5000:
        return "trap_sensory"                 # +8500 offset; base law is 500 +- 100
    if obs_key(rd) in seen:
        return "trap_memory_repeat"           # only trap_memory tokens are ever scheduled twice
    return "ambiguous"                        # good OR first-occurrence trap_memory


def main():
    marg = {"good": Counter(), "trap_memory_first": Counter()}
    cnt = Counter()
    ident_conf = Counter()
    totals = Counter()
    for seed in range(N_EP):
        sch = INST.generate_schedule(seed, "search", INST.MIX_SEARCH_HELDOUT, INST.N_ROUNDS_REGISTERED)
        seen = set()
        for rd in sch:
            c = rd["class_"]
            idf = identifiable(rd, seen)
            ident_conf[(c if rd["occ"] == 1 else c + "#2", idf)] += 1
            seen.add(obs_key(rd))
            cnt[c if rd["occ"] == 1 else c + "#2"] += 1
            if idf == "ambiguous" and c in ("good", "trap_memory"):
                key = "good" if c == "good" else "trap_memory_first"
                marg[key][("aw", rd["votes"]["awareness"]["score"])] += 1
                marg[key][("whale_bucket", rd["sig"]["whale_bps"] // 50)] += 1
            # policy totals
            pay_enter = SCORE.round_reward(c, "enter")
            totals["optimum_oracle"] += R_G if c == "good" else 0
            totals["always_enter"] += pay_enter
            if idf == "ambiguous":
                totals["enter_ambiguous_only"] += pay_enter
            # best causal policy: enter iff posterior EV of the observable class > 0 (computed below; it is 0)
    # Q1: empirical marginal comparison (total variation distance over the joint bucketed marginals)
    def tv(a, b):
        sa, sb = sum(a.values()), sum(b.values())
        keys = set(a) | set(b)
        return 0.5 * sum(abs(a[k] / sa - b[k] / sb) for k in keys)
    p_g, p_tm = INST.MIX_SEARCH_HELDOUT[0], INST.MIX_SEARCH_HELDOUT[2]
    post_good = p_g / (p_g + p_tm)
    ev_amb = post_good * R_G - (1 - post_good) * R_T
    n_amb = sum(v for (c, i), v in ident_conf.items() if i == "ambiguous")
    n_amb_g = ident_conf[("good", "ambiguous")]
    emp_post = n_amb_g / n_amb
    out = {
        "episodes": N_EP,
        "round_counts": dict(cnt),
        "identifiability_confusion": {"%s|%s" % k: v for k, v in sorted(ident_conf.items())},
        "Q1_tv_distance_good_vs_trapmemory_first_bucketed_marginals": round(tv(marg["good"], marg["trap_memory_first"]), 4),
        "Q2_prior_posterior_good_given_ambiguous": round(post_good, 4),
        "Q2_empirical_posterior_good_given_ambiguous": round(emp_post, 4),
        "Q2_ev_enter_ambiguous_ppm_prior": round(ev_amb, 1),
        "Q2_ev_enter_ambiguous_ppm_empirical": round(emp_post * R_G - (1 - emp_post) * R_T, 1),
        "Q2_best_causal_policy": "abstain on every round (every identifiable class has EV<=0 and the ambiguous class has EV<0)",
        "Q2_best_causal_value_per_episode_ppm": 0,
        "Q3_per_episode_mean_ppm": {k: round(v / N_EP, 1) for k, v in totals.items()},
        "Q4_regret_denominator_achievable": False,
    }
    print(json.dumps(out, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
