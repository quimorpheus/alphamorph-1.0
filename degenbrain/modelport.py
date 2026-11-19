"""Model port: the single seam between the exported engine (degenbrain/brain.py) and the hosted-model path
(R3 overlay file; not part of the private source).

In the private source, brain.py imports three private modules: the model->live bridge (worker threads, live
eligibility), the hosted-inference HTTP client, and the full configuration module (network endpoints, provider and chain
settings). None of them is published. brain.py's import lines now point here instead, and this module supplies the
NULL implementation of exactly the names brain.py uses:

  check_label, LABELS, ProviderDisabled   verbatim excerpt of the private configuration module (provenance labels and
                                          the deterministic-provider exception; no endpoints, keys or limits)
  strict_json                             verbatim excerpt of the private inference client (strict JSON parser used to
                                          re-apply recorded control rows; pure, no I/O)
  UNPINNED                                verbatim constant of the private inference client
  bridge                                  NULL bridge: never trades, never starts a thread, never touches the network

How the model path stays inert. brain.Engine's hosted-model competition runs only when an adapter object is passed as
`Engine(..., inference=<adapter>)`. The default is `inference=None` (NULL_MODEL_PORT): then there are no model books,
no worker is created, `_model_process` returns at its first line, `model_apply_ready` applies nothing, a recorded
'model_apply' control row is parsed and dropped as stale, and no generation consults the bridge. The null bridge below
is therefore never reached in the public tree; if any code path did reach `bridge.ModelWorker`, it raises
ModelPathDisabled instead of starting a worker. The adapter contract (attributes `policies`, `config`, `enabled`,
`intel_config`, `store`, method `status()`) is documented in ModelPort; no implementation of it is published.
Standard library only.
"""
import json

# >>> verbatim excerpt: private degenbrain/config.py lines 12-13 (LABELS)
LABELS = ("NETWORK_OBSERVATION", "PAPER_FILL", "DETERMINISTIC_POLICY", "MODEL_INFERENCE", "REPLAY",
          "SYNTHETIC_TEST", "OFFLINE_FIXTURE")
# <<< end of verbatim excerpt


# >>> verbatim excerpt: private degenbrain/config.py lines 26-33 (ProviderDisabled, check_label)
class ProviderDisabled(Exception):
    pass


def check_label(label):
    if label not in LABELS:
        raise ValueError("unknown provenance label %r" % (label,))
    return label
# <<< end of verbatim excerpt


# >>> verbatim excerpt: private degenbrain/inference.py lines 113-122 (strict_json)
def strict_json(raw):
    def pairs(items):
        obj = {}
        for k, v in items:
            if k in obj:
                raise ValueError("duplicate_key")
            obj[k] = v
        return obj
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite")))
# <<< end of verbatim excerpt


UNPINNED = ("auto", "none")      # verbatim value of the private constant (provider routing left to the platform)

NULL_MODEL_PORT = None           # brain.Engine(..., inference=NULL_MODEL_PORT): the hosted-model path is inert


class ModelPathDisabled(RuntimeError):
    """Raised if anything tries to start the hosted-model worker in the public tree."""


class ModelPort:
    """Documentation of the adapter contract brain.Engine expects for `inference=` (NOT implemented here).

    policies       list of {"id", "model", "provider", "retired"?} paper policies, one model book each
    config         dict: min_trades, max_retries, max_concurrency, model_live_max_* (read by brain.Engine)
    enabled        bool; False => no job is ever submitted
    intel_config   dict; {"enabled": True} makes brain.Engine import a private module (not published)
    store          object with get_meta(key, default) (live-path cost breach flag)
    status()       dict for Engine.state()['inference']['status']

    The public tree publishes no implementation: use `inference=None` (NULL_MODEL_PORT)."""


class NullBridge:
    """Null replacement of the private model->live bridge module (only the names brain.py calls).
    Pure: no threads, no queue, no clock, no network, no live hook."""
    NS = "m:"                    # same namespace prefix as the private module

    @staticmethod
    def ns(policy_id):
        return NullBridge.NS + policy_id

    @staticmethod
    def live_token_ok(token):
        return False             # nothing is ever live-eligible

    @staticmethod
    def live_eligible(engine):
        return []

    @staticmethod
    def champion_of_models(engine):
        return None

    @staticmethod
    def ModelWorker(*a, **kw):   # noqa: N802 (same name as the private class it replaces)
        raise ModelPathDisabled("the hosted-model worker is not part of the public tree (use inference=None)")


bridge = NullBridge()
