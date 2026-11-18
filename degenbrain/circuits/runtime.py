"""CircuitLayer: the shadow runtime. A state machine driven ONLY by (a) ordered observations (on_obs) and (b) recorded
specialist-vote records (on_votes). Everything it produces is a pure function of those inputs, the stored weights and
the genome, so replaying the same stored inputs yields the same circuit hash chain, with no network and no clock."""
import copy
import json
from collections import OrderedDict

from .. import ensemble as ens
from .. import evolution as evo
from ..paper import Book, risk_gate
from ..store import canon, sha
from . import engine as eng
from . import learning as lrn
from . import memory as mem
from . import research as rsh
from .evolve import (Candidate, criteria, promotion_check, mutate, with_weights, welch_milli, FROZEN_ID,
                     research_mutate, too_similar)
from .model import (VERSION, PPM, GO, NOGO, NODES, SPECIALISTS, default_genome, genome_hash, weights_hash,
                    validate_message, ekey, stage_of)
from .store import Chain

TP_BPS, SL_BPS, MAX_HOLD_BLOCKS = 600, 400, 200      # the fixed exit rule every model book uses (brain._model_process)
MEMORY_K = 5
MAX_ENS_OUT = 5000
SENS_MIN_TRADES = 3          # a token needs this many trades before the sensory path looks at it
SENS_EVERY_TRADES = 5        # ... and is re-examined at most every N new trades
SENS_MAX_PER_TOKEN = 12      # bounded work/records per token
LABEL = "DETERMINISTIC_POLICY"
KIND_MAP = {"veto": "veto", "memory": "memory", "decision": "decision", "learning": "learning",
            "evolution": "evolution"}
MAX_ERRORS = 5


def _int(x, d=0):
    return x if type(x) is int else d


class CircuitLayer:
    def __init__(self, risk, cstore=None, emit=None, t_crit=2.7, crit=None, seed=1337, gen_trades=40,
                 prompt_refs=(), genome=None, research=None):
        self.risk, self.cs, self.emit = risk, cstore, emit
        self.t_crit, self.crit, self.seed, self.gen_trades = t_crit, criteria(crit), seed, gen_trades
        self.prompt_refs = tuple(prompt_refs)
        self.chain = Chain(cstore)
        self.mem = mem.Episodic(sink=cstore)
        self.reserves, self.sym, self.tax, self.grad = {}, {}, {}, set()
        self.t = self.obs_id = self.block = 0
        self.gen = self.gen_closed = 0
        self.research = rsh.normalize(research) if research is not None else rsh.normalize()
        # research-generation trigger counters (since the last research generation); all derived from the replayed stream
        self.rgen = 0                     # research generations so far (separate from `gen` = performance generations)
        self.r_obs = self.r_opps = self.r_evalgens = self.r_block_obs = 0
        self.r_born = 0
        self.gen_log = []                 # bounded log of generation records (kind, counters, born/retired)
        self.skip_log = {}                # reason -> count of research generations that could not spawn
        self.replica = Book("ens-replica", risk)
        self.ens_out = []                 # (entry_obs, pnl, cost) closed baseline trades (bounded)
        self.ens_decisions = self.ens_cost = 0
        self.ens_pending = {}
        self.cands, self.order, self.next_cand = {}, [], 0
        self.leading = None
        self.last_mem = OrderedDict()     # token -> latest retrieval (bounded)
        self.errors = 0
        self.consecutive_errors = 0
        self.last_error = None
        self.disabled = None
        self.decisions = 0
        self.trace = None                 # diagnostics only (circuits.diagnose): list collecting evaluate() inputs of c0
        self.sens_last, self.sens_n = {}, {}          # token -> trades at last sensory evaluation / count
        self.sensory_decisions = 0
        self.backfill = None              # benchmark-only read access to a store holding legacy intel_ensemble rows
        self._spawn(genome or default_genome(), None, "root", {"kind": "root"})
        self.c0_hash = self.cands[FROZEN_ID].ghash

    # ------------------------------------------------------------------ plumbing
    def challengers(self):
        return [c for c in self.alive() if not c.frozen]

    def _spawn(self, genome, parent, reason, mutation, kind="performance"):
        # HARD cap on simultaneous challengers (c0, the frozen control, is not one of them). The root is spawned first.
        if self.order and len(self.challengers()) >= rsh.HARD_MAX_POP:
            raise RuntimeError("population hard cap (%d challengers) reached" % rsh.HARD_MAX_POP)
        cid = "c%d" % self.next_cand
        self.next_cand += 1
        c = Candidate(cid, genome, self.risk, parent_id=parent, born_gen=self.gen, mutation=mutation,
                      born_obs=self.obs_id, kind=kind)
        self.cands[cid] = c
        self.order.append(cid)
        if self.cs:
            self.cs.lineage_put(cid, parent, self.gen, mutation, c.status, reason, genome, c.ghash, self._lmeta(c))
            self.cs.weights_put(cid, c.ghash, c.weights, 0, self.obs_id)
        return c

    def _lmeta(self, c):
        """Lineage evidence stored with the candidate (JSON, additive): hashes, mutation, fitness, learned deltas."""
        par = self.cands.get(c.parent_id) if c.parent_id else None
        return {"genome_hash": c.ghash, "parent_hash": par.ghash if par else None, "regime": c.genome["regime"],
                "frozen": c.frozen, "closed": c.stat.n, "fitness": c.fitness, "weight_deltas": c.weight_deltas(),
                "updates": c.updates, "inference": dict(c.inference), "born_obs": c.born_obs, "kind": c.kind,
                "retired_reason": c.retired_reason, "evaluated_opps": c.evaluated_opps(), "cf_closed": c.cf.n,
                "born_rgen": (c.mutation or {}).get("rgen")}

    def alive(self):
        return [self.cands[i] for i in self.order if self.cands[i].status in ("shadow", "leading")]

    def _rec(self, typ, cand, token, body):
        seq, h, fresh = self.chain.append(typ, self.t, cand, token, body)
        return seq, fresh

    def _event(self, seq, fresh, idx, cand, kind, circuit, token, refs, detail):
        if fresh and self.cs is not None:
            self.cs.add_event(seq, idx, cand, self.t, kind, circuit, token, refs, detail)

    def _emit(self, typ, payload):
        if self.emit:
            self.emit(typ, LABEL, payload)

    def fail(self, where, exc):
        self.errors += 1
        self.consecutive_errors += 1
        self.last_error = "%s: %s: %s" % (where, type(exc).__name__, str(exc)[:160])
        if self.cs is not None:
            try:
                self.cs.set_state("last_error", {"where": where, "error": self.last_error, "errors": self.errors})
            except Exception:
                pass
        if self.consecutive_errors >= MAX_ERRORS:
            self.disabled = "disabled after %d consecutive errors (last: %s)" % (MAX_ERRORS, self.last_error)

    # ------------------------------------------------------------------ observations
    def on_obs(self, obs):
        if self.disabled:
            return
        oid = obs.get("id")
        self.obs_id = oid if type(oid) is int else self.obs_id + 1
        self.t = max(self.t, _int(obs.get("ts")))
        self.block = max(self.block, _int(obs.get("block")))
        tok, kind, p = obs["token"], obs["kind"], obs.get("payload") or {}
        if kind == "created":
            self.sym[tok] = str(p.get("symbol", ""))[:16]
            tx = p.get("creatorTaxBps")
            if type(tx) is int and 0 <= tx <= 10000:
                self.tax[tok] = tx
        elif kind in ("trade", "mark"):
            try:
                self.reserves[tok] = (int(p["vQuote"]), int(p["vToken"]))
            except (KeyError, TypeError, ValueError):
                pass
        elif kind == "graduated":
            self.grad.add(tok)
        self._exits(obs)
        for b in [self.replica] + [self.cands[i].book for i in self.order
                                    if self.cands[i].status in ("shadow", "leading") or self.cands[i].book.positions]:
            b.update_risk(self.t, self.reserves)
        if kind == "trade" and self.reserves.get(tok) and tok not in self.grad:
            self._count_eligible()
        self._maybe_generation()
        self._maybe_research()

    def _exit_reason(self, b, token, pos, obs_block):
        if token in self.grad:
            return "graduation_unquoted"
        res = self.reserves.get(token)
        if not res:
            return None
        pnl_bps = (b.mark(token, self.reserves) - pos.cost) * 10000 // pos.cost
        return ("take_profit" if pnl_bps >= TP_BPS else "stop_loss" if pnl_bps <= -SL_BPS else
                "max_hold" if obs_block - pos.entry_block >= MAX_HOLD_BLOCKS else None)

    def _exits(self, obs):
        blk = self.block
        books = [("ens", None, self.replica)]
        for i in self.order:
            c = self.cands[i]
            books.append(("real", c, c.book))
            books.append(("cf", c, c.cf_book))
        for tag, c, b in books:
            for token in sorted(b.positions):
                pos = b.positions[token]
                res = self.reserves.get(token)
                if not res:
                    continue
                reason = self._exit_reason(b, token, pos, blk)
                if not reason:
                    continue
                fill, closed = b.sell(token, *res)
                if tag == "ens":
                    self._ens_closed(token, fill, closed, reason)
                elif tag == "real":
                    self._real_closed(c, token, fill, closed, reason)
                else:
                    self._cf_closed(c, token, closed, reason)

    # ------------------------------------------------------------------ closes
    @staticmethod
    def _ret(closed):
        return closed["pnl"] * PPM // closed["cost"] if closed["cost"] > 0 else 0

    def _episode(self, source, token, closed, vec):
        # separated by SOURCE: 'baseline' (ensemble replica outcomes) vs 'own:<cid>' (that candidate's own closed
        # shadow trades). One episode per (source, token, decision obs).
        return self.mem.add("%s:%s" % (token, closed["entry_obs"]), token, vec, self._ret(closed), closed["cost"],
                            closed["entry_obs"], self.obs_id, self.t, source=source)

    def _ens_closed(self, token, fill, closed, reason):
        pend = self.ens_pending.pop(token, {})
        self.ens_out.append((closed["entry_obs"], closed["pnl"], closed["cost"], pend.get("regime", "any")))
        if len(self.ens_out) > MAX_ENS_OUT:
            del self.ens_out[:MAX_ENS_OUT // 5]
        ep = self._episode(mem.BASELINE, token, closed, pend.get("vec", mem.vectorize({})))
        seq, fresh = self._rec("baseline_close", None, token,
                               {"ret_ppm": self._ret(closed), "reason": reason, "entry_obs": closed["entry_obs"],
                                "episode": ep["id"] if ep else None})
        self._evaluate_promotion(promote=False)

    @staticmethod
    def _valid_close(closed, fill):
        """Validated outcome capture: only a well-formed realised close (ints, positive cost) may teach the circuit."""
        return (isinstance(closed, dict) and type(closed.get("pnl")) is int and type(closed.get("cost")) is int
                and closed["cost"] > 0 and type(closed.get("entry_obs")) is int and isinstance(fill, dict)
                and type(fill.get("fee", 0)) is int)

    def _real_closed(self, c, token, fill, closed, reason):
        pend = c.pending.pop(token, None) or {"contribs": [], "margin": 0, "vec": mem.vectorize({}), "fee": 0}
        if not self._valid_close(closed, fill):
            self._rec("learning_rejected", c.id, token, {"reason": "invalid_close", "label": "REJECTED_OUTCOME"})
            return
        c.stat.add(closed["pnl"], closed["cost"])
        c.add_out(closed["entry_obs"], closed["pnl"], closed["cost"], pend.get("regime", "any"))
        if c.frozen:
            self.r_opps += 1                 # the control's priced outcome: one valid evaluated opportunity
        ret = self._ret(closed)
        w_before = dict(c.weights)
        w, info = lrn.rpe_update(c.weights, c.priors, pend["contribs"], ret, pend["margin"], c.genome["lr_ppm"],
                                 c.genome["decay_ppm"])
        c.weights = w
        c.updates += 1
        c.da_ppm = lrn.da_update(c.da_ppm, info["norm_ppm"])
        realized = (pend["fee"] + fill["fee"] + 2 * self.risk.gas_micro) * PPM // closed["cost"] if closed["cost"] else 0
        c.friction_ppm = lrn.friction_update(c.friction_ppm, realized)
        ep = self._episode(mem.own_source(c.id), token, closed, pend["vec"])
        body = {"entry_obs": closed["entry_obs"], "reason": reason, "ret_ppm": ret, "rpe_ppm": info["rpe_ppm"],
                "pred_ppm": info["pred_ppm"], "deltas": info["deltas"], "whash": weights_hash(w),
                "da_ppm": c.da_ppm, "friction_ppm": c.friction_ppm, "episode": ep["id"] if ep else None,
                "source": mem.own_source(c.id), "label": "REALIZED_SHADOW"}
        par = self.cands.get(c.parent_id) if c.parent_id else None
        ent = pend.get("entry") or {}
        body.update({
            # evidence (circuits3): immutable identity, paper entry/exit, net P&L after modelled costs, weight deltas
            "ghash": c.ghash, "parent_hash": par.ghash if par else None, "cand_kind": c.kind,
            "decision_seq": pend.get("decision_seq"), "decision_obs": pend.get("decision_obs"),
            "entry": ent, "exit": {"obs": self.obs_id, "t": self.t, "quote_micro": fill.get("quote_micro"),
                                   "price": fill.get("price"), "fee": fill.get("fee"), "gas": fill.get("gas")},
            "net_pnl_micro": closed["pnl"], "cost_micro": closed["cost"], "net_of": "fee+gas (modelled, both sides)",
            "w_before": {k: w_before[k] for k in sorted(w) if w_before.get(k) != w[k]},
            "w_after": {k: w[k] for k in sorted(w) if w_before.get(k) != w[k]},
            "whash_before": weights_hash(w_before), "updates": c.updates,
            "memory_insert": {"id": ep["id"], "key": ep["key"], "ret_ppm": ep["ret_ppm"]} if ep else None})
        seq, fresh = self._rec("learning", c.id, token, body)
        c.last_learn_seq = seq
        self._event(seq, fresh, 0, c.id, "learning", "dopamine", token, [closed["entry_obs"]], body)
        self._emit("circuit_learning", dict(body, candidate=c.id, token=token, shadow=True))
        if self.cs:
            self.cs.weights_put(c.id, c.ghash, w, c.updates, self.obs_id)
        self.gen_closed += 1
        self._evaluate_promotion(promote=False)

    def _cf_closed(self, c, token, closed, reason):
        pend_cf = c.cf_pending.pop(token, None) or {}
        ret = self._ret(closed)
        c.cf.add(ret)
        if c.frozen:
            self.r_opps += 1                 # a counterfactual is a priced outcome of an evaluated opportunity
        body = {"entry_obs": closed["entry_obs"], "ret_ppm": ret, "reason": reason, "label": "COUNTERFACTUAL",
                "ghash": c.ghash, "cand_kind": c.kind, "decision_seq": pend_cf.get("decision_seq"),
                "counts_as_trade": False, "changes_weights": False}
        seq, fresh = self._rec("counterfactual", c.id, token, body)
        self._event(seq, fresh, 0, c.id, "learning", "dopamine", token, [closed["entry_obs"]], body)

    # ------------------------------------------------------------------ sensory path (no inference needed)
    def sense_due(self, obs, trades):
        """Cheap pre-check (no signal computation) so the hook only builds signals for tokens that will be examined."""
        if self.disabled or obs.get("kind") != "trade":
            return False
        tok = obs["token"]
        return not (tok in self.grad or trades < SENS_MIN_TRADES or not self.reserves.get(tok)
                    or trades < self.sens_last.get(tok, -SENS_EVERY_TRADES) + SENS_EVERY_TRADES
                    or self.sens_n.get(tok, 0) >= SENS_MAX_PER_TOKEN)

    def sense(self, obs, sig, tax=None):
        """SENSORY INDEPENDENCE. Called after on_obs for every observation, with the deterministic signals the engine
        computes for that token (signals_for: flow, curve, momentum, provenance, token fees; no LLM, no network).
        Every eligible token (trade, not graduated, quoted, >= SENS_MIN_TRADES trades, re-examined every
        SENS_EVERY_TRADES trades, at most SENS_MAX_PER_TOKEN times) goes through thalamus -> routing -> amygdala ->
        sensory proposal -> competition for each alive candidate, whether or not the ensemble was queried. The attention
        circuit may emit an inference REQUEST (read-only queue); nothing here calls a provider."""
        if self.disabled or obs.get("kind") != "trade" or not sig:
            return
        tok = obs["token"]
        trades = sig.get("trades") or 0
        if tok in self.grad or trades < SENS_MIN_TRADES or not self.reserves.get(tok):
            return
        if trades < self.sens_last.get(tok, -SENS_EVERY_TRADES) + SENS_EVERY_TRADES:
            return
        if self.sens_n.get(tok, 0) >= SENS_MAX_PER_TOKEN:
            return
        self.sens_last[tok] = trades
        self.sens_n[tok] = self.sens_n.get(tok, 0) + 1
        self.sensory_decisions += 1
        rec = {"token": tok, "ts": self.t, "obs_id": self.obs_id, "apply_obs": self.obs_id, "sig": sig,
               "votes": {}, "cost_by": {}, "thr": 55, "tax_bps": tax if tax is not None else self.tax.get(tok),
               "ens": {}, "queried": False}
        self._dispatch(rec, sensory=True)

    # ------------------------------------------------------------------ specialist votes
    def on_votes(self, rec):
        """rec: recorded vote record (see hook.capture). Votes are consumed ONLY when they exist and validate; a
        missing/invalid vote set is NOT a negative opinion: the circuit decides on sensory evidence alone
        (reason 'sensory_only', inference 'missing')."""
        if self.disabled:
            return
        self.t = max(self.t, _int(rec.get("ts")))
        self.decisions += 1
        self._dispatch(rec, sensory=False)

    def _dispatch(self, rec, sensory):
        tok = rec["token"]
        votes = {r: (rec["votes"].get(r) if ens.valid_vote(r, (rec.get("votes") or {}).get(r)) else None)
                 for r in SPECIALISTS}
        sig = rec["sig"]
        dec_obs = _int(rec.get("obs_id"))
        apply_obs = _int(rec.get("apply_obs"), self.obs_id)
        cost_by = {r: _int((rec.get("cost_by") or {}).get(r)) for r in SPECIALISTS}
        vec = mem.vectorize(sig)
        regime = eng.regime_of(sig)
        if not sensory:
            self._baseline(rec, tok, vec, dec_obs, apply_obs, sum(cost_by.values()), regime)
        tax = rec.get("tax_bps")
        first = True
        for c in self.alive():
            if tok in c.book.positions or tok in c.book.attempted:
                if not sensory:
                    c.late_votes += 1            # this candidate already acted on sensory evidence for this token
                continue
            retr = self.mem.retrieve(vec, apply_obs, self.t, c.genome["mem_k"], cand=c.id,
                                     base_w_ppm=c.genome["mem_base_w_ppm"])
            if first:
                self.last_mem[tok] = {"obs": dec_obs, "t": self.t, "memory": retr}
                self.last_mem.move_to_end(tok)
                while len(self.last_mem) > 500:
                    self.last_mem.popitem(last=False)
                first = False
            self._decide(c, rec, votes, sig, tax, retr, vec, dec_obs, apply_obs, cost_by, regime, sensory)

    def _baseline(self, rec, tok, vec, dec_obs, apply_obs, cost, regime="any"):
        self.ens_decisions += 1
        self.ens_cost += cost
        e = rec.get("ens") or {}
        if e.get("action") != "enter" or tok in self.replica.attempted:
            return
        res, size = self.reserves.get(tok), _int(e.get("size_micro"))
        if not res or size < self.risk.min_order_micro or risk_gate(self.replica, tok, size, *res, self.reserves):
            return
        fill = self.replica.buy(tok, self.sym.get(tok, ""), size, res[0], res[1], self.t, self.block, dec_obs)
        if fill:
            self.ens_pending[tok] = {"vec": vec, "regime": regime}

    def _decide(self, c, rec, votes, sig, tax, retr, vec, dec_obs, apply_obs, cost_by, regime="any", sensory=False):
        tok = rec["token"]
        ctx = {"sig": sig, "votes": votes, "tax_bps": tax, "mem": retr, "friction_ppm": c.friction_ppm,
               "da_ppm": c.da_ppm, "prev_act": c.act, "vote_thr": _int(rec.get("thr"), 55), "t": self.t,
               "refs": [dec_obs], "queried": not sensory}
        out = eng.evaluate(c.genome, c.weights, ctx)
        if self.trace is not None and c.id == FROZEN_ID:
            legacy_mem = self.mem.retrieve(vec, apply_obs, self.t, MEMORY_K)       # the v1 single-pool retrieval
            self.trace.append({"ctx": copy.deepcopy(ctx), "genome": c.genome, "weights": dict(c.weights),
                               "legacy_mem": legacy_mem, "sensory": sensory, "obs": dec_obs, "token": tok,
                               "ens": (rec.get("ens") or {}).get("action"), "v2": {"action": out["action"],
                                                                                    "reason": out["reason"]}})
        action, reason = out["action"], out["reason"]
        inference = out["inference"]
        off_regime = c.genome["regime"] != "any" and c.genome["regime"] != regime
        if off_regime:
            action, reason = "abstain", "off_regime"
            c.off_regime += 1
        size = 0
        res = self.reserves.get(tok)
        quote = None                      # execution evidence: only for decisions that reached the execution stage
        gate_v = []
        if action == "enter":
            if not res:
                action, reason = "abstain", "no_quote"
                quote = {"ok": False}
            else:
                caps = c.book.caps(tok, res[0], res[1], self.reserves)
                bind = min(sorted(caps), key=lambda k: caps[k])        # the binding sizing limit (name, deterministic)
                size = caps[bind] * out["size_pct"] // 100
                quote = {"ok": True, "vq": res[0], "vt": res[1], "binding_cap": bind, "size_micro": size,
                         "min_order_micro": self.risk.min_order_micro}
                if size < self.risk.min_order_micro:
                    action, reason = "abstain", ("position_cap" if bind in ("per_token", "gross") else "below_min_size")
                else:
                    gate_v = risk_gate(c.book, tok, size, res[0], res[1], self.reserves)
                    if gate_v:
                        action, reason = "abstain", "risk_gate"
        fill = None
        if action == "enter":
            fill = c.book.buy(tok, self.sym.get(tok, ""), size, res[0], res[1], self.t, self.block, dec_obs)
            if not fill:
                action, reason = "abstain", "no_fill"
        c.decisions += 1
        c.inference[inference] = c.inference.get(inference, 0) + 1
        c.cost_micro += sum(cost_by[r] for r in out["consulted"]) if inference == "present" else 0
        c.last_t = self.t
        c.act = out["act"]
        cf = False
        if action == "enter":
            c.entered += 1
            c.pending[tok] = {"contribs": out["contribs"], "margin": out["go_ppm"] - out["nogo_ppm"], "vec": vec,
                              "fee": fill["fee"], "decision_obs": dec_obs, "regime": regime,
                              "entry": {"obs": self.obs_id, "t": self.t, "size_micro": size, "price": fill["price"],
                                        "fee": fill["fee"], "gas": fill["gas"], "quote": quote}}
        else:
            c.abstained += 1
            if reason in ("risk_veto", "threat_veto", "acc_conflict"):
                c.vetoed += 1
            if (res and not off_regime and tok not in c.cf_book.attempted and tok not in self.grad):
                csize = max(self.risk.min_order_micro, 1_000)
                if c.cf_book.buy(tok, self.sym.get(tok, ""), csize, res[0], res[1], self.t, self.block, dec_obs):
                    c.cf_pending[tok] = {"decision_obs": dec_obs, "decision_seq": None}
                    cf = True
        req = out["request"]
        queued = False
        if req and self.cs is not None and action != "enter":
            queued = self.cs.request_put(tok, c.id, dec_obs, self.t, req["attention_ppm"], req["specialists"])
        msgs = [m for m in out["messages"] if validate_message(m)]
        body = {"obs": dec_obs, "apply_obs": apply_obs, "ghash": c.ghash, "whash": weights_hash(c.weights),
                "inputs": sha(canon({"sig": sig, "votes": votes, "tax": tax, "mem": retr["refs"]})),
                "action": action, "reason": reason, "size_micro": size, "go": out["go_ppm"], "nogo": out["nogo_ppm"],
                "threat": out["threat_ppm"], "spread": out["spread_ppm"], "combined": out["combined_ppm"],
                "iters": out["iters"], "converged": out["converged"], "gate": out["gate"],
                "mem_n": retr["n"], "mem_own": retr.get("n_own", 0), "mem_base": retr.get("n_base", 0),
                "mem_ret": retr["mean_ret_ppm"], "ens": (rec.get("ens") or {}).get("action"),
                "cf_opened": cf, "msgs": sha(canon(msgs)), "inference": inference, "source": out["source"],
                "sens": out["sens_ppm"], "plan": out["plan_ppm"], "attn": out["attention_ppm"], "regime": regime,
                "request": bool(req), "acc": out["act"].get("acc", 0), "acts": dict(out["act"]),
                "stage": stage_of(action, reason), "quote": quote, "gate_violations": list(gate_v),
                "cand_kind": c.kind, "parent_hash": (self.cands[c.parent_id].ghash if c.parent_id else None),
                "sig_hash": sha(canon(sig)), "updates": c.updates, "last_learn_seq": c.last_learn_seq,
                "own_ep_ids": [e["id"] for e in retr["episodes"] if e.get("role") == "own"],
                "w_deltas": len(c.weight_deltas()), "label": "REAL_SHADOW_DECISION"}
        seq, fresh = self._rec("decision", c.id, tok, body)
        if action == "enter":
            c.pending[tok]["decision_seq"] = seq
        if cf:
            c.cf_pending[tok]["decision_seq"] = seq
        for i, m in enumerate(msgs):
            self._event(seq, fresh, i, c.id, KIND_MAP.get(m["kind"], "message"), m["src"], tok, m["evidence_refs"],
                        {"dst": m["dst"], "kind": m["kind"], "strength_ppm": m["strength_ppm"], "sign": m["sign"],
                         **(m.get("detail") or {})})
        if req:
            self._event(seq, fresh, 99, c.id, "inference_request", "thalamus", tok, [dec_obs],
                        {"specialists": req["specialists"], "attention_ppm": req["attention_ppm"], "queued": queued})
            if fresh:
                self._emit("inference_request", {"candidate": c.id, "token": tok, "specialists": req["specialists"],
                                                 "attention_ppm": req["attention_ppm"], "read_only": True})
        if retr["n"]:
            self._event(seq, fresh, 100, c.id, "memory", "hippocampus", tok, retr["refs"],
                        {"n": retr["n"], "mean_ret_ppm": retr["mean_ret_ppm"], "episodes": retr["episodes"]})
        self._event(seq, fresh, 101, c.id, "decision", "basal_ganglia_go", tok, [dec_obs],
                    {"action": action, "reason": reason, "go_ppm": out["go_ppm"], "nogo_ppm": out["nogo_ppm"],
                     "size_micro": size, "candidate": c.id, "inference": inference})
        self._emit("circuit_decision", {"candidate": c.id, "token": tok, "action": action, "reason": reason,
                                        "go_ppm": out["go_ppm"], "nogo_ppm": out["nogo_ppm"], "shadow": True,
                                        "inference": inference,
                                        "ensemble_action": (rec.get("ens") or {}).get("action")})
        if self.cs:
            self.cs.set_state("cand:" + c.id, self._cand_state(c))
            if seq % 50 == 0:
                self.cs.prune_events()

    def _cand_state(self, c):
        return {"act": c.act, "da_ppm": c.da_ppm, "friction_ppm": c.friction_ppm, "decisions": c.decisions,
                "entered": c.entered, "abstained": c.abstained, "cost_micro": c.cost_micro, "updates": c.updates,
                "last_t": c.last_t, "status": c.status, "inference": dict(c.inference)}

    # ------------------------------------------------------------------ evolution / promotion
    def _maybe_generation(self):
        """PERFORMANCE generation: needs `gen_trades` closed real shadow trades. The only kind that can promote."""
        if self.gen_closed >= self.gen_trades:
            self._generation()

    # ------------------------------------------------------------------ research generations (circuits3)
    def _count_eligible(self):
        self.r_obs += 1
        self.r_block_obs += 1
        if self.r_block_obs >= self.research["research_eval_block"]:
            self.r_block_obs = 0
            self.r_evalgens += 1

    def _maybe_research(self):
        """RESEARCH generation: does NOT depend on closed trades. Fires when eligible observations, valid evaluated
        opportunities (the frozen control's priced outcomes, counterfactuals included) and elapsed evaluation
        generations since the last research generation all reach their thresholds. Never promotes."""
        r = self.research
        if (r["research_enabled"] and self.r_obs >= r["research_obs_per_gen"] and self.r_opps >= r["research_min_opps"]
                and self.r_evalgens >= r["research_min_gens"]):
            self._research_generation()

    def _gen_record(self, kind, body):
        body = dict(body, gen_kind=kind, c0_hash=self.c0_hash, population=[c.id for c in self.alive()])
        seq, fresh = self._rec("generation", None, None, body)
        self.gen_log.append(dict(body, seq=seq))
        if len(self.gen_log) > 200:
            del self.gen_log[:50]
        return seq

    @staticmethod
    def has_improvement_evidence(c, c0):
        """Protects a challenger from retirement. Deliberately conservative and NOT a performance claim: >= 5 real
        shadow closes with a strictly positive mean that also exceeds the control's mean on the same window."""
        if c.stat.n < 5 or c.stat.s1 <= 0:
            return False
        base = c0.stat_since(c.born_obs, c.genome["regime"]) if c0 is not None else None
        bm = (base.s1 // base.n) if base is not None and base.n else 0
        return c.stat.s1 // c.stat.n > max(0, bm)

    def _retirable(self):
        """Deterministic rule: the OLDEST challenger (born earliest, then lowest numeric id) that has had at least
        `research_retire_min_opps` evaluated opportunities (real closes + counterfactual closes), is not the leader
        and shows no improvement evidence. No unsupported performance ranking is used."""
        c0 = self.cands.get(FROZEN_ID)
        need = self.research["research_retire_min_opps"]
        ok = [c for c in self.challengers() if c.status == "shadow" and c.evaluated_opps() >= need
              and not self.has_improvement_evidence(c, c0)]
        return min(ok, key=lambda c: (c.born_obs, int(c.id[1:]))) if ok else None

    def _diverse(self, child_g, mut, ignore=()):
        """No two alive challengers (or the control) may share a genome hash or the same research mutation
        kind+param within tolerance; a genome ever born (alive or retired) is never re-spawned."""
        h = genome_hash(child_g)
        if any(x.ghash == h for x in self.cands.values()):
            return False
        for x in self.challengers():
            if x.id not in ignore and too_similar(x.mutation, mut):
                return False
        return True

    def _research_generation(self):
        """One bounded research step: spawn <= 1 challenger from the frozen control's genome (never altering c0),
        retiring the deterministic-rule victim when the population cap is reached. Fully deterministic: the mutation
        seed is derived from (seed, research generation number, parent genome hash, attempt)."""
        self.rgen += 1
        counters = {"obs": self.r_obs, "opps": self.r_opps, "evalgens": self.r_evalgens}
        self.r_obs = self.r_opps = self.r_evalgens = self.r_block_obs = 0
        r = self.research
        parent = self.cands[FROZEN_ID]
        body = {"rgen": self.rgen, "counters": counters, "parent": parent.id, "parent_hash": parent.ghash,
                "child": None, "retired": None, "skipped": None, "promotes": False}
        if self.r_born >= r["research_max_born"]:
            body["skipped"] = "max_born"
        else:
            retire = None
            if len(self.challengers()) >= r["research_pop"]:
                retire = self._retirable()
                if retire is None:
                    body["skipped"] = "population_full_none_retirable"
            if not body["skipped"]:
                child = mut = None
                for attempt in range(12):
                    key = "%s:research:%d:%s:%d" % (self.seed, self.rgen, parent.ghash, attempt)
                    try:
                        g, m = research_mutate(parent.genome, key)       # parent genome = the control's genome, untouched
                    except ValueError:
                        continue
                    if self._diverse(g, m, ignore=(retire.id,) if retire else ()):
                        child, mut = g, dict(m, rgen=self.rgen, attempt=attempt)
                        break
                if child is None:
                    body["skipped"] = "no_diverse_proposal"
                else:
                    if retire is not None:
                        self._set_status(retire, "retired", "retired:cap:oldest_with>=%d_opps:no_improvement_evidence"
                                         % r["research_retire_min_opps"])
                        body["retired"] = retire.id
                    c = self._spawn(child, parent.id, "research_mutation", mut, kind="research")
                    self.r_born += 1
                    body["child"], body["ghash"], body["mutation"] = c.id, c.ghash, mut
                    seq, fresh = self._rec("evolution", c.id, None, {"child": c.id, "parent": parent.id, "gen": self.rgen,
                                                                  "mutation": mut, "ghash": c.ghash,
                                                                  "gen_kind": "research"})
                    self._event(seq, fresh, 0, c.id, "evolution", "evolution", None, [], {"kind": "research", "child": c.id,
                                                                                     "mutation": mut})
                    self._emit("circuit_learning", {"child": c.id, "parent": parent.id, "gen": self.rgen, "mutation": mut,
                                                    "ghash": c.ghash, "shadow": True, "kind": "evolution",
                                                    "gen_kind": "research"})
        if body["skipped"]:
            self.skip_log[body["skipped"]] = self.skip_log.get(body["skipped"], 0) + 1
        self._gen_record("research", body)
        if self.cs:
            for i in self.order:
                c = self.cands[i]
                self.cs.lineage_put(c.id, c.parent_id, c.born_gen, c.mutation, c.status, c.reason, c.genome, c.ghash,
                                    self._lmeta(c))
        self._evaluate_promotion(promote=False)           # a research generation can never set 'leading'

    def ens_stat_since(self, born_obs, regime="any"):
        s = evo.Stat()
        for entry_obs, pnl, cost, rg in self.ens_out:
            if entry_obs >= born_obs and (regime == "any" or rg == regime):
                s.add(pnl, cost)
        return s

    def n_tested(self):
        """Candidates compared against the baselines so far (the frozen baseline itself is not a test)."""
        return max(1, sum(1 for i in self.order if not self.cands[i].frozen))

    def _check(self, c):
        """promotion_check on the candidate's own regime window against the ensemble replica AND the frozen c0."""
        rg = c.genome["regime"]
        ens_s = self.ens_stat_since(c.born_obs, rg)
        base = self.cands[FROZEN_ID].stat_since(c.born_obs, rg) if FROZEN_ID in self.cands else None
        return promotion_check(c, ens_s, self.crit, self.t_crit, base_stat=base, n_tested=self.n_tested())

    def _generation(self):
        self.gen += 1
        self.gen_closed = 0
        if self.cs:                                   # refresh the lineage evidence (fitness, learned-weight deltas)
            for i in self.order:
                c = self.cands[i]
                self.cs.lineage_put(c.id, c.parent_id, c.born_gen, c.mutation, c.status, c.reason, c.genome, c.ghash,
                                    self._lmeta(c))
        for c in self.alive():
            if c.status == "shadow" and not c.frozen and c.stat.n >= self.crit["reject_closed"]:
                ok, fails, _ = self._check(c)
                if not ok:
                    self._set_status(c, "rejected", "criteria_not_met:" + ",".join(fails))
        alive = self.alive()
        spawned = None
        if (len(alive) < self.crit["max_alive"] and self.gen % self.crit["evolve_every"] == 0
                and len(self.challengers()) < self.research["research_pop"]):
            parent = max(alive, key=lambda c: (c.stat.s1 // c.stat.n if c.stat.n else -PPM, c.id == "c0", c.id)) \
                if alive else self.cands["c0"]
            if self.leading and self.cands[self.leading].status == "leading":
                parent = self.cands[self.leading]
            base = with_weights(parent.genome, parent.weights)
            child_g, mut = mutate(base, "%s:%d:%s" % (self.seed, self.gen, parent.id), self.prompt_refs)
            c = self._spawn(child_g, parent.id, "mutation", mut, kind="performance")
            spawned = c.id
            body = {"child": c.id, "parent": parent.id, "gen": self.gen, "mutation": mut, "ghash": c.ghash,
                    "gen_kind": "performance"}
            seq, fresh = self._rec("evolution", c.id, None, body)
            self._event(seq, fresh, 0, c.id, "evolution", "evolution", None, [], body)
            self._emit("circuit_learning", dict(body, shadow=True, kind="evolution"))
        self._gen_record("performance", {"gen": self.gen, "closed_trades": self.gen_trades, "child": spawned})
        self._evaluate_promotion(promote=True)        # ONLY performance generations may set the leading marker

    def _set_status(self, c, status, reason):
        if c.frozen and status != "shadow":
            return                                  # the frozen control is never rejected, retired or promoted
        if c.status == status and c.reason == reason:
            return
        if status == "retired":
            c.retired_reason = reason
        c.status, c.reason = status, reason
        if self.cs:
            self.cs.lineage_put(c.id, c.parent_id, c.born_gen, c.mutation, status, reason, c.genome, c.ghash,
                                self._lmeta(c))

    def _evaluate_promotion(self, promote=True):
        """promote=True is only passed by performance generations (and direct callers). promote=False refreshes the
        statistics and may DEMOTE a leader that stopped passing, but never sets a new leader."""
        passing = []
        for c in self.alive():
            ok, fails, tm = self._check(c)
            c.t_milli = tm
            c.fails = fails
            if ok and not c.frozen and c.stat.s1 > 0:          # never promote a losing or frozen candidate
                passing.append((-tm, c.id))
        new = sorted(passing)[0][1] if passing else None
        if not promote:                             # never CREATE or change a leader here; only drop one that stopped passing
            new = self.leading if self.leading in [i for _, i in passing] else None
        if new == self.leading:
            return
        old = self.leading
        if old and self.cands[old].status == "leading":
            self._set_status(self.cands[old], "shadow", "criteria_lapsed" if new is None else "superseded")
        if new:
            self._set_status(self.cands[new], "leading", "criteria_met")
        self.leading = new
        c = self.cands[new] if new else None
        body = {"leading": new, "previous": old, "t_milli": c.t_milli if c else None,
                "closed": c.stat.n if c else 0, "shadow_only": True}
        seq, fresh = self._rec("promotion", new, None, body)
        self._event(seq, fresh, 0, new or "-", "evolution", "evolution", None, [], dict(body, kind="promotion"))
        self._emit("circuit_promotion", dict(body, label="SHADOW_ONLY"))
        if self.cs:
            self.cs.set_state("leading", body)

    def persisted_state_matches(self):
        """True when circuit_weights and circuit_memory in the store equal the live in-memory state (restart check)."""
        if self.cs is None:
            return True
        w = self.cs.load_weights()
        if any(w.get(i, {}).get("weights") != self.cands[i].weights or w[i]["updates"] != self.cands[i].updates
               for i in self.order if i in w) or any(i not in w for i in self.order):
            return False
        return [(e["id"], e["key"], e["source"], e["ret_ppm"]) for e in self.cs.load_memory()] == \
            [(e["id"], e["key"], e["source"], e["ret_ppm"]) for e in self.mem.eps]

    # ------------------------------------------------------------------ views
    def chain_view(self):
        return {"head": self.chain.head, "length": self.chain.n}

    def circuit_hash(self):
        return self.chain.head
