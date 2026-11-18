"""Human-readable decision traces for the authentic circuit layer (R2 overlay file).

For a recorded decision this module re-runs the PURE circuits.engine.evaluate on the recorded inputs (see
braincore.record), checks that the re-run reproduces the decision stored in the hash chain, and explains it:
which signals fired, what memory was retrieved, which inhibitory / conflict / threat terms applied, the go/no-go margin,
and why the decision was ACCEPTED, INHIBITED or REJECTED.

Outcome classes (a reading aid on top of the authentic closed stage vocabulary circuits.model.stage_of):
  ACCEPTED   action 'enter' (stage 'enter').
  INHIBITED  an inhibitory mechanism blocked the entry: an absolute veto (risk_veto, threat_veto, acc_conflict;
             stage 'veto') or the basal-ganglia competition was lost to No-Go (reason 'nogo': Go - No-Go below the
             required margin, or Go below its floor).
  REJECTED   no inhibition was needed: too little evidence (no_plan, no_attention), the candidate is specialised to
             another regime (off_regime), or the execution stage refused (no_quote, below_min_size, position_cap,
             risk_gate, no_fill).
Nothing here changes a decision; it only reads records and re-evaluates pure functions."""
from ..circuits import engine as E
from ..circuits.model import (GO, NOGO, PPM, VETO_REASONS, EXECUTION_REASONS, SPECIALISTS, mulppm, stage_of)

OUTCOMES = ("ACCEPTED", "INHIBITED", "REJECTED")
INHIBITORY = tuple(VETO_REASONS) + ("nogo",)
SHOWN_SIGNALS = ("trades", "age_blocks", "buy_flow_short_bps", "trades_per_100b", "price_chg_20_bps",
                 "grad_progress_bps", "impact_small_bps", "sniper_bps", "whale_bps", "creator_self_buy_bps",
                 "first_buyers_conc_bps", "creator_tier", "creator_prior_launches", "creator_prior_win_bps")


def base_reason(reason):
    r = reason or ""
    return r.split(":")[-1] if r.startswith("sensory_only:") else r


def outcome_of(action, reason):
    if action == "enter":
        return "ACCEPTED"
    return "INHIBITED" if base_reason(reason) in INHIBITORY else "REJECTED"


class TraceMismatch(Exception):
    """The re-evaluated decision differs from the recorded one (the trace would not explain the real decision)."""


def _edge_inputs(contribs, weights, dst):
    out = []
    for key, sign, act in contribs:
        if key.split(">")[1] != dst:
            continue
        w = weights.get(key, 0)
        out.append({"edge": key, "sign": "+" if sign > 0 else "-", "weight_ppm": w, "src_activation_ppm": act,
                    "contribution_ppm": sign * mulppm(w, act)})
    out.sort(key=lambda d: (-abs(d["contribution_ppm"]), d["edge"]))
    return out


def explain(genome, weights, ctx, body, cand=None, token=None, seq=None):
    """Re-evaluate one recorded decision and return its trace dict (JSON-serialisable, ints and short strings)."""
    out = E.evaluate(genome, weights, ctx)
    for k_body, k_out in (("go", "go_ppm"), ("nogo", "nogo_ppm"), ("threat", "threat_ppm"), ("combined", "combined_ppm"),
                          ("spread", "spread_ppm"), ("gate", "gate"), ("iters", "iters"), ("converged", "converged"),
                          ("sens", "sens_ppm"), ("plan", "plan_ppm"), ("attn", "attention_ppm")):
        if body.get(k_body) != out[k_out]:
            raise TraceMismatch("seq %s: recorded %s=%r, re-evaluated %r" % (seq, k_body, body.get(k_body), out[k_out]))
    final_reason = body["reason"]
    if base_reason(final_reason) not in EXECUTION_REASONS + ("off_regime",) and (out["action"], out["reason"]) != (
            body["action"], final_reason):
        raise TraceMismatch("seq %s: recorded %s/%s, re-evaluated %s/%s" % (seq, body["action"], final_reason,
                                                                             out["action"], out["reason"]))
    sig = ctx["sig"]
    votes = ctx.get("votes") or {}
    have_votes = all(isinstance(votes.get(r), dict) for r in out["consulted"])
    sens, sens_ch = E.sensory_proposal(sig)
    sal = E.salience(sig, out["combined_ppm"] if have_votes else sens)
    if not have_votes:
        sal["votes"] = 0
    mem = ctx.get("mem") or {}
    h_act, pol = E.hippo_drive(mem)
    act = out["act"]
    margin = out["go_ppm"] - out["nogo_ppm"]
    plan_thr = genome["enter_ppm"] if have_votes else genome["sens_enter_ppm"]
    outcome = outcome_of(body["action"], final_reason)
    tr = {
        "seq": seq, "candidate": cand, "token": token, "obs": body.get("obs"), "outcome": outcome,
        "stage": stage_of(body["action"], final_reason), "reason": final_reason, "circuit_reason": out["reason"],
        "action": body["action"], "size_micro": body.get("size_micro", 0), "regime": body.get("regime"),
        "candidate_regime": genome.get("regime"), "source": out["source"],
        "signals": {
            "raw": {k: sig[k] for k in SHOWN_SIGNALS if sig.get(k) is not None},
            "sensory_proposal_ppm": sens, "sensory_channels_ppm": dict(sorted(sens_ch.items())),
            "fired": sorted(k for k, v in sens_ch.items() if v > 0),
            "salience_ppm": dict(sorted(sal.items())), "routed": list(out["gate"]),
            "attention_ppm": out["attention_ppm"], "attention_floor_ppm": genome["req_floor_ppm"],
        },
        "votes": {"present": have_votes,
                  "scores": {r: votes[r]["score"] for r in SPECIALISTS if isinstance(votes.get(r), dict)},
                  "risk_veto": bool(isinstance(votes.get("risk"), dict) and votes["risk"].get("veto")),
                  "combined_ppm": out["combined_ppm"], "spread_ppm": out["spread_ppm"]},
        "memory": {"n": mem.get("n", 0), "n_own": mem.get("n_own", 0), "n_base": mem.get("n_base", 0),
                   "neff_ppm": mem.get("neff_ppm", 0), "mean_ret_ppm": mem.get("mean_ret_ppm", 0),
                   "hippocampus_drive_ppm": h_act, "polarity": "+" if pol > 0 else "-",
                   "episodes": [{k: e[k] for k in ("id", "token", "dist", "ret_ppm", "role", "weight_ppm")}
                                for e in mem.get("episodes", [])]},
        "inhibition": {"threat_ppm": out["threat_ppm"], "veto_ppm": genome["veto_ppm"],
                       "threat_components_ppm": {k: v for k, v in sorted(out["components"].items()) if v},
                       "acc_conflict_ppm": act.get("acc", 0), "acc_abstain_ppm": genome["acc_abstain_ppm"],
                       "cerebellum_cost_ppm": act.get("cerebellum", 0), "nogo_bias_ppm": genome["nogo_bias_ppm"],
                       "inputs_to_go": _edge_inputs(out["contribs"], weights, GO),
                       "inputs_to_nogo": _edge_inputs(out["contribs"], weights, NOGO)},
        "go_nogo": {"go_ppm": out["go_ppm"], "nogo_ppm": out["nogo_ppm"], "margin_ppm": margin,
                    "required_margin_ppm": genome["go_margin_ppm"], "go_floor_ppm": genome["go_floor_ppm"],
                    "plan_ppm": out["plan_ppm"], "plan_threshold_ppm": plan_thr, "iters": out["iters"],
                    "converged": out["converged"]},
        "execution": {"quote": body.get("quote"), "gate_violations": body.get("gate_violations") or []},
    }
    tr["why"] = _why(tr, genome)
    return tr


def _top(d, n=3):
    return ", ".join("%s %d" % (k, v) for k, v in sorted(d.items(), key=lambda kv: (-kv[1], kv[0]))[:n]) or "none"


def _why(tr, g):
    r = base_reason(tr["reason"])
    inh, gn, sg = tr["inhibition"], tr["go_nogo"], tr["signals"]
    if tr["outcome"] == "ACCEPTED":
        q = tr["execution"]["quote"] or {}
        return ("ACCEPTED: no absolute veto (threat %d < veto %d; ACC %d < %d); plan %d >= threshold %d; Go %d beat "
                "No-Go %d by %d >= required %d (Go floor %d); paper risk gate passed, size %d micro (binding cap %s)."
                % (inh["threat_ppm"], inh["veto_ppm"], inh["acc_conflict_ppm"], inh["acc_abstain_ppm"], gn["plan_ppm"],
                   gn["plan_threshold_ppm"], gn["go_ppm"], gn["nogo_ppm"], gn["margin_ppm"], gn["required_margin_ppm"],
                   gn["go_floor_ppm"], tr["size_micro"], q.get("binding_cap")))
    if r == "risk_veto":
        return "INHIBITED: the risk specialist vetoed the entry; an absolute veto that no Go/No-Go margin can override."
    if r == "threat_veto":
        return ("INHIBITED: amygdala threat %d >= veto threshold %d (absolute veto). Threat components: %s."
                % (inh["threat_ppm"], inh["veto_ppm"], _top(inh["threat_components_ppm"])))
    if r == "acc_conflict":
        return ("INHIBITED: ACC conflict activation %d >= abstain threshold %d (vote spread %s, memory polarity %s)."
                % (inh["acc_conflict_ppm"], inh["acc_abstain_ppm"], tr["votes"]["spread_ppm"], tr["memory"]["polarity"]))
    if r == "nogo":
        neg = [d for d in inh["inputs_to_go"] if d["contribution_ppm"] < 0]
        cause = ("margin %d (Go %d - No-Go %d) < required %d" % (gn["margin_ppm"], gn["go_ppm"], gn["nogo_ppm"],
                                                                gn["required_margin_ppm"])
                 if gn["margin_ppm"] < gn["required_margin_ppm"] else
                 "Go %d < floor %d" % (gn["go_ppm"], gn["go_floor_ppm"]))
        return ("INHIBITED: Go/No-Go competition lost: %s. Strongest inhibitory inputs to Go: %s; threat %d, ACC %d."
                % (cause, ", ".join("%s %d" % (d["edge"], d["contribution_ppm"]) for d in neg[:3]) or "none",
                   inh["threat_ppm"], inh["acc_conflict_ppm"]))
    if r == "no_plan":
        return ("REJECTED: plan %d below entry threshold %d: not enough positive evidence (no inhibition was needed)."
                % (gn["plan_ppm"], gn["plan_threshold_ppm"]))
    if r == "no_attention":
        return ("REJECTED: thalamic attention %d below floor %d: the evidence was not salient enough to act on."
                % (sg["attention_ppm"], sg["attention_floor_ppm"]))
    if r == "off_regime":
        return ("REJECTED: this candidate is specialised to regime %s and the observation is in regime %s (the circuit "
                "alone said %s)." % (tr["candidate_regime"], tr["regime"], tr["circuit_reason"] or "go"))
    if r in EXECUTION_REASONS:
        q = tr["execution"]["quote"] or {}
        return ("REJECTED at execution: %s (the circuit said go; binding cap %s, size %s micro, min order %s, gate "
                "violations %s)." % (r, q.get("binding_cap"), q.get("size_micro"), q.get("min_order_micro"),
                                     tr["execution"]["gate_violations"] or "none"))
    return "%s: reason %s" % (tr["outcome"], tr["reason"])


def build_traces(layer, recorder):
    """Pair every 'decision' chain record of `layer` (needs a CircuitStore) with the recorder's evaluate() call and
    return the list of traces in chain order. Raises TraceMismatch if the pairing or a re-evaluation disagrees."""
    if layer.cs is None:
        raise ValueError("build_traces needs a layer with a CircuitStore")
    import json
    rows = [r for r in layer.cs.chain_rows() if r["type"] == "decision"]
    if len(rows) != len(recorder.calls):
        raise TraceMismatch("%d decision records but %d recorded evaluate() calls" % (len(rows), len(recorder.calls)))
    out = []
    for r, call in zip(rows, recorder.calls):
        body = json.loads(r["body"])["body"]
        if body["ghash"] != call["ghash"]:
            raise TraceMismatch("seq %d: genome hash differs from the recorded call" % r["seq"])
        out.append(explain(recorder.genomes[call["ghash"]], call["weights"], call["ctx"], body, r["candidate_id"],
                           r["token"], r["seq"]))
    return out


def render(tr):
    """Multi-line plain-text rendering of one trace."""
    s, m, i, g, v = tr["signals"], tr["memory"], tr["inhibition"], tr["go_nogo"], tr["votes"]
    L = ["DECISION seq=%s candidate=%s token=%s obs=%s -> %s (stage %s, reason %s, action %s)"
         % (tr["seq"], tr["candidate"], tr["token"], tr["obs"], tr["outcome"], tr["stage"], tr["reason"], tr["action"]),
         "  why: " + tr["why"],
         "  signals: " + ", ".join("%s=%s" % (k, s["raw"][k]) for k in s["raw"]),
         "  sensory channels fired (ppm): %s; sensory proposal %d" % (
             ", ".join("%s %d" % (k, s["sensory_channels_ppm"][k]) for k in s["fired"]) or "none",
             s["sensory_proposal_ppm"]),
         "  attention: routed %s (salience %s), attention %d vs floor %d" % (
             "/".join(s["routed"]) or "-", ", ".join("%s %d" % kv for kv in s["salience_ppm"].items()),
             s["attention_ppm"], s["attention_floor_ppm"]),
         "  votes: %s" % ("absent (sensory-only decision)" if not v["present"] else
                          "%s, combined %s, spread %s, risk veto %s" % (
                              ", ".join("%s %d" % kv for kv in v["scores"].items()), v["combined_ppm"],
                              v["spread_ppm"], v["risk_veto"])),
         "  memory: %d episodes (own %d, baseline %d, neff %d ppm), mean return %d ppm -> hippocampus drive %d (%s)"
         % (m["n"], m["n_own"], m["n_base"], m["neff_ppm"], m["mean_ret_ppm"], m["hippocampus_drive_ppm"],
            m["polarity"])]
    for e in m["episodes"][:5]:
        L.append("    episode %d token %s dist %d ret %d ppm (%s, weight %d)" % (
            e["id"], e["token"], e["dist"], e["ret_ppm"], e["role"], e["weight_ppm"]))
    L += ["  threat (amygdala): %d vs veto %d; components: %s" % (
              i["threat_ppm"], i["veto_ppm"], _top(i["threat_components_ppm"], 8)),
          "  conflict (ACC): %d vs abstain %d; cerebellum cost %d; No-Go bias %d" % (
              i["acc_conflict_ppm"], i["acc_abstain_ppm"], i["cerebellum_cost_ppm"], i["nogo_bias_ppm"]),
          "  inputs to Go: " + ", ".join("%s %+d" % (d["edge"], d["contribution_ppm"]) for d in i["inputs_to_go"]),
          "  inputs to No-Go: " + ", ".join("%s %+d" % (d["edge"], d["contribution_ppm"]) for d in i["inputs_to_nogo"]),
          "  go/no-go: Go %d, No-Go %d, margin %d (required %d, Go floor %d); plan %d vs threshold %d; %d iterations%s"
          % (g["go_ppm"], g["nogo_ppm"], g["margin_ppm"], g["required_margin_ppm"], g["go_floor_ppm"], g["plan_ppm"],
             g["plan_threshold_ppm"], g["iters"], "" if g["converged"] else " (not converged)")]
    if tr["execution"]["quote"]:
        L.append("  execution: %s" % (tr["execution"]["quote"],))
    return "\n".join(L)
