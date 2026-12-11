"""Reference policies for SHIFT, all using the published E11 CF2 policy interface:

    policy.reset(scenario: str, params: dict)   # params = the PUBLIC generative law (cf2.tasks.BASE_PARAMS copy)
    policy.act(obs: dict) -> "enter" | "abstain"   # obs = {"t", "votes", "sig"} exactly as published
    policy.feedback(obs: dict, reward: int)       # called ONLY after "enter", with the realised integer reward

Every policy here is published code from the AlphaMorph research repository (tag r12, commit dcc9587b); this module
only instantiates it. No policy is given an episode's change point: ``reset`` receives the published law, in which the
change point is a range (16..32), never the value used by the episode.

  always_enter            cf2.reference.AlwaysEnter                     enter every round
  always_abstain          cf2.reference.Abstain                         abstain every round (total 0)
  memory_no_detect        cf2.reference.Ablated("nodetect")             conventional memory baseline: remembers each
                                                                        recognised source's last realised outcome,
                                                                        enters unseen sources, no change detection
  reference_change_detect cf2.reference.Reference                       the published SHIFT reference: the memory
                                                                        baseline plus a fixed change-detection rule
                                                                        (flips all remembered sources on the first
                                                                        contradicted outcome; probes once the middle of
                                                                        the published change range has passed)
  alphamorph_original     cf2.agent.EngineAgent(default_agent_genome())  the three circuits shown on SHIFT
  alphamorph_tuned        cf2.agent.EngineAgent(EVO_FIXED[0])
  alphamorph_evolved      cf2.agent.EngineAgent(EVO_ARCH[0])

The two memory references know the published law (p_good, min_sep, the change range) and use the published source
identity (three signal fields; see cf2/reference.py). They are reference points, not tuned competitors and not
optima (cf2/reference.py: SHIFT's reference is "a fixed, documented change-detection rule ... not optimum").
"""
from .published import A, REF, GENOME_ORIGIN, load_genomes


class Policy:
    """Minimal base class for custom policies (same interface as the published cf2.reference.Policy)."""
    name = "policy"

    def reset(self, scenario, params):
        pass

    def act(self, obs):
        raise NotImplementedError

    def feedback(self, obs, reward):
        pass


def _circuit(pid):
    def make():
        return A.EngineAgent(load_genomes()[pid])
    return make


REFERENCE_POLICIES = {
    "always_enter": REF.AlwaysEnter,
    "always_abstain": REF.Abstain,
    "memory_no_detect": lambda: REF.Ablated("nodetect"),
    "reference_change_detect": REF.Reference,
    "alphamorph_original": _circuit("original"),
    "alphamorph_tuned": _circuit("tuned"),
    "alphamorph_evolved": _circuit("evolved"),
}

ORIGIN = {
    "always_enter": "cf2.reference.AlwaysEnter",
    "always_abstain": "cf2.reference.Abstain",
    "memory_no_detect": 'cf2.reference.Ablated("nodetect")',
    "reference_change_detect": "cf2.reference.Reference",
    "alphamorph_original": "cf2.agent.EngineAgent(%s)" % GENOME_ORIGIN["original"],
    "alphamorph_tuned": "cf2.agent.EngineAgent(%s)" % GENOME_ORIGIN["tuned"],
    "alphamorph_evolved": "cf2.agent.EngineAgent(%s)" % GENOME_ORIGIN["evolved"],
}

CIRCUITS = ("alphamorph_original", "alphamorph_tuned", "alphamorph_evolved")


def make_policy(policy_id):
    if policy_id not in REFERENCE_POLICIES:
        raise KeyError("unknown reference policy %r; known: %s" % (policy_id, ", ".join(REFERENCE_POLICIES)))
    return REFERENCE_POLICIES[policy_id]()
