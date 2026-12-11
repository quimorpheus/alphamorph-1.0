"""Circuit model: node catalogue, edges, structured messages, genome and version hash.

Pure data + integer arithmetic. Every quantity is an int in ppm (1_000_000 = 1.0) so replays are bit-identical.
Nothing here imports execution, wallet, treasury or any signing code (see tests/test_circuits.py)."""
import re

from ..store import canon, sha

VERSION = 3                      # code/schema version of the circuit layer; bump on any behavioural change
PPM = 1_000_000
WMAX = PPM                       # edge weight magnitude clip
MAX_ITERS = 4                    # hard cap on settle iterations
MAX_EDGES = 24
MIN_ALLOC_PPM = 50_000           # a specialist with a smaller allocation is NOT consulted (and not paid for)
SNIPE_BLOCKS = 5

NODES = ("thalamus", "prefrontal", "hippocampus", "amygdala", "basal_ganglia_go", "basal_ganglia_nogo", "acc",
         "cerebellum", "dopamine")
GO, NOGO = "basal_ganglia_go", "basal_ganglia_nogo"
SPECIALISTS = ("awareness", "timing", "risk")
CHANNELS = ("curve", "flow", "momentum", "provenance", "votes")
EXTERNAL = SPECIALISTS + ("market", "out", "engine", "evolution")
KINDS = ("attention", "vote", "plan", "memory", "threat", "conflict", "cost", "veto", "decision", "learning",
         "evolution", "drive", "request", "sensory")
INFERENCE = ("present", "missing", "not_requested")      # per-decision record: were specialist votes used?
REGIMES = ("any", "hot_up", "hot_down", "cold_up", "cold_down")   # coarse deterministic market state tags
HOT_TRADES_PER_100B = 8          # trade velocity at/above this is "hot" (signals.trades_per_100b)

# Closed vocabulary of decision stages: WHY a decision abstained (or entered). Used by the evidence records and the
# abstention-distribution diagnostics so thresholds, vetoes, execution constraints are never lumped together.
STAGES = ("enter", "threshold", "veto", "regime", "execution")
VETO_REASONS = ("risk_veto", "threat_veto", "acc_conflict")
THRESHOLD_REASONS = ("nogo", "no_plan", "no_attention")
EXECUTION_REASONS = ("no_quote", "below_min_size", "position_cap", "risk_gate", "no_fill")


def stage_of(action, reason):
    """Stage of a recorded (action, reason). 'sensory_only:<x>' is classified by <x>. Unknown reasons => 'threshold'"""
    if action == "enter":
        return "enter"
    r = (reason or "").split(":")[-1] if (reason or "").startswith("sensory_only:") else (reason or "")
    return ("veto" if r in VETO_REASONS else "execution" if r in EXECUTION_REASONS else
            "regime" if r == "off_regime" else "threshold")

CIRCUITS = {
    "thalamus": ("Thalamus", "Attention gate: top-k salience routing of evidence channels", "thalamus"),
    "prefrontal": ("Prefrontal", "Planner: consumes the three specialist votes as structured messages", "prefrontal"),
    "hippocampus": ("Hippocampus", "Episodic memory: nearest-neighbour recall of past closed outcomes", "hippocampus"),
    "amygdala": ("Amygdala", "Threat: provenance, whale/sniper share, tax, snipe window, curve nearly full",
                 "amygdala"),
    GO: ("Basal ganglia (Go)", "Go drive of the go/no-go competition", "basal_ganglia"),
    NOGO: ("Basal ganglia (No-Go)", "No-Go drive with mutual inhibition and feedback", "basal_ganglia"),
    "acc": ("ACC", "Conflict/error monitor: specialist spread and prediction error, can force abstain", "acc"),
    "cerebellum": ("Cerebellum", "Execution calibration: predicts fee/slippage friction from paper fills",
                   "cerebellum"),
    "dopamine": ("Dopamine", "Reward prediction error: realised paper return minus predicted", "dopamine"),
}

# (src, dst, weight_ppm, sign, per-iteration edge decay ppm)
DEFAULT_EDGES = (
    ("prefrontal", GO, 600_000, 1, 100_000),
    ("hippocampus", GO, 350_000, 1, 100_000),
    ("thalamus", GO, 150_000, 1, 100_000),
    ("amygdala", NOGO, 700_000, 1, 100_000),
    ("amygdala", GO, 300_000, -1, 100_000),
    ("acc", NOGO, 400_000, 1, 100_000),
    ("acc", GO, 300_000, -1, 100_000),
    ("cerebellum", GO, 250_000, -1, 100_000),
    (GO, NOGO, 300_000, -1, 100_000),            # mutual inhibition (competition)
    (NOGO, GO, 300_000, -1, 100_000),
    (GO, GO, 200_000, 1, 200_000),               # recurrent self-excitation
    (GO, "prefrontal", 100_000, 1, 200_000),     # recurrent feedback
    (NOGO, "amygdala", 150_000, 1, 200_000),     # recurrent feedback
    ("dopamine", "acc", 200_000, 1, 100_000),
)
CORE_EDGES = frozenset(["prefrontal>%s" % GO, "amygdala>%s" % NOGO, "%s>%s" % (GO, NOGO), "%s>%s" % (NOGO, GO)])

_REF_RE = re.compile(r"^[A-Za-z0-9_.:\-]{1,64}$")


def mulppm(a, b):
    """a*b/PPM truncated toward zero (symmetric for negatives, deterministic)."""
    p = a * b
    return p // PPM if p >= 0 else -((-p) // PPM)


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def ekey(src, dst):
    return "%s>%s" % (src, dst)


def default_genome():
    return {
        "v": VERSION,
        "edges": [{"src": s, "dst": d, "w": w, "sign": sg, "decay": dc} for s, d, w, sg, dc in sorted(DEFAULT_EDGES)],
        "top_k": 4, "iters": MAX_ITERS, "leak_ppm": 500_000, "carry_ppm": 250_000,
        "alloc": {"awareness": 333_334, "timing": 333_333, "risk": 333_333},
        "enter_ppm": 550_000, "go_margin_ppm": 40_000, "go_floor_ppm": 80_000, "veto_ppm": 800_000,
        "acc_abstain_ppm": 850_000, "nogo_bias_ppm": 100_000, "lr_ppm": 100_000, "decay_ppm": 20_000,
        "default_size_pct": 50, "prompt_ref": None,
        # v2: sensory independence, memory retrieval, regime specialisation
        "attn_request_ppm": 200_000, "req_floor_ppm": 120_000, "sens_enter_ppm": 450_000, "sens_blend_ppm": 300_000,
        "mem_k": 5, "mem_base_w_ppm": 250_000, "regime": "any",
    }


GENOME_BOUNDS = {"top_k": (2, 5), "iters": (1, MAX_ITERS), "leak_ppm": (100_000, 900_000),
                 "carry_ppm": (0, 800_000), "enter_ppm": (400_000, 800_000), "go_margin_ppm": (0, 300_000),
                 "go_floor_ppm": (0, 500_000), "veto_ppm": (500_000, PPM), "acc_abstain_ppm": (500_000, PPM),
                 "nogo_bias_ppm": (0, 500_000), "lr_ppm": (0, 500_000), "decay_ppm": (0, 200_000),
                 "default_size_pct": (1, 100), "attn_request_ppm": (100_000, 900_000),
                 "req_floor_ppm": (0, 800_000), "sens_enter_ppm": (300_000, 800_000), "sens_blend_ppm": (0, 700_000),
                 "mem_k": (1, 8), "mem_base_w_ppm": (0, 500_000)}


def validate_genome(g):
    """Strict bounds check (also the validator for any externally proposed candidate). Raises ValueError."""
    if not isinstance(g, dict) or g.get("v") != VERSION:
        raise ValueError("genome version")
    base = default_genome()
    if set(g) != set(base):
        raise ValueError("genome keys")
    for k, (lo, hi) in GENOME_BOUNDS.items():
        if type(g[k]) is not int or not lo <= g[k] <= hi:
            raise ValueError("genome %s out of bounds" % k)
    if g["regime"] not in REGIMES:
        raise ValueError("regime")
    al = g["alloc"]
    if not isinstance(al, dict) or set(al) != set(SPECIALISTS) or any(type(v) is not int or v < 0 for v in al.values()):
        raise ValueError("alloc")
    if sum(al.values()) != PPM or al["risk"] < MIN_ALLOC_PPM:
        raise ValueError("alloc sum / risk specialist must stay consulted")
    if g["prompt_ref"] is not None and (not isinstance(g["prompt_ref"], str) or not _REF_RE.match(g["prompt_ref"])):
        raise ValueError("prompt_ref")
    es = g["edges"]
    if not isinstance(es, list) or not 1 <= len(es) <= MAX_EDGES:
        raise ValueError("edge count")
    seen = set()
    for e in es:
        if not isinstance(e, dict) or set(e) != {"src", "dst", "w", "sign", "decay"}:
            raise ValueError("edge shape")
        if e["src"] not in NODES or e["dst"] not in NODES or e["dst"] == "dopamine":
            raise ValueError("edge endpoints")
        if type(e["w"]) is not int or not 0 <= e["w"] <= WMAX or e["sign"] not in (1, -1):
            raise ValueError("edge weight")
        if type(e["decay"]) is not int or not 0 <= e["decay"] <= PPM:
            raise ValueError("edge decay")
        k = ekey(e["src"], e["dst"])
        if k in seen:
            raise ValueError("duplicate edge")
        seen.add(k)
    if not CORE_EDGES <= seen:
        raise ValueError("core edge removed")
    if [ekey(e["src"], e["dst"]) for e in es] != sorted(ekey(e["src"], e["dst"]) for e in es):
        raise ValueError("edges must be sorted")
    return True


def genome_hash(g):
    """Circuit version hash: code version + canonical genome. Carried by every stored record."""
    return sha(canon({"code": VERSION, "genome": g}))[:16]


def weights_of(g):
    return {ekey(e["src"], e["dst"]): e["w"] for e in g["edges"]}


def weights_hash(w):
    return sha(canon(w))[:16]


# ------------------------------------------------------------------ messages
def make_message(src, dst, t, evidence_refs, strength_ppm, sign, kind, **detail):
    m = {"v": VERSION, "src": src, "dst": dst, "t": int(t), "evidence_refs": list(evidence_refs),
         "strength_ppm": int(strength_ppm), "sign": sign, "kind": kind}
    if detail:
        m["detail"] = detail
    return m


def validate_message(m):
    """Structured-message contract: no free text, bounded ints, closed vocabularies."""
    base = {"v", "src", "dst", "t", "evidence_refs", "strength_ppm", "sign", "kind"}
    if not isinstance(m, dict) or not base <= set(m) <= base | {"detail"}:
        return False
    if m["v"] != VERSION or m["kind"] not in KINDS or m["sign"] not in ("+", "-"):
        return False
    if not (isinstance(m["src"], str) and (m["src"] in NODES or m["src"] in EXTERNAL)):
        return False
    if not isinstance(m["dst"], str) or not _REF_RE.match(m["dst"].replace(">", "_")):
        return False
    if type(m["t"]) is not int or type(m["strength_ppm"]) is not int or not 0 <= m["strength_ppm"] <= PPM:
        return False
    refs = m["evidence_refs"]
    return isinstance(refs, list) and len(refs) <= 8 and all(type(r) is int and r >= 0 for r in refs)
