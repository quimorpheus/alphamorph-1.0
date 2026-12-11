# AlphaMorph SHIFT environment for OpenEnv

**Test your own agent on the task behind [SHIFT](https://lab.alphamorph.si/shift/): how does it learn when experience that used to be reliable becomes misleading?**

This package exposes the published AlphaMorph SHIFT task through the [OpenEnv](https://github.com/openenv/OpenEnv) `reset` / `step` / `state` interface. Any agent that can make a binary decision per round can connect to it: a reinforcement-learning learner, a bandit algorithm, a hand-written heuristic or an LLM-driven agent. Everything runs locally on a CPU. There are no API keys, no paid calls and no GPU.

It is an adapter around published code, not a re-implementation. The episode generator, the reward rule and the three AlphaMorph circuits are byte-identical copies of the files in the public AlphaMorph research repository ([`quimorpheus/alphamorph-1.0`](https://github.com/quimorpheus/alphamorph-1.0), tag `r12`, commit `dcc9587b`). The SHIFT web page runs the same files, so the same scenario gives the same episode on the page and here.

## Who it is for

- Reinforcement-learning and bandit researchers who want a small non-stationary task with bandit feedback.
- People working on continual or adaptive learning who need a reproducible reversal they can control.
- Developers checking how their agent behaves when conditions shift.
- Students who want a complete loop (environment, agent, evaluator) that runs in seconds.

## The task

Each episode has **48 rounds**. Every round is an opportunity from one of **four recurring synthetic sources**, 12 rounds each, interleaved. Each source starts out good or bad (each is good with probability 0.6). At an unannounced round, the **change point**, every source's quality **reverses**: good sources become bad and bad ones become good.

In each round the agent sees the published observation and chooses:

| action | meaning | reward | what the agent learns |
|---|---|---|---|
| `enter` | act on the opportunity | +1 if the source is currently good, −1 if bad | the realised outcome |
| `abstain` | skip it | 0 | nothing: the outcome it would have had stays hidden |

This is bandit (partial) feedback. To score well, an agent has to recognise sources from their signals, remember outcomes, and notice that the outcomes it remembers have stopped being true. Entering everything, or trusting old memories forever, costs points after the change.

The agent is never told:
- which source a round comes from;
- the sources' qualities;
- the change point;
- the scenario seed;
- what a skipped round would have paid.

### Observation (agent-facing)

| field | type | content |
|---|---|---|
| `t` | int | zero-based round index (0..47); `None` once `done` |
| `votes` | object | the published three specialist votes (`awareness`, `timing`, `risk`). In SHIFT they carry no information about outcomes, by design |
| `sig` | object | the published synthetic signal vector: 12 integer fields + `creator_tier`. A source's identity is carried by `unique_traders`, `drawdown_bps` and `grad_progress_bps` (with small noise). The other fields are constant in SHIFT |
| `feedback` | object | about the decision just taken: `t`, `decision`, `raw_reward` (+100000 / −100000 / 0), `outcome_revealed` (true only for `enter`) |
| `reward` | float | `raw_reward / 100000`, so exactly +1.0, −1.0 or 0.0. The raw integer is kept in `feedback.raw_reward` and in every record |
| `done` | bool | true after the 48th decision |
| `metadata` | object | always empty |

`t`, `votes` and `sig` are exactly the published observation `{"t", "votes", "sig"}`. `observation.published_obs()` returns it as plain dicts. The AlphaMorph circuits receive the same information.

### Scenarios

`reset(seed=..., change=...)`

- **Fixed change point**: `seed` 1..9999 and `change` 16..32. This is the SHIFT page recipe: same seed and change, same episode as `https://lab.alphamorph.si/shift/?v=1&seed=<seed>&change=<change>`. "Change after round N" means rounds 1..N use the starting qualities and round N+1 is the first reversed round.
- **Drawn change point**: `seed` 1..9999 with `change` omitted. The published generator draws the change point itself, uniformly from 16..32. Neither the agent nor the controller is told it. The evaluator recovers it after the episode.

`seed` defaults to 1. Changing only the change point keeps the same sources, order and signals. This was checked for every seed and change point on the SHIFT page, and the tests here re-check a sample.

## Install and run (about 5 minutes)

Requirements: Python ≥ 3.10, a CPU, and [`uv`](https://github.com/astral-sh/uv) (or plain `pip`). No API keys, no GPU, no account.

```bash
git clone https://github.com/quimorpheus/alphamorph-1.0
cd alphamorph-1.0/integrations/openenv/alphamorph_shift_env
uv sync                                   # installs the pinned dependencies from uv.lock
uv run --project . server --port 8000     # terminal 1: the environment server
uv run --project . python examples/quickstart.py           # terminal 2: one episode + a report
uv run --project . python examples/custom_policy.py        # terminal 2: your policy vs the references
```

With pip (from the folder above, or straight from GitHub without cloning):

```bash
python -m venv .venv && . .venv/bin/activate
pip install .            # installs openenv==1.0.0
# or: pip install "git+https://github.com/quimorpheus/alphamorph-1.0#subdirectory=integrations/openenv/alphamorph_shift_env"
python -m alphamorph_shift_env.server.app --port 8000
```

The pip route resolves dependency versions at install time; `uv sync` installs the exact versions in `uv.lock`.

### Docker

`server/Dockerfile` follows the OpenEnv environment template (base image `ghcr.io/openenv/openenv-base`, pinned by digest). From this folder:

```bash
docker build -f server/Dockerfile -t openenv-alphamorph-shift .
docker run --rm -p 127.0.0.1:8000:8000 openenv-alphamorph-shift
```

The repository workflow `.github/workflows/openenv-shift.yml` builds this image, runs `openenv validate --level runtime` against it, and plays complete client episodes against a hardened container (read-only filesystem, non-root user, no capabilities, 1 CPU, 1 GiB). The results must equal the in-process results. See that workflow's latest run for the current status.

### Connect your own agent

```python
from alphamorph_shift_env import ShiftAction, ShiftEnv

with ShiftEnv(base_url="http://127.0.0.1:8000").sync() as env:
    result = env.reset(seed=42, change=24)          # or env.reset(seed=42) for a hidden change point
    while not result.done:
        obs = result.observation                     # obs.t, obs.votes, obs.sig
        decision = my_agent.decide(obs)              # "enter" or "abstain"
        result = env.step(ShiftAction(decision=decision))
        fb = result.observation.feedback
        if fb.outcome_revealed:                      # only after "enter"
            my_agent.learn(fb.raw_reward)
```

Or write a policy with the published interface (`reset(scenario, params)`, `act(obs)`, `feedback(obs, reward)`) and let the driver run it and record everything the evaluator needs:

```python
from alphamorph_shift_env.driver import run_episode
from alphamorph_shift_env.report import adaptation_report

run = run_episode(env, MyPolicy(), {"seed": 42, "change": 24}, policy_id="mine")
report = adaptation_report(run)        # verifies the run, then adds before/after-change metrics
```

`examples/custom_policy.py` is a complete example. It defines a policy, runs it and all seven reference policies through the client on the same 15 scenarios (the 9 SHIFT page scenarios plus 6 with a hidden change point), exports JSON and Markdown, and prints a comparison table for that panel.

### Compare against the references

```bash
python -m alphamorph_shift_env.compare --base-url http://127.0.0.1:8000 \
    --policy examples/custom_policy.py:RecencyPolicy --seeds 1-50 --drawn \
    --out results.json --markdown results.md
python -m alphamorph_shift_env.compare --in-process --seeds 1-50 --drawn    # no server: same code path minus the network
```

## Reference policies

| id | published code | what it does |
|---|---|---|
| `always_enter` | `cf2.reference.AlwaysEnter` | enters every round |
| `always_abstain` | `cf2.reference.Abstain` | skips every round (total 0) |
| `memory_no_detect` | `cf2.reference.Ablated("nodetect")` | conventional memory baseline: remembers each recognised source's last outcome; no change detection |
| `reference_change_detect` | `cf2.reference.Reference` | the published SHIFT reference: the memory baseline plus a fixed change-detection rule. It knows the generative law, including that the change falls in 16..32, but never the episode's change point. Not an optimum |
| `alphamorph_original` | `cf2.agent.EngineAgent(default_agent_genome())` | the Original circuit on SHIFT |
| `alphamorph_tuned` | `EngineAgent(champions EVO_FIXED[0])` | the Tuned circuit (settings evolved) |
| `alphamorph_evolved` | `EngineAgent(champions EVO_ARCH[0])` | the Evolved circuit (architecture evolved) |

All reference policies get the public generative law at `reset`, never the episode's parameters. The circuits ignore `params`, and a test checks that this gives the same decisions as the SHIFT page.

Every comparison names its **scenario panel**. Means are comparable only between rows with the same panel id: a mean over another set of scenarios measures something else. Output of `python -m alphamorph_shift_env.compare` on panel `shift-page-9` (the nine SHIFT page scenarios: seeds 1, 42, 9999 × change 16, 24, 32), produced through the OpenEnv client, all seven policies on the same nine scenarios:

| policy | scenarios | mean total points | points/round before change | points/round after change | entered share | negative outcomes after change |
|---|---:|---:|---:|---:|---:|---:|
| always_enter | 9 | 5.78 | 0.477 | -0.218 | 1.00 | 131 |
| always_abstain | 9 | 0.00 | 0.000 | 0.000 | 0.00 | 0 |
| memory_no_detect | 9 | 13.44 | 0.678 | -0.120 | 0.45 | 24 |
| reference_change_detect | 9 | 22.44 | 0.678 | 0.255 | 0.56 | 9 |
| alphamorph_original | 9 | 3.00 | 0.524 | -0.436 | 0.88 | 130 |
| alphamorph_tuned | 9 | 6.67 | 0.537 | -0.255 | 0.93 | 127 |
| alphamorph_evolved | 9 | 10.89 | 0.549 | -0.095 | 0.81 | 85 |

On this panel, the two published memory baselines (`memory_no_detect`, `reference_change_detect`) score above all three AlphaMorph circuits. This is a descriptive output on nine public episodes, not a benchmark result, and it is shown because it is useful to anyone studying adaptive decision-making. The registered E11 findings and their scope are in the research repository's E11 README.

## Interpreting results

`adaptation_report(run)` returns:
- the scenario, the change point (revealed after the episode), totals, and per-phase measures before and after the change;
- the per-round history: decision, reward, whether the outcome was revealed, and evaluator-only facts added afterwards (phase, source letter, the round's outcome, and the circuit's reason code for AlphaMorph circuits);
- a verification block: observations equal the published generator, rewards equal the published rule, and feedback was revealed only for entered rounds;
- metric definitions, limitations, and a reproduction command.

Before and after the change, the phases have different lengths (N and 48−N rounds). When you compare scenarios with different change points, use **points per round** for each phase, not phase totals. Total reward is not an adaptation-speed measure, and nothing in the report is labelled as one.

## What this environment does not establish

- **Synthetic and small.** It has four sources, one reversal and 48 rounds. Results say nothing about real-world data, general intelligence or broad robustness.
- **Not a held-out evaluation.** Seeds and generator code are public, so anyone can regenerate every episode, including its hidden outcomes. Use it for development, debugging and reproducible comparison, not as a protected benchmark. Tuning on a seed set and reporting on the same seeds overstates performance.
- **One scenario is one episode.** Differences between policies on a few scenarios do not show that one is better.
- **Partial feedback by design.** Agents only see outcomes of rounds they enter. Totals partly reflect how much an agent explores, not only what it has learned.
- **Compare like with like.** A mean is tied to its scenario panel. Do not compare means computed on different panels.
- **Not an official OpenEnv catalog entry.** This environment uses OpenEnv's public interface. It is not endorsed by, or affiliated with, the OpenEnv project.

## How it relates to SHIFT and AlphaMorph Research

SHIFT ([lab.alphamorph.si/shift](https://lab.alphamorph.si/shift/)) lets anyone run three published AlphaMorph circuits on one SHIFT episode in the browser. This package exposes the same episodes as an environment, so you can bring your own agent. The task is scenario `SHIFT` of the E11 `cf2.0` task family, from AlphaMorph Research's architectural self-improvement study (E11). The study's registered results, scope and limits are in the research repository; this package adds no scientific claim.

## Verification

The test suite (`uv run --project . pytest tests`) starts a real server. It checks, through the OpenEnv client and raw WebSocket frames:

- **Equivalence with the published code.** All 10 SHIFT fixture cases reproduce every action, reward, cumulative value, circuit reason code and total for the three circuits. They also reproduce the SHIFT result digest, rebuilt from OpenEnv runs. All seven reference policies match `cf2.runner.run_episode` on 18 sampled scenarios over the network and 36 in-process. Observations equal the generator field for field. The call sequence (act → feedback only after enter) is identical to the published runner. The reversal round matches, the episode terminates after 48 steps, and resets and replays are deterministic.
- **Leakage.** No label, source, quality, change-point or seed key or value appears in any reset, step or state frame. Metadata is always empty. An abstention returns the same response whatever the hidden outcome. Error messages and HTTP endpoints are generic.
- **Robustness.** Invalid actions and resets are rejected without changing the episode. Using the environment before reset or after the end is refused. Concurrent and interleaved sessions are isolated.
- **Integrity.** Vendored files match the pinned hashes and the public commit. A one-character change to the generator makes the import fail. `PROVENANCE.json` agrees with the code, files and fixtures.

## Versions

- **OpenEnv `openenv==1.0.0`** (PyPI, 10 Dec 2026), pinned in `pyproject.toml` and locked in `uv.lock`. It is the first 1.x release and the current release on PyPI. The current documentation targets its API: `create_app`, `EnvClient`, the WebSocket session protocol, and the `openenv.yaml` validation contract. The older package name `openenv-core` (last release 0.3.0) is not used.
- **Published task code**: `quimorpheus/alphamorph-1.0` tag `r12`, commit `dcc9587bb7826d8ce5b511b4cfb67380a6705469`, vendored byte-identical under `_published/`. Pinned SHA-256 hashes are in `published.py`.
- **Environment version**: 0.1.0. `PROVENANCE.json` records the package version, the OpenEnv pin and source commit, the Docker base-image digest, the SHA-256 of every vendored published file and test fixture, the three circuit genome hashes and the scenario recipes. A test keeps it consistent with the code.

## Licence

Apache-2.0 (see `LICENSE` and `NOTICE`). The vendored published files keep their own `LICENSE` and `NOTICE` under `_published/`. OpenEnv is BSD-3-Clause and is installed as a dependency, not vendored. `server/Dockerfile` and `.dockerignore` are adapted from the OpenEnv environment template (BSD-3-Clause); see `THIRD_PARTY_NOTICES.md`.
