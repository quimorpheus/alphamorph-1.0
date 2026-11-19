"""Brain: deterministic baseline tournament plus optional competing model paper books.
The baseline hashes depend only on observations/controls/config. Hosted decisions are
persisted separately and replayed without network; never mixed into baseline statistics."""
import random
from collections import deque

from . import evolution as evo
from . import epoch as EP
from .modelport import ProviderDisabled, check_label
from .modelport import bridge
from .modelport import UNPINNED
from . import signals
from . import quality as Q
from .signals import signals_for, region_ok
from .paper import Book, depth_micro, risk_gate, WEI_MICRO
from .store import Ledger, canon, sha

REGIONS = ["awareness", "timing", "risk"]            # the original brain: always active
NEW_REGIONS = ["flow", "curve", "provenance"]         # born in this order, each only after the previous one
ALL_REGIONS = REGIONS + NEW_REGIONS
REGION_NAME = {"awareness": "Awareness (token selection)", "timing": "Timing (patience & discipline)",
               "risk": "Risk (appetite & conviction)", "flow": "Flow (who is trading, how fast)",
               "curve": "Curve (graduation progress & price shape)", "provenance": "Provenance (creator & first buyers)"}
RANGES = {
    "awareness": {"min_trades": (1, 20), "min_buy_pct": (0, 100), "max_age_blocks": (100, 20000)},
    "timing": {"delay_blocks": (0, 200), "take_profit_bps": (500, 10000), "stop_bps": (300, 5000), "max_hold_blocks": (50, 5000)},
    "risk": {"size_pct": (10, 100), "conviction_min": (0, 100)},
    # New regions: the top of each "max_*" range and the bottom of each "min_*" range is the NEUTRAL (pass-everything) value.
    "flow": {"min_unique_traders": (0, 20), "max_whale_bps": (1000, 10000), "min_velocity": (0, 30),
             "max_sniper_bps": (500, 10000)},
    "curve": {"grad_min_bps": (0, 5000), "grad_max_bps": (3000, 10000), "max_impact_bps": (100, 10000),
              "max_drawdown_bps": (500, 10000), "min_chg_bps": (-10000, 2000)},
    "provenance": {"min_creator_win_bps": (0, 5000), "max_prior_launches": (0, 100),
                   "max_creator_self_buy_bps": (0, 10000), "max_first_conc_bps": (2000, 10000)},
}
SEEDS = {
    "awareness": [("aw-fresh", {"min_trades": 1, "min_buy_pct": 0, "max_age_blocks": 2000}),
                  ("aw-momentum", {"min_trades": 4, "min_buy_pct": 60, "max_age_blocks": 20000}),
                  ("aw-crowd", {"min_trades": 8, "min_buy_pct": 40, "max_age_blocks": 20000})],
    "timing": [("ti-scalp", {"delay_blocks": 0, "take_profit_bps": 600, "stop_bps": 400, "max_hold_blocks": 200}),
               ("ti-patient", {"delay_blocks": 20, "take_profit_bps": 2000, "stop_bps": 1000, "max_hold_blocks": 1500}),
               ("ti-swing", {"delay_blocks": 5, "take_profit_bps": 5000, "stop_bps": 2500, "max_hold_blocks": 4000})],
    "risk": [("ri-cautious", {"size_pct": 25, "conviction_min": 60}),
             ("ri-balanced", {"size_pct": 50, "conviction_min": 40}),
             ("ri-aggressive", {"size_pct": 100, "conviction_min": 20})],
    "flow": [("fl-open", {"min_unique_traders": 0, "max_whale_bps": 10000, "min_velocity": 0, "max_sniper_bps": 10000}),
             ("fl-crowd", {"min_unique_traders": 3, "max_whale_bps": 8000, "min_velocity": 0, "max_sniper_bps": 10000}),
             ("fl-active", {"min_unique_traders": 0, "max_whale_bps": 10000, "min_velocity": 3, "max_sniper_bps": 9000})],
    "curve": [("cu-open", {"grad_min_bps": 0, "grad_max_bps": 10000, "max_impact_bps": 10000, "max_drawdown_bps": 10000,
                           "min_chg_bps": -10000}),
              ("cu-early", {"grad_min_bps": 0, "grad_max_bps": 7500, "max_impact_bps": 10000, "max_drawdown_bps": 10000,
                            "min_chg_bps": -10000}),
              ("cu-shallow", {"grad_min_bps": 0, "grad_max_bps": 10000, "max_impact_bps": 2000, "max_drawdown_bps": 5000,
                              "min_chg_bps": -10000})],
    "provenance": [("pr-open", {"min_creator_win_bps": 0, "max_prior_launches": 100, "max_creator_self_buy_bps": 10000,
                                "max_first_conc_bps": 10000}),
                   ("pr-clean", {"min_creator_win_bps": 0, "max_prior_launches": 100, "max_creator_self_buy_bps": 3000,
                                 "max_first_conc_bps": 8000}),
                   ("pr-track", {"min_creator_win_bps": 500, "max_prior_launches": 30, "max_creator_self_buy_bps": 10000,
                                 "max_first_conc_bps": 10000})],
}
NEW_COEFF = ((1, 1, 1), (1, 2, 1), (1, 1, 2))      # per new region: index = (c0*ia + c1*it + c2*ir) mod pool
MAX_COMPOSITIONS = 60
MODEL_QUEUE = 4              # tiny bounded queue; a full queue drops the job (= hold, no state change)
SNIPE_WINDOW_S = 5          # Pons V2 snipe tax decays 99% -> 0 over 5 s after launch: no paper entry inside it
MODEL_STALE_BLOCKS = 30      # a result older than this many blocks is dropped, never applied
MODEL_RETRY_TRADES = 3       # new trades required before re-asking about the same token


def strict_loads(raw):
    from .modelport import strict_json
    return strict_json(raw)


def config_hash(region, version, params):
    return sha(canon({"region": region, "version": version, "params": params}))[:16]


def reseed_id(seed_id, epoch):
    """Id of the clean-epoch reseed of an eliminated seed: '<seed_id>-e<E>' (e.g. 'ti-scalp-e255497'). Only [a-z0-9-]: it is
    safe inside composition ids 'C:a|b|...' (split on '|') and in /api/strategy/<id> (the server does not URL-decode the
    path, so '@' or '%' would be unreachable). It cannot collide with a seed id or a mutation id '<rr>-g<n>-<hash6>'."""
    return "%s-e%d" % (seed_id, epoch)


def make_strategy(sid, region, params, generation=0, parent_id=None, status="active", version=1, seed=None, changes=None):
    return {"id": sid, "region": region, "version": version, "generation": generation, "parent_id": parent_id,
            "params": dict(params), "status": status, "config_hash": config_hash(region, version, params),
            "seed": seed, "changes": changes or {}}


class InferenceAdapter:
    """Legacy labelled baseline only. Hosted proposals use a separate hosted-model adapter (not published)."""
    def __init__(self, provider="deterministic"):
        if provider not in ("deterministic", "offline"):
            raise ProviderDisabled("provider %r is not a deterministic baseline provider" % (provider,))
        self.provider = provider

    def decide(self, fn, *a):
        return fn(*a)


class TokenState:
    __slots__ = ("token", "symbol", "name", "created_block", "first_block", "trades", "recent", "graduated",
                 "label", "recorded", "reserves", "sig", "created_ts", "last_ts")

    def __init__(self, token, block, label, recorded):
        self.token, self.symbol, self.name = token, "", ""
        self.created_block = None
        self.created_ts = None
        self.last_ts = None
        self.first_block = block
        self.trades = 0
        self.recent = deque(maxlen=10)
        self.graduated = False
        self.label, self.recorded = label, recorded
        self.reserves = None
        self.sig = signals.Track()


class Engine:
    def __init__(self, cfg, risk, store=None, mode="genuine", emit=None, inference=None):
        self.cfg, self.risk, self.store, self.mode = cfg, risk, store, mode
        self.sim_epoch = None                 # paper simulator v2 epoch (obs id), from the recorded 'papersim_version' control row
        # Data integrity (quality.py): validator v1 is ENFORCED for obs ids > quality_epoch (recorded 'quality_version' control row,
        # or set explicitly on an offline copy). None => version 0: shadow verdicts only, behaviour and hashes unchanged.
        self.quality_epoch = None
        self.quality = Q.Tracker()
        self.quarantined_n = 0
        self.quarantine_recent = deque(maxlen=200)
        self._res_bad = {}                    # token -> True when its current reserves came from a row the validator rejects
        self._entry_bad = set()               # (book id, token) entered on such reserves
        # Clean evaluation epoch (epoch.py, docs/CLEAN-EPOCH.md): E = quality_epoch. Counters of closes whose ENTRY observation
        # id > E, kept beside (never instead of) the all-history counters. Selection reads them only once the epoch is reached.
        self.epoch_reached = False
        self.clean_books = {}                 # composition id -> EP.Counter
        self.clean_model_books = {}           # policy id -> EP.Counter
        self.clean_stats = {}                 # strategy id -> evo.Stat (clean era only)
        self.pre_epoch_stats = None           # frozen display snapshot of self.stats when the epoch was reached
        self._epoch_fill0 = None              # fills_n when the epoch was reached (fills with id > it are clean-era)
        self.epoch_population = None          # strategy ids that existed when the epoch was reached ('continued' cohort)
        self.epoch_reseeds = None             # {"reseeded": [...], "skipped_composition_budget": [...]} once reached
        self.emit_cb = emit
        self.emitting = True
        self.inference = InferenceAdapter("deterministic")
        # Hosted proposals are a separate paper-only competition, never the live signing hook.
        self.model_adapter = inference
        self.model_books = {p["id"]: Book(p["id"], risk) for p in inference.policies} if inference else {}
        self.inference_history = []
        self.model_worker = None              # created lazily on first live submission (never during replay)
        self._model_pending = set()           # (policy, token) with a job queued/in flight
        self._model_attempts = {}             # (policy, token) -> applied non-enter results
        self._model_last_trades = {}
        self.model_champion = None            # 'm:<policy>' or None; set only at generation boundaries
        self.model_funded = frozenset()       # 'm:<policy>' ids live-eligible this generation (tournament FUNDED set)
        self.intel = None                     # evolution_ai.Intel when inference AND intel config are enabled
        self.model_stale_dropped = 0
        self.model_duplicate_dropped = 0
        self._ens_delivered = set()           # ensemble intents already delivered (telemetry/dup guard; in-memory)
        self._last_execution = None
        self.ens_telemetry_errors = 0
        self.ens_telemetry_last_error = None
        self.model_entry_evidence = {}
        self.ledger = Ledger(store)
        self.strategies = {}
        self.stats = {}
        self.books = {}
        self.tokens = {}
        self.reserves = {}
        self.fills = []
        self.decisions = []
        self.generations = []
        self.tournament_head = "0" * 64
        self.gen_n = 1
        self.gen_start_ts = None
        self.gen_closed = 0
        self.closed_total = 0
        self.fills_n = 0
        self.obs_n = 0
        self.last_ts = 0
        self.last_block = 0
        self.last_obs_id = 0
        self.killed = False
        self.live_hook = None          # optional LiveManager (side-channel only; the engine stays deterministic)
        self._cur_recorded = True
        self.entries_blocked = False
        self.min_trades = cfg.min_trades
        self.t_crit = cfg.t2_crit
        self.auto_unlock = True                  # replay_from_store turns this off: births come ONLY from control rows
        self.creators = signals.CreatorTable()   # derived from observations only; rebuilt identically by replay
        self.unlocked = []                       # new regions born so far (in NEW_REGIONS order)
        self.unlocked_gen = {}                   # region -> generations completed when it was born
        for region in REGIONS:
            for sid, params in SEEDS[region]:
                self._add_strategy(make_strategy(sid, region, params))
        self._rebuild_comps()
        self.label = "SYNTHETIC_TEST" if mode == "synthetic" else None
        if inference is not None and inference.enabled and inference.intel_config.get("enabled"):
            from .evolution_ai import Intel
            self.intel = Intel(self, inference)
        self.circuits_error = None
        self.circuits = None                  # circuits.hook.Shadow when DEGEN_CIRCUITS=shadow (read-only, no authority)
        try:
            from .circuits import hook as _circuit_hook
            self.circuits = _circuit_hook.attach(self)
        except Exception as e:                # a circuit problem never blocks the engine, but is never silent
            self.circuits = None
            self.circuits_error = "%s: %s" % (type(e).__name__, str(e)[:160])

    # ---------------------------------------------------------------- helpers
    def _add_strategy(self, s):
        self.strategies[s["id"]] = s
        self.stats[s["id"]] = evo.Stat()
        self.clean_stats[s["id"]] = evo.Stat()

    def _reach_epoch(self):
        """The clean evaluation epoch starts now (once): freeze the pre-epoch display snapshot. No ledger event."""
        if self.epoch_reached or self.quality_epoch is None:
            return
        self.epoch_reached = True
        self._epoch_fill0 = self.fills_n
        self.pre_epoch_stats = {sid: st.as_dict() for sid, st in sorted(self.stats.items())}
        self.epoch_population = frozenset(self.strategies)
        self._epoch_reseed()

    def _composition_budget(self, add_region=None):
        """Worst-case number of compositions the current population can produce: core grid with every region's challengers
        promoted at once (one elimination in a region promotes ALL its challengers, so actives become a + c - 1 at most)
        plus <= 2 compositions per pending challenger (covers the next mutation child too). Pure function of state."""
        regs = self.active_regions()
        act = {r: sum(1 for s in self.alive(r) if s["status"] == "active") for r in regs}
        ch = {r: sum(1 for s in self.alive(r) if s["status"] == "challenger") for r in regs}
        if add_region is not None:
            ch[add_region] += 1
        grid = 1
        for r in REGIONS:
            grid *= act[r] + max(0, ch[r] - 1)
        return grid + 2 * sum(ch.values())

    def _epoch_reseed(self):
        """Clean-epoch reseed (docs/CLEAN-EPOCH.md section 8). Runs exactly once, when the engine reaches the epoch (called only
        from _reach_epoch, which is guarded by epoch_reached): every ORIGINAL seed (SEEDS of each active region) whose status
        is 'eliminated' is reintroduced as a NEW strategy reseed_id(seed, E), status 'challenger', same seed params, parent =
        the eliminated record (kept untouched), fresh Stat/clean Stat (no evidence transferred). Order: round robin over the
        seed index, then region order (deterministic). A reseed that would let the worst-case composition count exceed
        MAX_COMPOSITIONS is skipped and listed. Each reseed is a hash-chained 'birth' ledger event (reason 'epoch_reseed')."""
        E = self.quality_epoch
        regs = self.active_regions()
        cands = []
        for k in range(max(len(SEEDS[r]) for r in regs)):
            for r in regs:
                if k < len(SEEDS[r]):
                    sid, params = SEEDS[r][k]
                    old = self.strategies.get(sid)
                    if old is not None and old["status"] == "eliminated" and reseed_id(sid, E) not in self.strategies:
                        cands.append((old, params))
        born, skipped = [], []
        for old, params in cands:
            if self._composition_budget(old["region"]) > MAX_COMPOSITIONS:
                skipped.append(old["id"])
                continue
            nid = reseed_id(old["id"], E)
            s = make_strategy(nid, old["region"], params, generation=self.gen_n, parent_id=old["id"], status="challenger",
                              version=old["version"] + 1)
            s["reseed_of"], s["reseed_epoch"] = old["id"], E
            self._add_strategy(s)
            born.append(s)
        self.epoch_reseeds = {"reseeded": [s["id"] for s in born], "skipped_composition_budget": skipped}
        if not born:
            return
        self._rebuild_comps()
        for s in born:
            self._log("birth", "DETERMINISTIC_POLICY", self.last_ts,
                      {"generation": self.gen_n, "strategy": s["id"], "parent_id": s["parent_id"], "seed": None,
                       "changes": {}, "params": s["params"], "reason": "epoch_reseed", "reseed_of": s["reseed_of"],
                       "reseed_epoch": E}, region=s["region"], strategy=s["id"])

    def sel_stats(self):
        """Strategy statistics that SELECTION uses: clean-era Stat after the epoch, the all-history Stat otherwise."""
        return self.clean_stats if EP.selection_epoch(self) is not None else self.stats

    def _clean_close(self, counters, key, closed, regions=None, tainted=False):
        """Account one close in the clean-era counters iff its ENTRY observation is after the epoch."""
        if not EP.is_clean(self.quality_epoch, closed.get("entry_obs")):
            return
        c = counters.get(key)
        if c is None:
            c = counters[key] = EP.Counter()
        c.add(closed["pnl"], closed["cost"], tainted)
        for sid in regions or ():
            self.clean_stats[sid].add(closed["pnl"], closed["cost"])

    def _event(self, typ, label, payload, **kw):
        if self.emitting and self.emit_cb:
            self.emit_cb(typ, label, payload, **kw)

    def _log(self, typ, label, ts, body, **kw):
        self.ledger.append(typ, label, ts, body)
        self._event(typ if typ in ("decision", "fill", "halt", "generation", "elimination", "birth") else "decision",
                    label, body, **kw)

    def active_regions(self):
        return REGIONS + self.unlocked

    def unlock_rule(self, region):
        c, i = self.cfg, NEW_REGIONS.index(region)
        return {"generation": getattr(c, "unlock_%s_gen" % region), "closed_trades": getattr(c, "unlock_%s_trades" % region),
                "requires": NEW_REGIONS[i - 1] if i else None}

    def _unlock_due(self):
        """Next new region whose bounded, deterministic rule is satisfied (None if none). Evaluated at generation ends."""
        if len(self.unlocked) >= len(NEW_REGIONS):
            return None
        r = NEW_REGIONS[len(self.unlocked)]
        rule = self.unlock_rule(r)
        return r if len(self.generations) >= rule["generation"] and self.closed_total >= rule["closed_trades"] else None

    def _unlock(self, region, ts):
        if region in self.unlocked:
            return
        if region != (NEW_REGIONS[len(self.unlocked)] if len(self.unlocked) < len(NEW_REGIONS) else None):
            raise ValueError("region %r cannot be unlocked now" % (region,))
        self.unlocked.append(region)
        self.unlocked_gen[region] = len(self.generations)
        for sid, params in SEEDS[region]:
            self._add_strategy(make_strategy(sid, region, params))
        self._rebuild_comps()
        body = {"region": region, "generation": len(self.generations), "trades": self.closed_total,
                "seeds": [sid for sid, _ in SEEDS[region]]}
        self.ledger.append("region_birth", "DETERMINISTIC_POLICY", self.last_ts, body)
        self._event("region_birth", "DETERMINISTIC_POLICY", body, region=region)

    def alive(self, region):
        return sorted([s for s in self.strategies.values() if s["region"] == region and s["status"] in ("active", "challenger")],
                      key=lambda s: s["id"])

    def _top(self, region, n):
        al = [s for s in self.alive(region) if s["status"] == "active"]
        st = self.sel_stats()
        al.sort(key=lambda s: (-st[s["id"]].score, s["id"]))
        return al[:n]

    def _rebuild_comps(self):
        regs = self.active_regions()
        act = {r: [s for s in self.alive(r) if s["status"] == "active"] for r in regs}
        combos = []
        # Base grid = awareness x timing x risk (27 with 3 seeds each). Each unlocked region adds ONE coordinate per grid
        # cell chosen by a fixed linear form mod |pool| (orthogonal-array style: pairwise balanced, no explosion).
        for ia, a in enumerate(act["awareness"]):
            for it, t in enumerate(act["timing"]):
                for ir, r in enumerate(act["risk"]):
                    extra = []
                    for j, nr in enumerate(self.unlocked):
                        pool = act[nr]
                        if pool:
                            c = NEW_COEFF[j]
                            extra.append(pool[(c[0] * ia + c[1] * it + c[2] * ir) % len(pool)]["id"])
                    if len(extra) == len(self.unlocked):
                        combos.append((a["id"], t["id"], r["id"]) + tuple(extra))
        for s in self.strategies.values():
            if s["status"] != "challenger" or s["region"] not in regs:
                continue
            others = [r for r in regs if r != s["region"]]
            first = [x["id"] for x in self._top(others[0], 2)]
            rest = [self._top(r, 1) for r in others[1:]]
            if not first or any(not x for x in rest):
                continue
            for x in first:
                d = {s["region"]: s["id"], others[0]: x}
                for r, top in zip(others[1:], rest):
                    d[r] = top[0]["id"]
                combos.append(tuple(d[r] for r in regs))
        assert len(combos) <= MAX_COMPOSITIONS, len(combos)
        self.comps = {}
        for c in sorted(set(combos)):
            cid = "C:" + "|".join(c)
            self.comps[cid] = {"id": cid, "strategies": dict(zip(ALL_REGIONS, c))}
            if cid not in self.books:
                self.books[cid] = Book(cid, self.risk)
                self.books[cid].sim_epoch = self.sim_epoch
        for cid, b in self.books.items():
            b.retired = cid not in self.comps

    # ---------------------------------------------------------------- control
    def control(self, action, ts, obs_id=None, arg=""):
        if action == "model_apply":
            # Recorded model result re-applied deterministically (replay) without network. Not a ledger event:
            # baseline hashes never depend on hosted inference.
            self._model_apply(strict_loads(arg), record=False)
            return
        if action == "papersim_version":
            # Recorded simulator-version epoch (papersim_version.py): buys at observation ids > epoch use paper v2. Write-once:
            # the first row wins so a replay can never move the epoch. NOT a ledger event (v1 hashes must not change).
            from . import papersim_version as psv
            if self.sim_epoch is None:
                self.sim_epoch = psv.parse_epoch(arg)
            return
        if action == Q.ACTION:
            # Recorded validator-version epoch (quality.py). Write-once, first row wins; NOT a ledger event.
            if self.quality_epoch is None:
                self.quality_epoch = Q.parse_epoch(arg)
            self._reach_epoch()               # replay order: the row sits right after observation E
            return
        if action == "region_unlock":
            # Recorded birth re-applied at the exact observation boundary it happened (replay). Idempotent.
            self._unlock(strict_loads(arg)["region"], None)
            return
        if action == "kill":
            self.killed = True
        elif action == "resume":
            self.killed = False
            for b in self.books.values():
                b.halt_dd = False
        elif action == "block_entries":
            self.entries_blocked = True
        elif action == "allow_entries":
            self.entries_blocked = False
        else:
            raise ValueError(action)
        self._log("control", "DETERMINISTIC_POLICY", ts or self.last_ts, {"action": action})

    # ---------------------------------------------------------------- per-token fees (Pons V2)
    @staticmethod
    def _fee_of(ts_):
        """Per-token total fee bps from the stored 'created' payload, or None => legacy flat risk.fee_bps."""
        return ts_.sig.fee_total

    @staticmethod
    def _in_snipe_window(ts_, ts):
        """True only for tokens with stored per-token fees (Pons V2 data) whose creation timestamp is within the
        5 s snipe-tax window. Pure function of stored timestamps; legacy data is never affected."""
        return ts_.sig.fee_total is not None and ts_.created_ts is not None and ts - ts_.created_ts <= SNIPE_WINDOW_S

    # ---------------------------------------------------------------- observation intake
    def process(self, obs):
        check_label(obs["label"])
        if self.sim_epoch is not None:
            for b in list(self.books.values()) + list(self.model_books.values()):
                b.sim_epoch = self.sim_epoch
        self.model_apply_ready()          # observation boundary, before any state mutation
        verdict = self.quality.observe(obs)          # pure validator over the token's own validated state (always runs)
        if Q.enforced(self.quality_epoch, obs.get("id")):
            self._reach_epoch()
            for b in list(self.books.values()) + list(self.model_books.values()):
                if b.quote_floor is None:
                    b.quote_floor = self.quality.phantom
            if not verdict.valid:
                self._quarantine(obs, verdict)
                return                    # never reaches reserves, signals, books, stats, champion, live hook or circuits
        self._cur_recorded = obs["recorded"]
        self.last_obs_id = obs.get("id", self.last_obs_id)
        self.obs_n += 1
        self.last_ts = max(self.last_ts, obs["ts"])
        self.last_block = max(self.last_block, obs["block"])
        if self.gen_start_ts is None:
            self.gen_start_ts = obs["ts"]
        tok = obs["token"]
        ts_ = self.tokens.get(tok)
        if ts_ is None:
            ts_ = self.tokens[tok] = TokenState(tok, obs["block"], obs["label"], obs["recorded"])
        p = obs["payload"]
        kind = obs["kind"]
        evp = {"kind": kind, "token": tok, "block": obs["block"],
               "recorded": obs["recorded"], "tx": obs.get("tx"), "symbol": ts_.symbol}
        if kind == "mark" and p.get("onchain_quote_sell"):
            evp["onchain_quote_sell"] = p["onchain_quote_sell"]   # live eth_call quoteSell audit for held size
        self._event("observation", obs["label"], evp, )
        if kind == "created":
            ts_.created_block = obs["block"]
            ts_.created_ts = obs["ts"]
            ts_.symbol, ts_.name = p.get("symbol", ""), p.get("name", "")
            self.reserves.setdefault(tok, None)
            if p.get("virtualQuote"):
                ts_.reserves = None
        elif kind in ("trade", "mark"):
            vq, vt = p["vQuote"], p["vToken"]
            self.reserves[tok] = (vq, vt)
            ts_.reserves = (vq, vt)
            self._res_bad[tok] = not verdict.valid          # shadow provenance (v0); always False when v1 is enforced
            if kind == "trade":
                ts_.last_ts = obs["ts"]
                ts_.trades += 1
                ts_.recent.append(1 if p["isBuy"] else 0)
        elif kind == "graduated":
            ts_.graduated = True
        signals.ingest(self, ts_, obs)
        # exits first (risk reducing), then risk halts, then entries
        self._exits(obs)
        for cid in sorted(self.books):
            for (what, eq) in self.books[cid].update_risk(obs["ts"], self.reserves):
                self._log("halt", "DETERMINISTIC_POLICY", obs["ts"], {"composition": cid, "reason": what, "equity_micro": eq},
                          composition=cid)
        if kind == "trade" and not ts_.graduated:
            self._entries(obs, ts_)
        self._model_process(obs, ts_)
        if self.circuits is not None:
            self.circuits.on_obs(obs)         # shadow circuits: sees the observation after every closed paper outcome
        self._maybe_generation(obs["ts"])

    def _quarantine(self, obs, verdict):
        """Enforced quarantine: count, keep a bounded recent list, persist to the additive obs_quarantine table (idempotent,
        never the ledger) and emit an event. No engine state is touched."""
        self.quarantined_n += 1
        rec = {"obs_id": obs.get("id"), "token": obs["token"], "kind": obs["kind"], "block": obs["block"],
               "reason": verdict.reason, "version": Q.QUALITY_VERSION}
        self.quarantine_recent.append(rec)
        if self.store is not None and type(obs.get("id")) is int:
            Q.persist(self.store, obs, verdict)
        self._event("quarantine", obs["label"], rec)

    def _model_record(self, record):
        record = {**record, "label": "MODEL_INFERENCE"}
        self.inference_history.append(record)
        if len(self.inference_history) > 5000:
            del self.inference_history[:1000]
        self._event("inference", "MODEL_INFERENCE", record)

    # ---------------------------------------------------------------- hosted model competition
    def _model_cfg(self, key, default):
        return self.model_adapter.config.get(key, default)

    def model_wait(self, timeout=10.0):
        """Block until the worker queue is empty and idle (tests/diagnostics only; never called by the Runner)."""
        w = self.model_worker
        return w.wait_idle(timeout) if w else True

    def model_apply_ready(self):
        """Apply finished worker results. Called at observation boundaries under the caller's (Runner) lock."""
        w = self.model_worker
        if not w:
            return 0
        n = 0
        for job, res in w.drain():
            self._model_pending.discard((job["policy"]["id"], job["token"]))
            if res is None:
                res = {"decision": {"action": "hold", "size_micro": 0, "rationale": "hold"},
                       "reason": "inference_failed", "evidence": {"provider": "hosted"}}
            intent = {"intent": "%s:%s" % (job["obs_id"], job["policy"]["id"]), "policy": job["policy"]["id"],
                      "token": job["token"], "obs_id": job["obs_id"], "block": job["block"], "ts": job["ts"],
                      "gen": job["gen"], "mode": job["mode"], "recorded": job["recorded"],
                      "data_label": job["data_label"], "result": res}
            is_ens = job["policy"]["id"] == "ens" and self.intel is not None
            if is_ens and intent["intent"] in self._ens_delivered:       # duplicate delivery: never applied twice
                self.model_duplicate_dropped += 1
                continue
            if self._model_stale(intent):
                self.model_stale_dropped += 1
                if is_ens:
                    self._ens_note(intent, applied=False, execution=None)
                continue
            if self.store is not None:
                self.store.add_control(self.last_obs_id, "model_apply", canon(intent))
            self._last_execution = None
            self._model_apply(intent, record=False)
            if is_ens:
                self._ens_note(intent, applied=True, execution=self._last_execution)
            n += 1
        return n

    def _ens_note(self, intent, applied, execution):
        """Telemetry only (degenbrain/enstelemetry.py): record the apply/stale outcome of an ENSEMBLE result. Never
        changes a decision and never raises into the trading path."""
        self._ens_delivered.add(intent["intent"])
        if len(self._ens_delivered) > 20000:
            self._ens_delivered.clear()
        try:
            from . import enstelemetry as tele
            if applied:
                oc, why = ("rejected", "risk_reject") if execution == "risk_reject" else ("applied", None)
                stale_reason = None
            else:
                oc, why, stale_reason = "stale", self._model_stale_reason(intent), self._model_stale_reason(intent)
            tele.mark_delivery(self.model_adapter.store, intent["intent"], applied, self.last_block, stale_reason,
                               execution, oc, why)
        except Exception as e:                       # noqa: BLE001  telemetry must never touch trading
            self.ens_telemetry_errors += 1
            self.ens_telemetry_last_error = "%s" % type(e).__name__

    def _model_stale_reason(self, intent):
        """Diagnostic twin of _model_stale (same predicates, same order); first matching condition."""
        b = self.model_books.get(intent["policy"])
        ts_ = self.tokens.get(intent["token"])
        tok = intent["token"]
        pol = next((p for p in self.model_adapter.policies if p["id"] == intent["policy"]), None) if self.model_adapter else None
        checks = (("no_book_or_token", b is None or ts_ is None), ("killed", self.killed),
                  ("entries_blocked", self.entries_blocked),
                  ("policy_retired", pol is not None and pol.get("retired") and self.emitting),
                  ("mode_changed", intent["mode"] != self.mode), ("generation_changed", intent["gen"] != self.gen_n),
                  ("recorded", intent["recorded"]), ("not_genuine", self.mode != "genuine"),
                  ("graduated", bool(ts_ is not None and ts_.graduated)),
                  ("window_exceeded", self.last_block - intent["block"] > MODEL_STALE_BLOCKS),
                  ("already_positioned_or_attempted", b is not None and (tok in b.positions or tok in b.attempted
                                                                           or tok in b.rejected)),
                  ("no_reserves", not self.reserves.get(tok)),
                  ("snipe_window", ts_ is not None and self._in_snipe_window(ts_, self.last_ts)))
        for name, hit in checks:
            if hit:
                return name
        return "other"

    def _model_stale(self, intent):
        b = self.model_books.get(intent["policy"])
        ts_ = self.tokens.get(intent["token"])
        tok = intent["token"]
        pol = next((p for p in self.model_adapter.policies if p["id"] == intent["policy"]), None) if self.model_adapter else None
        return bool(b is None or ts_ is None or self.killed or self.entries_blocked
                    or (pol is not None and pol.get("retired") and self.emitting)
                    or intent["mode"] != self.mode or intent["gen"] != self.gen_n
                    or intent["recorded"] or self.mode != "genuine"
                    or ts_.graduated or self.last_block - intent["block"] > MODEL_STALE_BLOCKS
                    or tok in b.positions or tok in b.attempted or tok in b.rejected
                    or not self.reserves.get(tok) or self._in_snipe_window(ts_, self.last_ts))

    def _model_apply(self, intent, record):
        if self._model_stale(intent):
            return False
        policy_id, tok = intent["policy"], intent["token"]
        b, ts_ = self.model_books[policy_id], self.tokens[tok]
        res = self.reserves[tok]
        result = intent["result"]
        if "decision" not in result:
            # Legacy stored rows (written before the intel wrapper normalised results) carry the raw adapter
            # shape {"output": {...}, "reason", "evidence"}; map deterministically so replay is stable.
            out = result.get("output")
            result = dict(result, decision=out if isinstance(out, dict) and out.get("action") else
                          {"action": "hold", "size_micro": 0, "rationale": "hold"})
        d, execution, violations, fill = result["decision"], "no_trade", [], None
        key = (policy_id, tok)
        if d["action"] == "enter" and result["reason"] == "model_decision":
            size = d["size_micro"]
            violations = risk_gate(b, tok, size, *res, self.reserves)     # existing immutable gate runs first
            if size < self.risk.min_order_micro:
                violations.append("below_min_order")
            if not violations:
                fill = b.buy(tok, ts_.symbol, size, res[0], res[1], self.last_ts, self.last_block, self.last_obs_id,
                             self._fee_of(ts_))
                if fill:
                    execution = "paper_enter"
                    self.model_entry_evidence[key] = result["evidence"]
            else:
                execution = "risk_reject"
            b.rejected.add(tok)
        else:
            n = self._model_attempts[key] = self._model_attempts.get(key, 0) + 1
            if n >= (self.model_adapter.config.get("max_retries", 2) if self.model_adapter else 2):
                b.rejected.add(tok)
        self._last_execution = execution
        if result["reason"] != "replay_missing_or_uncertain":
            self._model_record({**result, "policy": policy_id, "observation_id": intent["obs_id"], "token": tok,
                                "ts": intent["ts"], "data_label": intent["data_label"], "recorded": intent["recorded"],
                                "execution": execution, "violations": violations,
                                "fill": {**fill, "qty": str(fill["qty"]), "price": str(fill["price"])} if fill else None})
        if self.circuits is not None and policy_id == "ens":
            self.circuits.on_applied(intent, result)    # shadow circuits consume the recorded specialist votes
        if execution == "paper_enter":
            self._model_live("enter", intent, result, fill)
        return True

    def _model_live(self, action, intent, result, fill=None, reason=None):
        """Bridge: the model decision is only a proposal. Live hook gets the namespaced id; LiveManager accepts
        an enter only if it equals the model champion. Exits are paper exits mirrored for held positions only."""
        hook = self.live_hook
        if hook is None or not self.emitting or self.mode != "genuine":
            return
        if action == "exit":
            hook.on_decision("exit", bridge.ns(intent["policy"]), intent["token"], reason, self.last_ts, False)
            return
        ev = result.get("evidence") or {}
        if not bridge.live_token_ok(intent["token"]):
            return
        pol = next((p for p in self.model_adapter.policies if p["id"] == intent["policy"]), None)
        breach = bool(self.model_adapter.store.get_meta("inference_cost_breach", False))
        if (intent["recorded"] or result.get("reason") != "model_decision" or pol is None or breach
                or ev.get("actual_model") != pol["model"]
                or (pol["provider"] not in UNPINNED and ev.get("actual_provider") != pol["provider"])
                or self.killed or self.entries_blocked):
            if breach:
                self._set_model_champion(None)
            return
        hook.on_decision("enter", bridge.ns(intent["policy"]), intent["token"], "model_decision", self.last_ts, False,
                         meta={"intent": intent["intent"], "request_hash": ev.get("request_hash"),
                               "notional_micro": fill["quote_micro"],
                               "max_entries": self._model_cfg("model_live_max_entries_per_day", 2),
                               "max_notional": self._model_cfg("model_live_max_notional_micro", 50_000_000)})

    def _set_model_champion(self, c):
        if c != self.model_champion:
            self.model_champion = c
            if self.store is not None and self.emitting:
                self.store.set_meta("model_champion", c)

    def _model_process(self, obs, token_state):
        """Competing model paper portfolios; fixed exits and existing immutable risk gate.
        Entries are only ENQUEUED here (bounded single worker, drop = hold); decide() runs outside any lock and the
        result is applied at a later observation boundary. Replay never calls the network."""
        if not self.model_adapter:
            return
        pols = self.model_adapter.policies
        if self.intel is not None and self.intel.tournament:
            pols = self.intel.policy_order(pols)        # rank order = order of entry opportunities (no size boost)
        for policy in pols:
            b = self.model_books[policy["id"]]
            retired = bool(policy.get("retired"))
            for token in sorted(list(b.positions)):
                pos = b.positions[token]
                res = self.reserves.get(token)
                if not res:
                    continue
                pnl_bps = (b.mark(token, self.reserves) - pos.cost) * 10000 // pos.cost
                reason = ("graduation_unquoted" if self.tokens[token].graduated else
                          "take_profit" if pnl_bps >= 600 else "stop_loss" if pnl_bps <= -400 else
                          "max_hold" if obs["block"] - pos.entry_block >= 200 else None)
                if reason:
                    fill, closed = b.sell(token, *res)
                    if self.quality_epoch is not None:
                        self._clean_close(self.clean_model_books, policy["id"], closed)
                    if self.intel is not None:
                        self.intel.on_exit(policy["id"], token, closed, self.gen_n, obs["ts"])
                    self._model_record({"policy": policy["id"], "observation_id": obs.get("id"),
                                        "token": token, "ts": obs["ts"], "execution": "paper_exit",
                                        "reason": reason, "fill": {**fill, "qty": str(fill["qty"]),
                                        "price": str(fill["price"])}, "data_label": obs["label"],
                                        "evidence": self.model_entry_evidence[(policy["id"], token)]})
                    self._model_live("exit", {"policy": policy["id"], "token": token}, None, reason=reason)
            b.update_risk(obs["ts"], self.reserves)
            tok = token_state.token
            if (obs["kind"] != "trade" or token_state.graduated or self.killed or self.entries_blocked
                    or b.halted or tok in b.attempted or tok in b.rejected or retired):
                continue
            # Never pay for recorded/replayed/synthetic data or during recovery.
            if obs["recorded"] or self.mode != "genuine" or not self.emitting or not self.model_adapter.enabled:
                continue
            key = (policy["id"], tok)
            if key in self._model_pending or token_state.trades < self._model_cfg("min_trades", 3):
                continue
            if token_state.trades < self._model_last_trades.get(key, -MODEL_RETRY_TRADES) + MODEL_RETRY_TRADES:
                continue
            res = self.reserves.get(tok)
            if not res or self._in_snipe_window(token_state, obs["ts"]):
                continue
            if self.intel is not None and self.intel.tournament and not self.intel.cohort_admits(tok, obs["ts"]):
                continue                        # same bounded cohort of tokens for every model (cost control)
            # Explicit projection: no arbitrary payload text, user controls, or secrets.
            market = {"observation_id": obs.get("id"), "observation_hash": sha(canon(obs)),
                      "token": tok, "block": obs["block"], "timestamp": obs["ts"],
                      "source": obs["source"], "label": obs["label"], "recorded": obs["recorded"],
                      "tx": obs.get("tx"), "block_hash": obs.get("block_hash"),
                      "vQuote": str(res[0]), "vToken": str(res[1]), "trades": token_state.trades,
                      "buy_pct": sum(token_state.recent) * 100 // max(1, len(token_state.recent)),
                      "caps_micro": b.caps(tok, *res, self.reserves), "cash_micro": b.cash,
                      "risk_hash": self.risk.sha256, "min_order_micro": self.risk.min_order_micro,
                      "signals": signals_for(token_state, obs, res, self)}
            if self.model_worker is None:
                n_thr = max(1, int(self.model_adapter.config.get("max_concurrency", 1)))
                base = MODEL_QUEUE if self.intel is None else max(MODEL_QUEUE, self.intel.cfg["arena_target_max"] + 4)
                self.model_worker = bridge.ModelWorker(self.model_adapter, size=base * n_thr, threads=n_thr)
            job = {"policy": policy, "obs_id": obs.get("id") or sha(canon(obs)), "market": market, "token": tok,
                   "block": obs["block"], "ts": obs["ts"], "gen": self.gen_n, "mode": self.mode,
                   "recorded": obs["recorded"], "data_label": obs["label"]}
            if self.model_worker.submit(job):
                self._model_pending.add(key)
                self._model_last_trades[key] = token_state.trades

    # ---------------------------------------------------------------- trading
    def _qsrc(self, obs):
        if self.mode == "synthetic":
            return "curve_model_synthetic"
        return "curve_model_from_recorded" if obs["recorded"] else "onchain_reserves_live"

    def _exits(self, obs):
        for cid in sorted(self.books):
            b = self.books[cid]
            if not b.positions:
                continue
            comp = self.comps.get(cid) or self._comp_from_id(cid)
            tim = self.strategies[comp["strategies"]["timing"]]["params"]
            for token in sorted(b.positions):
                pos = b.positions[token]
                ts_ = self.tokens.get(token)
                res = self.reserves.get(token)
                reason = None
                if ts_ and ts_.graduated:
                    reason = "graduation_unquoted"
                elif res is None:
                    continue
                else:
                    val = b.mark(token, self.reserves)
                    pnl_bps = (val - pos.cost) * 10000 // pos.cost
                    if pnl_bps >= tim["take_profit_bps"]:
                        reason = "take_profit"
                    elif pnl_bps <= -tim["stop_bps"]:
                        reason = "stop_loss"
                    elif obs["block"] - pos.entry_block >= tim["max_hold_blocks"]:
                        reason = "max_hold"
                if reason and res is not None:
                    self._close(b, comp, token, res, obs, reason)

    def _comp_from_id(self, cid):
        return {"id": cid, "strategies": dict(zip(ALL_REGIONS, cid[2:].split("|")))}

    def _close(self, b, comp, token, res, obs, reason):
        taint = bool(self._res_bad.get(token) or (b.cid, token) in self._entry_bad)
        if taint:
            b.tainted += 1                    # realized P&L that rests on a quote the validator rejects (live guard input)
        self._entry_bad.discard((b.cid, token))
        fill, closed = b.sell(token, res[0], res[1])
        if self.quality_epoch is not None:
            self._clean_close(self.clean_books, b.cid, closed, comp["strategies"].values(), taint)
        self.fills_n += 1
        ts_ = self.tokens[token]
        rec = {"id": self.fills_n, "composition": b.cid, "token": token, "symbol": ts_.symbol, "side": "sell",
               "qty": str(fill["qty"]), "price": str(fill["price"]), "fee": fill["fee"], "gas": fill["gas"],
               "quote_micro": fill["quote_micro"], "pnl_micro": fill["pnl_micro"], "ts": obs["ts"], "label": "PAPER_FILL",
               "quote_source": self._qsrc(obs), "data_label": obs["label"], "recorded": obs["recorded"], "reason": reason,
               "flags": ["graduation_unquoted"] if reason == "graduation_unquoted" else []}
        if fill.get("real_reserve_cap"):          # quality v1 only (the key never exists under version 0)
            rec["flags"] = rec["flags"] + ["real_reserve_cap"]
        if "fee_bps" in fill:
            rec["fee_bps"] = fill["fee_bps"]
        if "sim_version" in fill:                # only paper v2 fills carry it; v1 records are unchanged
            rec["sim_version"] = fill["sim_version"]
        self.fills.append(rec)
        self._log("fill", "PAPER_FILL", obs["ts"], rec, composition=b.cid)
        for region in comp["strategies"]:
            self.stats[comp["strategies"][region]].add(closed["pnl"], closed["cost"])
        self.gen_closed += 1
        self.closed_total += 1
        self._decision(b.cid, comp, "exit", token, reason, obs["ts"], log=False)

    def _decision(self, cid, comp, action, token, reason, ts, log=True, extra=None):
        d = {"composition": cid, "strategies": comp["strategies"], "action": action, "token": token, "reason": reason,
             "ts": ts, "label": "DETERMINISTIC_POLICY"}
        if extra:
            d.update(extra)
        self.decisions.append(d)
        if self.live_hook is not None and self.emitting and action in ("enter", "exit"):
            self.live_hook.on_decision(action, cid, token, reason, ts, self._cur_recorded)
        if len(self.decisions) > 5000:
            del self.decisions[:1000]
        if log:
            self._log("decision", "DETERMINISTIC_POLICY", ts, d, composition=cid)

    def _entries(self, obs, ts_):
        if self.killed or self.entries_blocked:
            return
        res = self.reserves.get(ts_.token)
        if not res or self._in_snipe_window(ts_, obs["ts"]):
            return
        buy_pct = sum(ts_.recent) * 100 // max(1, len(ts_.recent))
        age_ref = ts_.created_block if ts_.created_block is not None else ts_.first_block
        sg = None
        for cid in sorted(self.comps):
            b = self.books[cid]
            comp = self.comps[cid]
            if b.retired or ts_.token in b.attempted or ts_.token in b.rejected:
                continue
            aw = self.strategies[comp["strategies"]["awareness"]]["params"]
            ti = self.strategies[comp["strategies"]["timing"]]["params"]
            ri = self.strategies[comp["strategies"]["risk"]]["params"]
            if ts_.trades < aw["min_trades"] or buy_pct < aw["min_buy_pct"] or obs["block"] - age_ref > aw["max_age_blocks"]:
                continue
            if obs["block"] - ts_.first_block < ti["delay_blocks"] or buy_pct < ri["conviction_min"]:
                continue
            if self.unlocked:
                if sg is None:
                    sg = signals_for(ts_, obs, res, self)
                if not all(region_ok(nr, self.strategies[comp["strategies"][nr]]["params"], sg) for nr in self.unlocked):
                    continue
            caps = b.caps(ts_.token, res[0], res[1], self.reserves)
            size = min(caps["per_token"], caps["gross"], caps["depth"], caps["cash"]) * ri["size_pct"] // 100
            if size < self.risk.min_order_micro:
                b.rejected.add(ts_.token)
                self._decision(cid, comp, "skip", ts_.token, "below_min_order_after_limits", obs["ts"],
                               extra={"caps": caps})
                continue
            viol = risk_gate(b, ts_.token, size, res[0], res[1], self.reserves)
            if viol:
                b.rejected.add(ts_.token)
                self._decision(cid, comp, "risk_reject", ts_.token, ",".join(viol), obs["ts"])
                continue
            fill = b.buy(ts_.token, ts_.symbol, size, res[0], res[1], obs["ts"], obs["block"], self.last_obs_id,
                         self._fee_of(ts_))
            if not fill:
                b.rejected.add(ts_.token)
                continue
            self.fills_n += 1
            rec = {"id": self.fills_n, "composition": cid, "token": ts_.token, "symbol": ts_.symbol, "side": "buy",
                   "qty": str(fill["qty"]), "price": str(fill["price"]), "fee": fill["fee"], "gas": fill["gas"],
                   "quote_micro": fill["quote_micro"], "pnl_micro": 0, "ts": obs["ts"], "label": "PAPER_FILL",
                   "quote_source": self._qsrc(obs), "data_label": obs["label"], "recorded": obs["recorded"],
                   "reason": "entry", "flags": []}
            if "fee_bps" in fill:
                rec["fee_bps"] = fill["fee_bps"]
            if "sim_version" in fill:
                rec["sim_version"] = fill["sim_version"]
            self.fills.append(rec)
            if self._res_bad.get(ts_.token):
                self._entry_bad.add((cid, ts_.token))
            self._decision(cid, comp, "enter", ts_.token, "signal", obs["ts"],
                           extra={"size_micro": size, "buy_pct": buy_pct})
            self._log("fill", "PAPER_FILL", obs["ts"], rec, composition=cid)

    # ---------------------------------------------------------------- generations
    def _maybe_generation(self, ts):
        if self.gen_closed >= self.cfg.gen_trades or (self.gen_closed > 0 and ts - self.gen_start_ts >= self.cfg.gen_seconds):
            self.run_generation(ts)

    def run_generation(self, ts):
        n = self.gen_n
        eliminated, born, details = [], [], {}
        sel = self.sel_stats()                     # clean-era Stat after the evaluation epoch (epoch.py), else all-history
        for region in self.active_regions():
            al = self.alive(region)
            if len(al) <= 3:                       # population floor: never below 3 per region
                continue
            victim, det = evo.judge_elimination(al, sel, self.min_trades, self.t_crit)
            details[region] = det
            if victim:
                eliminated.append(victim)
                self.strategies[victim]["status"] = "eliminated"
                for s in self.alive(region):
                    if s["status"] == "challenger":
                        s["status"] = "active"
                self._log("elimination", "DETERMINISTIC_POLICY", ts, {"generation": n, "strategy": victim, "region": region,
                          "evidence": det}, region=region, strategy=victim)
        if not any(s["status"] == "challenger" for s in self.strategies.values()):
            regs = self.active_regions()
            region = regs[n % len(regs)]
            al = [s for s in self.alive(region) if s["status"] == "active"]
            parent = sorted(al, key=lambda s: (-sel[s["id"]].score, s["id"]))[0]
            seed_key = "%s:%d:%s:%s" % (self.cfg.seed, n, region, parent["id"])
            params, seed, changes = evo.mutate(parent, RANGES[region], seed_key)
            sid = "%s-g%d-%s" % (region[:2], n, config_hash(region, parent["version"] + 1, params)[:6])
            child = make_strategy(sid, region, params, generation=n, parent_id=parent["id"], status="challenger",
                                  version=parent["version"] + 1, seed=seed, changes=changes)
            self._add_strategy(child)
            born.append(sid)
            self._log("birth", "DETERMINISTIC_POLICY", ts, {"generation": n, "strategy": sid, "parent_id": parent["id"],
                      "seed": seed, "changes": changes, "params": params}, region=region, strategy=sid)
        self._rebuild_comps()
        verdict = "eliminated" if eliminated else "insufficient_evidence"
        survivors = sorted(s["id"] for s in self.strategies.values() if s["status"] in ("active", "challenger"))
        rec = {"n": n, "started_ts": self.gen_start_ts, "ended_ts": ts, "eliminated": sorted(eliminated), "born": born,
               "survivors": survivors, "verdict": verdict, "details": details, "closed_trades": self.closed_total,
               "label": "SYNTHETIC_TEST" if self.mode == "synthetic" else "DETERMINISTIC_POLICY",
               "stats": {sid: st.snapshot() for sid, st in sorted(self.stats.items())}}
        if sel is not self.stats:                  # clean era only (absent => record and hash identical to legacy)
            rec["evaluation_epoch"] = self.quality_epoch
            rec["clean_stats"] = {sid: st.snapshot() for sid, st in sorted(sel.items())}
        self.tournament_head = evo.tournament_hash(self.tournament_head, rec)
        rec["tournament_hash"] = self.tournament_head
        self.generations.append(rec)
        self._log("generation", rec["label"], ts, {k: rec[k] for k in ("n", "eliminated", "born", "verdict", "tournament_hash")})
        self.gen_n += 1
        self.gen_start_ts = ts
        self.gen_closed = 0
        due = self._unlock_due() if self.auto_unlock else None
        if due:
            if self.store is not None:
                self.store.add_control(self.last_obs_id, "region_unlock", canon({"region": due}))
            self._unlock(due, None)
        if self.intel is not None and self.emitting:
            try:
                self.intel.on_generation(self, n)
            except Exception:              # evolution failure never blocks the deterministic tournament,
                import sys, traceback      # but it must never be silent either
                traceback.print_exc(file=sys.stderr)
                try:
                    self.intel._set_state(last_generation_error="%s: %s" % (sys.exc_info()[0].__name__, str(sys.exc_info()[1])[:200]))
                except Exception:
                    pass
        if self.model_adapter:
            self.model_funded = (frozenset(bridge.ns(p) for _, p in bridge.live_eligible(self))
                                 if self.intel is not None and self.intel.tournament else frozenset())
            self._set_model_champion(bridge.champion_of_models(self))
            if self.intel is not None and self.emitting:
                self.intel.note_champion(self.model_champion, self.gen_n)
        if self.live_hook is not None and self.emitting:
            self.live_hook.on_generation(self)

    # ---------------------------------------------------------------- views / hashes
    def lineage_hash(self):
        rows = [[s["id"], s["parent_id"], s["generation"], s["version"], s["seed"], s["config_hash"], s["status"],
                 s["params"]] for s in sorted(self.strategies.values(), key=lambda s: s["id"])]
        return sha(canon(rows))

    def hashes(self):
        return {"ledger_hash": self.ledger.head, "ledger_len": len(self.ledger.hashes),
                "tournament_hash": self.tournament_head, "lineage_hash": self.lineage_hash(), "generations": len(self.generations)}

    def strategy_view(self, sid):
        s = self.strategies.get(sid)
        if not s:
            return None
        anc, cur = [], s
        while cur and cur["parent_id"]:
            cur = self.strategies.get(cur["parent_id"])
            if cur:
                anc.append(cur["id"])
        kids = sorted(x["id"] for x in self.strategies.values() if x["parent_id"] == sid)
        recent = [d for d in self.decisions if d["strategies"].get(s["region"]) == sid][-30:]
        out = dict(s, stats=self.stats[sid].as_dict(), lineage={"ancestors": anc, "children": kids}, recent_decisions=recent)
        out.update(self._strategy_era(sid))
        return out

    def _strategy_era(self, sid):
        """Additive era-labelled stats of one strategy ({} without an epoch: legacy shape)."""
        if self.quality_epoch is None:
            return {}
        pre = (self.pre_epoch_stats or {}).get(sid)
        s = self.strategies[sid]
        cohort = (None if self.epoch_population is None else
                  "continued" if sid in self.epoch_population else "new_after_epoch")
        return {"evaluation_epoch": self.quality_epoch, "stats_era": "all_history", "epoch_cohort": cohort,
                "reseed_of": s.get("reseed_of"), "reseed_epoch": s.get("reseed_epoch"),
                "stats_pre_epoch": dict(pre, era=EP.ERA_PRE) if pre is not None else None,
                "stats_clean": dict(self.clean_stats[sid].as_dict(), era=EP.ERA_CLEAN),
                "selection_uses": EP.ERA_CLEAN if EP.selection_epoch(self) is not None else "all_history"}

    def equity(self, cid):
        return self.books[cid].equity(self.reserves)

    def state(self):
        regions = []
        prog = {"generation": len(self.generations), "closed_trades": self.closed_total}
        for r in ALL_REGIONS:
            ss = sorted((s for s in self.strategies.values() if s["region"] == r), key=lambda s: s["id"])
            new = r in NEW_REGIONS
            regions.append({"id": r, "name": REGION_NAME[r], "status": "active" if r in self.active_regions() else "dormant",
                            "unlock_rule": self.unlock_rule(r) if new else None,
                            "unlocked_gen": self.unlocked_gen.get(r) if new else 0, "progress": dict(prog),
                            "strategies": [dict(s, stats=self.stats[s["id"]].as_dict(), **self._strategy_era(s["id"]))
                                           for s in ss]})
        comps = []
        for cid in sorted(self.comps):
            b = self.books[cid]
            comps.append({"id": cid, "strategies": self.comps[cid]["strategies"], "equity_micro": b.equity(self.reserves),
                          "open_positions": len(b.positions), "halted": b.halted or self.killed})
            if self.quality_epoch is not None:
                comps[-1]["clean"] = self.clean_books.get(cid, EP.EMPTY).as_dict()
        return {"mode": self.mode, "generation": self.gen_n, "regions": regions,
                "brain_stage": 1 + len(self.unlocked), "brain_stage_max": 1 + len(NEW_REGIONS), "compositions": comps,
                "baseline": {"label": "DETERMINISTIC_POLICY", "inference": False},
                "papersim": __import__("degenbrain.papersim_version", fromlist=["x"]).state_fields(self.sim_epoch),
                "quality": dict(Q.state_fields(self.quality_epoch, self.quality), quarantined=self.quarantined_n,
                                recent=list(self.quarantine_recent)[-30:]),
                "evaluation": dict(EP.view(self), circuits="shadow_only_no_authority"),
                "inference": {"status": self.model_adapter.status() if self.model_adapter else
                              {"enabled": False, "reason": "disabled"}, "paper_only": True,
                              "model_champion": self.model_champion, "stale_dropped": self.model_stale_dropped,
                              "queue_dropped": self.model_worker.dropped if self.model_worker else 0,
                              "worker": self.model_worker.status() if self.model_worker else None,
                              "policies": [{"id": cid, "equity_micro": b.equity(self.reserves),
                                            "cash_micro": b.cash, "open_positions": len(b.positions),
                                            "realized_micro": b.realized, "closed_trades": b.n_closed,
                                            "halted": b.halted or self.killed,
                                            **({"clean": self.clean_model_books.get(cid, EP.EMPTY).as_dict()}
                                               if self.quality_epoch is not None else {})}
                                           for cid, b in sorted(self.model_books.items())],
                              "recent": self.inference_history[-30:]},
                "totals": {"observations": self.obs_n, "tokens": len(self.tokens),
                           "trades": sum(t.trades for t in self.tokens.values()), "paper_fills": self.fills_n,
                           "closed_trades": self.closed_total}, "hashes": self.hashes(),
                "risk": {"sha256": self.risk.sha256, "limits": {k: getattr(self.risk, k) for k in
                         ("per_token_bps", "gross_bps", "depth_order_bps", "depth_impact_bps", "daily_loss_bps",
                          "drawdown_bps", "leverage", "initial_equity_micro", "fee_bps")}}}


# ------------------------------------------------------------------ synthetic demo feed (SYNTHETIC_TEST only)
class SyntheticFeed:
    """Seeded generator of clearly-labelled SYNTHETIC_TEST observations. Tokens have a hidden drift: 'hot' tokens
    attract buy flow and trend up, 'cold' tokens bleed. Never mixed into the genuine engine/leaderboard."""

    def __init__(self, seed=7, n_tokens=400):
        self.rng = random.Random("synthetic:%s" % seed)
        self.n_tokens = n_tokens
        self.block = 1_000_000
        self.ts = 1_700_000_000
        self.seq = 0

    def __iter__(self):
        rng = self.rng
        for i in range(self.n_tokens):
            tok = "0x%040x" % (0x5900000000000000000000000000000000000000 + i)
            hot = rng.random() < 0.4
            vq, vt = 40 * 10 ** 18, 10 ** 27
            self.block += rng.randint(5, 40)
            yield self._o("created", tok, {"symbol": "SYN%d" % i, "name": "synthetic %d" % i, "virtualQuote": vq})
            for k in range(rng.randint(10, 40)):
                self.block += rng.randint(1, 15)
                p_buy = 0.72 if hot else 0.35
                if k > 4 and not hot and rng.random() < 0.3:
                    p_buy = 0.15
                buy = rng.random() < p_buy
                amt = rng.randint(10, 400) * 10 ** 16
                if buy:
                    net = amt
                    out = vt - -(-vq * vt // (vq + net))
                    vq, vt = vq + net, vt - out
                else:
                    tk = min(vt // 10, rng.randint(1, 300) * vt // 100000)
                    g = vq - -(-vq * vt // (vt + tk))
                    vq, vt = vq - g, vt + tk
                    net = g
                yield self._o("trade", tok, {"isBuy": buy, "quoteAmt": net, "tokens": 0, "fee": net * 2 // 100,
                                             "vQuote": vq, "vToken": vt})

    def _o(self, kind, tok, payload):
        self.seq += 1
        self.ts += 1
        return {"block": self.block, "log_index": self.seq, "kind": kind, "token": tok, "ts": self.ts,
                "label": "SYNTHETIC_TEST", "recorded": False, "source": "synthetic", "tx": None, "block_hash": None,
                "payload": payload}
