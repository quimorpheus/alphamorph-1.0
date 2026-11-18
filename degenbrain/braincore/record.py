"""Pass-through recorder of circuits.engine.evaluate (R2 overlay file; diagnostics only).

While an EvalRecorder is active, every call the circuit layer makes to circuits.engine.evaluate is forwarded
UNCHANGED to the authentic function and the call's inputs (genome hash, a copy of the learned weights, a deep copy of
the decision context) are appended to `calls`. Outputs are not stored: evaluate() is pure, so the trace tool re-runs it
on the recorded inputs and checks that the re-run reproduces the decision stored in the hash chain.

The runtime calls evaluate exactly once per 'decision' chain record (CircuitLayer._decide), so the n-th call belongs to
the n-th decision record; build_traces() verifies that pairing (same genome hash, same action/reason/go/nogo).
Recording does not change any decision or hash (tests/test_braincore_trace.py runs with and without it)."""
import copy

from ..circuits import engine as _engine
from ..circuits.model import genome_hash


class EvalRecorder:
    def __init__(self):
        self.calls = []
        self.genomes = {}                 # genome hash -> genome (genomes are immutable per candidate)
        self._orig = None

    def __enter__(self):
        if self._orig is not None:
            raise RuntimeError("recorder already active")
        orig = self._orig = _engine.evaluate
        calls, genomes = self.calls, self.genomes

        def evaluate(genome, weights, ctx, legacy=False, relax=()):
            out = orig(genome, weights, ctx, legacy, relax)
            h = genome_hash(genome)
            if h not in genomes:
                genomes[h] = copy.deepcopy(genome)
            calls.append({"ghash": h, "weights": dict(weights), "ctx": copy.deepcopy(ctx), "legacy": legacy,
                          "relax": tuple(relax)})
            return out
        _engine.evaluate = evaluate
        return self

    def __exit__(self, *exc):
        _engine.evaluate = self._orig
        self._orig = None
        return False
