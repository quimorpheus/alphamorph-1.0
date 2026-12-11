"""Loader for the published AlphaMorph E11 / CF2 code that this environment wraps.

The directory ``_published/`` holds byte-identical copies of files from the public AlphaMorph research repository
(https://github.com/quimorpheus/alphamorph-1.0, tag ``r12``, commit ``dcc9587b``; Apache-2.0, see
``_published/LICENSE`` and ``_published/NOTICE``). They are the same files that power SHIFT
(https://lab.alphamorph.si/shift/). Nothing in ``_published/`` is edited.

On import this module
  * checks the SHA-256 of every vendored file against the pins below (fail closed on any difference),
  * puts ``_published/`` and the E11 experiment folder on ``sys.path`` (the published ``cf2/agent.py`` does the same
    for its own folder; its imports are absolute: ``degenbrain.circuits`` and ``cf2``),
  * imports the published modules and checks that the modules actually loaded have the pinned bytes, even when another
    copy of ``degenbrain`` or ``cf2`` was imported first.
"""
import copy
import hashlib
import json
import os
import sys

SOURCE = {
    "repository": "https://github.com/quimorpheus/alphamorph-1.0",
    "tag": "r12",
    "commit": "dcc9587bb7826d8ce5b511b4cfb67380a6705469",
    "license": "Apache-2.0 (code); see _published/LICENSE and _published/NOTICE",
}

E11 = "experiments/E11_architectural_self_improvement"

# sha256 of each vendored file == sha256 of `git show <commit>:<path>` in the public repository
PINNED_SHA256 = {
    "LICENSE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "NOTICE": "55410046c69931b90c77edbd28c69d029d99d734ca54b49a812ca7e032b12e2a",
    "degenbrain/__init__.py": "30b9b58c8cae72467ffb96fe49c5d9203129cb101b294ff3e12d7fd165a9c120",
    "degenbrain/store.py": "02c8a542d03ac95037bb40740fc491b8e11afe230de81bb5ca8d3b312820713b",
    "degenbrain/circuits/__init__.py": "78280c7a486fb70cb9c92f5ecf012f5299b6e30e2f5623bf81a22595a1d82195",
    "degenbrain/circuits/model.py": "8542dd9c09134609dd348dd7846a342e443f493dd0db8b624ceb89b5ea3126b1",
    "degenbrain/circuits/engine.py": "e1b4f678abf4a3cfb7707e5bede07d5fc1e3ccd9a1527d3a1fd7c9fe112dbc49",
    "degenbrain/circuits/memory.py": "9d6c1671686be5b35682d8a14b0d0771146c5eb1af576696238ac63a06cf2bab",
    E11 + "/cf2/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    E11 + "/cf2/tasks.py": "3cfafa75d4ca5d33dafe4dbfe2400923d80ce24056cf3d0f5b72978495f8048b",
    E11 + "/cf2/runner.py": "5acc98a9800c913d5efddfada885e14703eebd064bd8c16173f518b10f133d16",
    E11 + "/cf2/agent.py": "b5d4d82eb5dfb798c375517b3765c3cdcbf498305c8be6154f9bc15a86866664",
    E11 + "/cf2/reference.py": "afb735eda38a10948df457081dce94c3678211c75fc4cc74e7d502d77d3531c6",
    E11 + "/run/registered/search/champions.json": "7033b3a7fe4f673548fcc0d7fdeae30d0bcedf05ca806314b6de0319065eb506",
}

# module name -> vendored path whose bytes the loaded module must have
_MODULE_FILES = {
    "degenbrain.store": "degenbrain/store.py",
    "degenbrain.circuits.model": "degenbrain/circuits/model.py",
    "degenbrain.circuits.engine": "degenbrain/circuits/engine.py",
    "degenbrain.circuits.memory": "degenbrain/circuits/memory.py",
    "cf2.tasks": E11 + "/cf2/tasks.py",
    "cf2.runner": E11 + "/cf2/runner.py",
    "cf2.agent": E11 + "/cf2/agent.py",
    "cf2.reference": E11 + "/cf2/reference.py",
}

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_published")


class PublishedCodeError(RuntimeError):
    pass


def sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def verify_vendored_files():
    """Return {path: sha256} after checking every vendored file against its pin; raise on any difference."""
    out = {}
    for rel, want in PINNED_SHA256.items():
        p = os.path.join(ROOT, rel)
        if not os.path.isfile(p):
            raise PublishedCodeError("published file missing: %s" % rel)
        got = sha256_file(p)
        if got != want:
            raise PublishedCodeError("published file differs from the pinned r12 bytes: %s" % rel)
        out[rel] = got
    return out


verify_vendored_files()

for _p in (os.path.join(ROOT, E11), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from cf2 import tasks as T          # noqa: E402
from cf2 import runner as RUN       # noqa: E402
from cf2 import agent as A          # noqa: E402
from cf2 import reference as REF    # noqa: E402


def verify_loaded_modules():
    for name, rel in _MODULE_FILES.items():
        mod = sys.modules.get(name)
        if mod is None or not getattr(mod, "__file__", None):
            raise PublishedCodeError("published module not loaded: %s" % name)
        if sha256_file(mod.__file__) != PINNED_SHA256[rel]:
            raise PublishedCodeError("module %s was loaded from a file that differs from the pinned r12 bytes" % name)


verify_loaded_modules()

TASK_VERSION = T.VERSION            # "cf2.0"
SCENARIO = "SHIFT"
PAY = T.PAY                         # 100000
N_ROUNDS = T.BASE_PARAMS["n_rounds"]   # 48

CHAMPIONS_PATH = os.path.join(ROOT, E11, "run", "registered", "search", "champions.json")
RUN_INDEX = 0   # the SHIFT v1 selection rule: champions of the first registered run
GENOME_SHA256 = {   # sha256 of the canonical JSON (sort_keys, compact) of each frozen genome (same as SHIFT v1)
    "original": "9cc36c55273571163355df53276dc248c7aa9ff5c3a160d916c86b79af52c578",
    "tuned": "f692a49abda91a03b27fc63da456c219edb9b7128dadb9f2601d73bc2ba39fa4",
    "evolved": "5c9464f9b2735a786a22ebb0d8025d4f57d3880f59c558f7ae8e894bcec13641",
}
GENOME_ORIGIN = {
    "original": "cf2.agent.default_agent_genome()",
    "tuned": "champions.json EVO_FIXED[0]",
    "evolved": "champions.json EVO_ARCH[0]",
}


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_hex(b):
    return hashlib.sha256(b).hexdigest()


def load_genomes():
    """The three published SHIFT circuits as fresh deep copies, hash-checked."""
    with open(CHAMPIONS_PATH, "rb") as f:
        ch = json.loads(f.read().decode("utf-8"))
    g = {"original": A.default_agent_genome(), "tuned": ch["EVO_FIXED"][RUN_INDEX], "evolved": ch["EVO_ARCH"][RUN_INDEX]}
    for pid, gen in g.items():
        A.validate_agent_genome(gen)
        if sha256_hex(canon(gen).encode()) != GENOME_SHA256[pid]:
            raise PublishedCodeError("frozen genome hash mismatch for %s" % pid)
    return copy.deepcopy(g)


def public_law_params():
    """A fresh copy of the published generative law (cf2.tasks.BASE_PARAMS). This is what reference policies may know:
    the change point is drawn from flip_lo_hi = (16, 32); it never contains a particular episode's change point."""
    return copy.deepcopy(T.BASE_PARAMS)
