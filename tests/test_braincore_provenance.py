"""Provenance of the brain-core export (R2 overlay test file).

* VERBATIM files must stay byte-identical to the private release-a-rc2 blobs (sha256 recorded below; identical at the
  deployed revision as well, see the R2 provenance record).
* OVERLAY-EDIT files differ from their source by the recorded one-line docstring edits only; their exported sha256 is
  pinned here and the source sha256 is recorded for the record.
* Verbatim EXCERPTS inside the new braincore files (between '>>> verbatim excerpt' and '<<< end' markers) are pinned.
* No module of the package imports a private module of the source tree.
* The public harness reproduces the hash chains the private engine-driven harness produced (acceptance record)."""
import ast
import hashlib
import json
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

# path: (sha256 at release-a-rc2, sha256 exported)
FILES = {
    "degenbrain/circuits/__init__.py": ("78280c7a486fb70cb9c92f5ecf012f5299b6e30e2f5623bf81a22595a1d82195", None),
    "degenbrain/circuits/api.py": ("e264c537c14f3904c9f9c15c44c1cbb244ca479ba4569f7ea165cc5f18554863", None),
    "degenbrain/circuits/engine.py": ("e1b4f678abf4a3cfb7707e5bede07d5fc1e3ccd9a1527d3a1fd7c9fe112dbc49", None),
    "degenbrain/circuits/evolve.py": ("ec5ba78b18bde8d5cc6c472b62410374f63ac6a953629c182ad024d23a5ca11f", None),
    "degenbrain/circuits/hook.py": ("6175aa9d364b759e527f2625c42ea2b7f27292229e04d2db1aa07e76bf8cb0f2", None),
    "degenbrain/circuits/learning.py": ("c41487221be81aee98c8818c6e053fd820ab61e386bbb86f244d4d71896c6d97", None),
    "degenbrain/circuits/memory.py": ("9d6c1671686be5b35682d8a14b0d0771146c5eb1af576696238ac63a06cf2bab", None),
    "degenbrain/circuits/model.py": ("8542dd9c09134609dd348dd7846a342e443f493dd0db8b624ceb89b5ea3126b1", None),
    "degenbrain/circuits/research.py": ("6be2779924bd91fa13ed2965ad76303ec1b9786418d2d52c4a857d04626af9db", None),
    "degenbrain/circuits/runtime.py": ("963343d3d0c25408052d36a5ad8e3cd3f3b9cc6ee08a15452d5465f87457d148", None),
    "degenbrain/circuits/store.py": ("705111fe624aaf59c741d6bed2408d0a0f19f2a9beaec2c5a55ce0b5ff250313",
                                     "f9024681be587f1beefddb803dc3f2f0db61a6dc3aabfcc2f60361d79c364911"),
    "degenbrain/ensemble.py": ("718e0890018877d0e9a6e80874ca845cd574d6257dcfa4efba3c1e9cc17f2ac6", None),
    "degenbrain/evolution.py": ("6ba5340b968db71972c0da91c129ff0f6eaea7dce064b3bd99aed4b23d597f45", None),
    "degenbrain/selection.py": ("a8b952da51a891320fa9367d0b2d679cddd16a8b63a1c66f8cc948dc6c829ea7", None),
    "degenbrain/epoch.py": ("556a6908f39ed6ce991809c6d1692ac52302812007782bee21bd9564b2eaa975", None),
    "degenbrain/research_eval.py": ("0e90a878efff09196875d1233e50061efdb9980fbbf0ad4a59203250dbe36614",
                                    "86ef7cadfa367a21c376954ae95cc4882bc300005cf13b2233bd607cd3fccdcb"),
    "degenbrain/bench_stats.py": ("214cdbd06ac52dd2c107a3bf24c20a067df864aeb9f0e1c582fda899e984869a", None),
    "degenbrain/evidence_rule.py": ("097fd73af6f24ccd79a16cdf7cdda7298253c819215b5bcc42695dc8902b9196", None),
    "degenbrain/keccak.py": ("7bdcf5ad8b191909237bd4465704710c44a409ad4a3ca93a186d82ee67e9c6c2", None),
    "degenbrain/league/__init__.py": ("9f28aa46605aef7ebd117879dfc35ec80e4af5cd88b8bd882d747c1a5c9421e6", None),
    "degenbrain/league/model.py": ("03be41067b9d7f50acf13205cc26ed6c4f3639fa9c5e92ed7879862e213f6f33", None),
}
# excerpt: (file, sha256 of the excerpt lines, source)
EXCERPTS = {
    "tokenstate": ("degenbrain/braincore/host.py",
                   "4add28abf1062c92d64d410805e0550bf6291f255254c93226dc4b2a6b064ad7", "brain.py lines 103-118"),
    "synthfeed": ("degenbrain/braincore/feed.py",
                  "f53ade6c5302f527b934eea6f9c973cd5be7db17bdfd2da2c721aa17629d642e", "brain.py lines 1070-1113"),
    "fixture": ("degenbrain/braincore/fixture.py",
                "05819b53f17f23a2bfe9a41faaea14b15e186dc6519a8a0c6a7d0b0df5f969d0", "circuits/benchmark.py lines 26-45"),
}
PRIVATE = {"brain", "bridge", "inference", "live", "livecfg", "obol", "pons", "pangea", "wallet", "crypto", "treasury",
           "executor", "receipts", "spend_ledger", "provider_health", "reserve_model", "slots", "failure_taxonomy",
           "server", "ops", "economy", "startguard", "alerts", "tournament", "evolution_ai", "model_lifecycle",
           "llm_sched", "llmcirc", "bench", "bench_replay", "circexp", "benchmark", "diagnose", "enstelemetry",
           "fairness", "checkpoint", "grad_penalty", "live_gate", "service", "auth", "chain", "indexer", "sync"}
# R3: brain.py is exported (its private imports now point at degenbrain/modelport.py, whose `bridge` is the
# NULL bridge object, not the private module). Two lazy imports inside brain.py's hosted-model path stay verbatim;
# they are reached only with a non-null model adapter (inference is not None), which the public tree never passes
# (tests/test_engine_export.py checks that they are never imported).
R3_EXPORTED = {"brain"}
R3_DEAD_MODEL_PATH_IMPORTS = {("degenbrain/brain.py", "evolution_ai"), ("degenbrain/brain.py", "enstelemetry"),
                              ("degenbrain/brain.py", "bridge")}


def sha_file(p):
    with open(os.path.join(ROOT, p), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class TestExportedFiles(unittest.TestCase):
    def test_verbatim_and_overlay_hashes(self):
        for p, (src, exp) in sorted(FILES.items()):
            self.assertEqual(sha_file(p), exp or src, p)

    def test_overlay_edits_replaced_the_two_docstring_lines(self):
        with open(os.path.join(ROOT, "degenbrain/circuits/store.py")) as f:
            self.assertIn("later wire into a hosted-inference adapter (not part of this package).", f.read())
        with open(os.path.join(ROOT, "degenbrain/research_eval.py")) as f:
            txt = f.read()
        self.assertNotIn("live rows at the time of the fix", txt)
        self.assertIn("a material share of the recorded rows", txt)

    def test_verbatim_excerpts(self):
        for name, (p, h, _src) in EXCERPTS.items():
            with open(os.path.join(ROOT, p), "rb") as f:
                lines = f.read().split(b"\n")
            a = next(i for i, l in enumerate(lines) if l.startswith(b"# >>> verbatim excerpt"))
            b = next(i for i, l in enumerate(lines) if l.startswith(b"# <<< end of verbatim excerpt"))
            self.assertEqual(hashlib.sha256(b"\n".join(lines[a + 1:b]) + b"\n").hexdigest(), h, name)

    def test_no_private_module_is_imported_anywhere_in_the_package(self):
        hits = []
        for d, _, fs in os.walk(os.path.join(ROOT, "degenbrain")):
            for fn in fs:
                if not fn.endswith(".py"):
                    continue
                path = os.path.join(d, fn)
                with open(path) as f:
                    tree = ast.parse(f.read(), path)
                for n in ast.walk(tree):
                    names = []
                    if isinstance(n, ast.Import):
                        names = [a.name for a in n.names]
                    elif isinstance(n, ast.ImportFrom):
                        names = [n.module or ""] + [a.name for a in n.names]
                    for m in names:
                        parts = set(m.split(".")) - R3_EXPORTED
                        if parts & PRIVATE and not m.startswith("degenbrain.lab"):
                            if (os.path.relpath(path, ROOT).replace(os.sep, "/"), m) in R3_DEAD_MODEL_PATH_IMPORTS:
                                continue
                            hits.append((os.path.relpath(path, ROOT), m))
        self.assertEqual(hits, [])


class TestAcceptanceRecord(unittest.TestCase):
    """The stored record was produced by running the private engine-driven harness and this harness on the same inputs;
    here the PUBLIC side is re-run for the fast inputs and must reproduce the stored values."""

    def test_public_harness_reproduces_the_recorded_private_chains(self):
        from degenbrain.braincore.feed import SyntheticFeed
        from degenbrain.braincore.fixture import run_fixture
        with open(os.path.join(ROOT, "experiments", "E6_brain_core", "acceptance_private_vs_public.json")) as f:
            rec = json.load(f)
        self.assertTrue(rec["identical"])
        self.assertEqual(rec["private_output_sha256"], rec["public_output_sha256"])
        res = rec["results"]
        feed = json.dumps([o for o in SyntheticFeed(7, n_tokens=60)], sort_keys=True).encode()
        self.assertEqual(hashlib.sha256(feed).hexdigest(), res["synthfeed_7_60"])
        cases = {"synthfeed_7_60": ({}, 60, 7), "synthfeed_5_40_sensory_only": ({"votes_fn": lambda s: {}}, 40, 5),
                 "synthfeed_5_40_votes_only": ({"sensory": False}, 40, 5)}
        for name, (kw, n, seed) in cases.items():
            layer = run_fixture([dict(o) for o in SyntheticFeed(seed, n_tokens=n)], **kw)
            self.assertEqual([layer.circuit_hash(), layer.chain.n, len(layer.cands), layer.gen, layer.rgen],
                             res["run:" + name], name)

    def test_e6_chain_heads_equal_the_private_engine_driven_runs(self):
        with open(os.path.join(ROOT, "experiments", "E6_brain_core", "acceptance_private_vs_public.json")) as f:
            res = json.load(f)["results"]
        with open(os.path.join(ROOT, "experiments", "E6_brain_core", "expected_e6.json")) as f:
            e6 = json.load(f)
        for arm in ("planted", "null"):
            self.assertEqual(e6["arms"][arm]["decision_path"]["chain_head"], res["run:e6_%s_s1_fee25" % arm][0])
            self.assertEqual(e6["arms"][arm]["decision_path"]["chain_records"], res["run:e6_%s_s1_fee25" % arm][1])


if __name__ == "__main__":
    unittest.main()
