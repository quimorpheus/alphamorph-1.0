"""Shared test fixtures (moved verbatim from tests/test_lab_evaluate.py so that no test module imports another test module)."""
from degenbrain.lab.data import Obs


E18 = 10 ** 18


VQ0, VT0 = 1680000000000000000, 10 ** 27


class StreamBuilder:
    def __init__(self):
        self.ev = []

    def created(self, tok, ts, fee=100, tax=200):
        self.ev.append((ts, tok, "created", {"creator": "0xc", "feeBps": fee, "creatorTaxBps": tax,
                                             "graduationThreshold": 42 * 10 ** 17, "vQuote": VQ0, "vToken": VT0}))

    def trades(self, tok, ts0, n, step_s, eth=0.05, buy=True, start=(VQ0, VT0)):
        vq, vt = start
        for k in range(n):
            a = int(eth * E18)
            if buy:
                t = a * vt // (vq + a)
                vq, vt = vq + a, vt - t
            else:
                t = a * vt // vq
                g = t * vq // (vt + t)
                vq, vt = vq - g, vt + t
            self.ev.append((ts0 + k * step_s, tok, "trade", {"trader": "0x%d" % (k % 7), "isBuy": buy, "quoteAmt": a,
                                                            "vQuote": vq, "vToken": vt}))
        return vq, vt

    def raw(self, tok, ts, kind, p):
        self.ev.append((ts, tok, kind, p))

    def build(self):
        ev = sorted(enumerate(self.ev), key=lambda x: (x[1][0], x[0]))
        return [Obs(i + 1, int(e[0] / 0.105), e[0], e[2], e[1], e[3]) for i, (_, e) in enumerate(ev)]


def rising_stream():
    sb = StreamBuilder()
    sb.created("A", 1000)
    sb.trades("A", 1001, 60, 2)            # steady buying 1001..1119: price rises
    return sb.build()
