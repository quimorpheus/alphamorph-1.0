"""Synthetic observation streams for lab self-validation (never mixed with real data; label SYNTHETIC).

world='planted': a fraction of tokens is 'hot' (buyers dominate the first pump_frac of the token's life with buy
probability p_hot, then the token is dumped with buy probability p_dump), the rest is 'cold' (sellers dominate). Price moves come only from the simulated constant-product trades, so the point-in-time
buy share of recent trades (buy_pct, buy_flow_*) truly predicts forward returns, by more than the round-trip cost.
Always-enter loses at every horizon (most tokens are cold; long holds ride the dump). world='losing': every token trades with buy probability p_flat (<= 0.5),
iid, so no point-in-time feature predicts returns and fees make every rule lose -- EXCEPT that sells are capped by the
inventory bought so far, which reflects the price at the launch level (an upward drift for very young tokens that a
search can find under realistic fills). world='null': as 'losing', but the creator buys `seed_buy_eth` at launch so
the traded inventory never runs out within the token's life: a symmetric iid walk (p_flat <= 0.5) with no reflection,
i.e. a true null in which every rule loses the fees."""
import random

from .data import Obs

E18 = 10 ** 18
VQ0, VT0 = 1680000000000000000, 10 ** 27
THRESHOLD = 42 * 10 ** 17
BLOCK_S = 0.105


def make_world(world="planted", n_tokens=240, span_s=2 * 86400, seed=1, life_s=360, mean_gap_s=3.0, hot_frac=0.15,
               p_hot=0.85, p_cold=0.25, p_flat=0.47, p_dump=0.15, pump_frac=0.6, trade_eth=0.03, fee_bps=100, tax_bps=200, dup=False,
               seed_buy_eth=1.5):
    rng = random.Random("%s:%d" % (world, seed))
    traders = ["0x%040x" % (0xA000 + j) for j in range(60)]
    creators = ["0x%040x" % (0xC000 + j) for j in range(25)]
    ev = []
    hot = {}
    for n in range(n_tokens):
        tok = "0x%040x" % (0x7000000 + n)
        t = rng.uniform(0, span_s - life_s)
        if world == "planted":
            is_hot = rng.random() < hot_frac
            pb = p_hot if is_hot else p_cold
        else:
            is_hot, pb = False, p_flat
        hot[tok] = is_hot
        ev.append((t, 0, tok, "created", {"creator": rng.choice(creators), "feeBps": fee_bps, "creatorTaxBps": tax_bps,
                                           "graduationThreshold": THRESHOLD, "vQuote": VQ0, "vToken": VT0}))
        vq, vt = VQ0, VT0
        held = 0
        tt = t + 0.5
        seq = 1
        rate = fee_bps + tax_bps
        if world == "null":                     # creator inventory: sells never hit the reflecting floor
            amt = int(seed_buy_eth * E18)
            fee = amt * rate // 10000
            net = amt - fee
            tokens = net * vt // (vq + net)
            vq, vt = vq + net, vt - tokens
            held += tokens
            ev.append((t + 0.2, seq, tok, "trade", {"trader": rng.choice(creators), "isBuy": True, "quoteAmt": net,
                                                    "tokens": tokens, "fee": fee, "vQuote": vq, "vToken": vt}))
            seq += 1
        while tt < t + life_s:
            pnow = p_dump if (is_hot and tt - t > pump_frac * life_s) else pb
            buy = rng.random() < pnow or held <= 0
            amt = int(trade_eth * E18 * rng.uniform(0.3, 1.7))
            tr = rng.choice(traders)
            if buy:
                fee = amt * rate // 10000
                net = amt - fee
                tokens = net * vt // (vq + net)
                vq, vt = vq + net, vt - tokens
                held += tokens
                p = {"trader": tr, "isBuy": True, "quoteAmt": net, "tokens": tokens, "fee": fee, "vQuote": vq, "vToken": vt}
            else:
                tokens = min(held, amt * vt // vq)
                gross = tokens * vq // (vt + tokens)
                fee = gross * rate // 10000
                vq, vt = vq - gross, vt + tokens
                held -= tokens
                p = {"trader": tr, "isBuy": False, "quoteAmt": gross, "tokens": tokens, "fee": fee, "vQuote": vq,
                     "vToken": vt}
            ev.append((tt, seq, tok, "trade", p))
            seq += 1
            if dup:
                ev.append((tt, seq, tok, "trade", dict(p)))
                seq += 1
            if vq - VQ0 >= THRESHOLD:
                ev.append((tt + 0.2, seq, tok, "graduated", {"pair": "0x" + "0" * 40}))
                break
            tt += rng.expovariate(1.0 / mean_gap_s)
    ev.sort(key=lambda e: (e[0], e[2], e[1]))
    out = []
    for i, (t, _, tok, kind, p) in enumerate(ev):
        out.append(Obs(i + 1, int(t / BLOCK_S), int(t) + 1_700_000_000, kind, tok, p))
    return out, hot
