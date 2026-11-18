"""Synthetic observation feeds for the brain core (R2 overlay file; not part of the private source).

Every observation is labelled SYNTHETIC_TEST, recorded=False, source='synthetic'. Addresses are 'a11ce'-prefixed
zero-padded counters (tokens 0xa11ce0...07100000+i, traders 0xa11ce0...a000+j, sniper addresses ...b000+j, creators
...c000+j), the synthetic-address convention of the E1 fixture; no real address, block number, transaction or host
name appears anywhere.

* `SyntheticFeed` is a verbatim excerpt of release-a-rc2 degenbrain/brain.py lines 1070-1113 (the generator the
  private test-suite uses; byte-identical, checked by tests/test_braincore_provenance.py). It is kept so the
  acceptance check can be run on exactly the private tests' input.
* `make_world(world, seed)` is new: a seeded, deterministic world with interleaved token lifetimes, named traders and
  creators, so that every signal family the circuits read (flow, momentum, curve, provenance, sniper/whale share) can
  fire. world='planted' contains three planted token types:
      hot   buyers dominate (buy probability 0.80 for the first 70% of the token's life, then 0.40): price trends up;
      cold  sellers dominate (buy probability 0.30): price bleeds;
      rug   a sniper address and the creator buy inside the first 5 blocks, a short pump follows (buy probability
            0.70 for 9 trades), then a dump (0.10); rug creators come from a small pool of repeat launchers.
  Ordinary trades start at least 6 blocks after creation (outside the snipe window) and move the price by about
  0.25-3% each.
  world='null' has one token type only (buy probability 0.50, the same quote-size distribution for buys and sells,
  random traders and creators, no snipers): no observable feature predicts the forward return, and the 2% per-side
  fee makes every entry lose on average. The hidden type of every token is returned separately (`truth`) and is never
  part of an observation. Each 'created' payload carries the per-token fee (feeBps + creatorTaxBps; default 100 + 100,
  E6 uses 25 + 0 for its main arms), which the walk-forward evaluator applies to that token.
Pure function of (world, seed, sizes); no clock, no network."""
import random

E18 = 10 ** 18
VQ0, VT0 = 40 * E18, 10 ** 27            # initial virtual curve (same as SyntheticFeed)
THRESHOLD = 10 * E18                     # graduation when realRaised (vQuote - VQ0) reaches this
B0, T0 = 1_000_000, 1_700_000_000        # synthetic block / timestamp origins (1 block per second)
LABEL = "SYNTHETIC_TEST"
WORLDS = ("planted", "null")
TYPES = ("hot", "cold", "rug", "flat")



def synthetic_address(n):
    """'0xa11ce' + 35 hex digits of the counter n: 40 hex digits, recognisably synthetic."""
    return "0xa11ce%035x" % n


TRADERS = [synthetic_address(0xA000 + j) for j in range(60)]
SNIPERS = [synthetic_address(0xB000 + j) for j in range(4)]
CREATORS = [synthetic_address(0xC000 + j) for j in range(30)]
RUG_CREATORS = CREATORS[:4]              # repeat launchers (planted world only)


# >>> verbatim excerpt: release-a-rc2 degenbrain/brain.py lines 1070-1113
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
# <<< end of verbatim excerpt


def _token_name(i):
    return synthetic_address(0x7100000 + i)


def _buy(vq, vt, amt):
    out = vt - -(-vq * vt // (vq + amt))            # same constant-product arithmetic as SyntheticFeed
    return vq + amt, vt - out, out


def _sell_for(vq, vt, amt):
    """Sell the token quantity that takes `amt` quote out of the curve (constant product, rounded up)."""
    amt = min(amt, vq // 4)
    tk = -(-vq * vt // (vq - amt)) - vt
    return vq - amt, vt + tk, tk, amt


def _token_events(rng, world, i, t0, fee_bps=100, tax_bps=100):
    """-> (type, [(ts, seq, kind, token, payload)]) for one token. All randomness comes from `rng`."""
    tok = _token_name(i)
    if world == "planted":
        u = rng.random()
        typ = "hot" if u < 0.30 else "rug" if u < 0.50 else "cold"
    else:
        typ = "flat"
    creator = rng.choice(RUG_CREATORS) if typ == "rug" else rng.choice(CREATORS[4:] if world == "planted" else CREATORS)
    ev = [(t0, 0, "created", tok, {"symbol": "SYN%d" % i, "name": "synthetic %d" % i, "creator": creator,
                                    "feeBps": fee_bps, "creatorTaxBps": tax_bps, "graduationThreshold": THRESHOLD,
                                    "vQuote": VQ0, "vToken": VT0})]
    vq, vt = VQ0, VT0
    n = rng.randint(25, 45)
    gap = {"hot": 4, "cold": 9, "rug": 5, "flat": 6}[typ]          # mean seconds between trades
    t = t0
    seq = 1
    for k in range(n):
        if typ == "rug" and k < 3:
            t += 1                                   # inside the 5-block snipe window
            trader = creator if k == 1 else SNIPERS[rng.randrange(len(SNIPERS))]
            buy, amt = True, rng.randint(150, 300) * E18 // 100
        else:
            t += rng.randint(1, 2 * gap - 1) + (6 if k == 0 else 0)    # integer gaps only (no float RNG)
            if typ == "hot":
                pb = 0.80 if k < 0.7 * n else 0.40
            elif typ == "cold":
                pb = 0.30
            elif typ == "rug":
                pb = 0.70 if k < 9 else 0.10
            else:
                pb = 0.50
            buy = rng.random() < pb
            amt = rng.randint(5, 60) * E18 // 100
            trader = TRADERS[rng.randrange(len(TRADERS))]
        if buy:
            vq, vt, tk = _buy(vq, vt, amt)
            net = amt
        else:
            vq, vt, tk, net = _sell_for(vq, vt, amt)
        ev.append((t, seq, "trade", tok, {"isBuy": buy, "quoteAmt": net, "tokens": tk, "fee": net * 2 // 100,
                                          "vQuote": vq, "vToken": vt, "trader": trader}))
        seq += 1
        if vq - VQ0 >= THRESHOLD:
            ev.append((t, seq, "graduated", tok, {}))
            break
    return typ, ev


def make_world(world="planted", seed=1, n_tokens=240, launch_gap_s=(15, 45), fee_bps=100, tax_bps=100):
    """-> (observations, truth). observations: list of dicts ordered by (ts, token, seq) with ids 1..N.
    truth: {token: hidden type} (never inside an observation)."""
    if world not in WORLDS:
        raise ValueError("world must be one of %s" % (WORLDS,))
    rng = random.Random("braincore:%s:%d" % (world, seed))
    allev, truth = [], {}
    t0 = T0
    for i in range(n_tokens):
        t0 += rng.randint(*launch_gap_s)
        typ, ev = _token_events(rng, world, i, t0, fee_bps, tax_bps)
        truth[_token_name(i)] = typ
        allev.extend((ts, i, seq, kind, tok, p) for ts, seq, kind, tok, p in ev)
    allev.sort(key=lambda e: (e[0], e[1], e[2]))
    out = []
    for n, (ts, i, seq, kind, tok, p) in enumerate(allev, 1):
        out.append({"id": n, "block": B0 + (ts - T0), "log_index": seq, "kind": kind, "token": tok, "ts": ts,
                    "label": LABEL, "recorded": False, "source": "synthetic", "tx": None, "block_hash": None,
                    "payload": p})
    return out, truth
