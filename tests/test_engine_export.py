"""R3: the exported engine (degenbrain/brain.py) and its null model port.

* brain.py differs from the private source (release-a-rc2, identical at the deployed 9fa85d3) only on the six recorded
  lines; papersim_version.py is verbatim; the verbatim excerpts in modelport.py are pinned.
* The null model port: the hosted-model path stays inert (no model books, no worker, no thread, no network, no private
  module imported) and the null bridge refuses to start a worker.
* The acceptance record: the PUBLIC side is re-run for two inputs (both configurations) and must reproduce the
  recorded per-run hashes, which the private Engine produced byte-identically.
"""
import hashlib
import json
import os
import socket
import sys
import threading
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
E7 = os.path.join(ROOT, "experiments", "E7_interventions")

BRAIN_SRC_SHA = "917ed53a1517b370cd95b286aa87d547e5bdbd1f6cdf3da4ea353e237b60f85f"
BRAIN_EXPORTED_SHA = "f24c88c607dde703d3254b6001da70f61b1934517ed6fe16474dade00b817384"
PAPERSIM_SHA = "b716dd18c552e88a865c7ef44722fe89385ad35ffb62cd65870ebee39c874e63"   # verbatim (source = exported)
EDITED_LINES = {
    9: "from .modelport import ProviderDisabled, check_label\n",
    10: "from .modelport import bridge\n",
    11: "from .modelport import UNPINNED\n",
    71: "    from .modelport import strict_json\n",
    93: "    \"\"\"Legacy labelled baseline only. Hosted proposals use a separate hosted-model adapter (not published).\"\"\"\n",
    537: "                       \"reason\": \"inference_failed\", \"evidence\": {\"provider\": \"hosted\"}}\n",
}
PRIVATE_MODULES = ("degenbrain.bridge", "degenbrain.inference", "degenbrain.enstelemetry", "degenbrain.evolution_ai",
                   "degenbrain.slots", "degenbrain.live", "degenbrain.obol", "degenbrain.tournament")


def _sha(p):
    with open(os.path.join(ROOT, p), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _excerpts(path):
    out, cur, name = {}, None, None
    with open(os.path.join(ROOT, path)) as f:
        for line in f:
            if line.startswith("# >>> verbatim excerpt:"):
                name, cur = line.split("private degenbrain/")[1].split(" (")[0].strip(), []
            elif line.startswith("# <<< end of verbatim excerpt"):
                out[name] = hashlib.sha256("".join(cur).encode()).hexdigest()
                cur = None
            elif cur is not None:
                cur.append(line)
    return out


class TestExportedEngineFile(unittest.TestCase):
    def test_hashes(self):
        self.assertEqual(_sha("degenbrain/brain.py"), BRAIN_EXPORTED_SHA)
        self.assertEqual(_sha("degenbrain/papersim_version.py"), PAPERSIM_SHA)

    def test_only_the_recorded_lines_were_edited(self):
        with open(os.path.join(ROOT, "degenbrain", "brain.py")) as f:
            lines = f.readlines()
        self.assertEqual(len(lines), 1113)
        for n, text in EDITED_LINES.items():
            self.assertEqual(lines[n - 1], text, n)
        with open(os.path.join(E7, "brain_export_diff.txt")) as f:
            diff = f.read()
        self.assertIn(BRAIN_SRC_SHA, diff)
        self.assertIn(BRAIN_EXPORTED_SHA, diff)
        hunks = [ln for ln in diff.splitlines() if ln.startswith("@@")]
        self.assertEqual(hunks, ["@@ -9,3 +9,3 @@", "@@ -71 +71 @@", "@@ -93 +93 @@", "@@ -537 +537 @@"])
        plus = [ln[1:] + "\n" for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
        self.assertEqual(plus, [EDITED_LINES[n] for n in sorted(EDITED_LINES)])

    def test_modelport_excerpts_pinned(self):
        ex = _excerpts("degenbrain/modelport.py")
        self.assertEqual(sorted(ex), ["config.py lines 12-13", "config.py lines 26-33", "inference.py lines 113-122"])
        self.assertEqual(ex, PINNED_EXCERPTS)


# sha256 of the verbatim excerpt text between the markers in degenbrain/modelport.py (= sha256 of the same source lines
# at release-a-rc2; checked against the source when the record was made)
PINNED_EXCERPTS = {
    "config.py lines 12-13": "6be03156d6891532f443c8b8789732038750363828b7ce1a567ef969b411302b",
    "config.py lines 26-33": "835bcfccf3e5beb5704cd13af06a25ed819d6e36835ce31f67951875971b91bc",
    "inference.py lines 113-122": "17fa322989eb70b9d9e25d90645ff681914ba1f4367623d4a7ac7bcd17604db0",
}


class TestNullModelPort(unittest.TestCase):
    def test_null_bridge_never_starts_a_worker(self):
        from degenbrain import modelport as MP
        with self.assertRaises(MP.ModelPathDisabled):
            MP.bridge.ModelWorker(None, size=4, threads=1)
        self.assertFalse(MP.bridge.live_token_ok("0x" + "59" * 20))
        self.assertEqual(MP.bridge.live_eligible(None), [])
        self.assertIsNone(MP.bridge.champion_of_models(None))
        self.assertEqual(MP.check_label("SYNTHETIC_TEST"), "SYNTHETIC_TEST")
        with self.assertRaises(ValueError):
            MP.check_label("SOMETHING_ELSE")
        with self.assertRaises(ValueError):
            MP.strict_json('{"a": 1, "a": 2}')
        with self.assertRaises(MP.ProviderDisabled):
            __import__("degenbrain.brain", fromlist=["x"]).InferenceAdapter("hosted")

    def test_engine_model_path_is_inert_no_thread_no_network_no_private_module(self):
        from degenbrain import brain
        from degenbrain.braincore.engine_cfg import EngineConfig
        from degenbrain.config import load_risk
        attempts = []

        def refuse(*a, **k):
            attempts.append(a)
            raise OSError("network disabled in this test")
        saved = (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo)
        threads0 = threading.active_count()
        socket.socket.connect = socket.socket.connect_ex = refuse
        socket.create_connection = socket.getaddrinfo = refuse
        try:
            eng = brain.Engine(EngineConfig(gen_trades=5, min_trades=3), load_risk(), mode="genuine")
            for i, o in enumerate(brain.SyntheticFeed(3, n_tokens=25), 1):
                o = dict(o, id=i)
                eng.process(o)
            before = eng.hashes()
            # a recorded model result re-applied by replay: parsed by the public strict_json, dropped as stale
            eng.control("model_apply", eng.last_ts, eng.last_obs_id, json.dumps(
                {"intent": "1:p", "policy": "p", "token": o["token"], "obs_id": 1, "block": 1, "ts": 1, "gen": 1,
                 "mode": "genuine", "recorded": False, "data_label": "SYNTHETIC_TEST",
                 "result": {"decision": {"action": "enter", "size_micro": 10 ** 9}, "reason": "model_decision",
                            "evidence": {}}}))
            self.assertEqual(eng.hashes(), before)
        finally:
            (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo) = saved
        self.assertEqual(attempts, [])
        self.assertGreater(eng.hashes()["generations"], 0)
        self.assertEqual(eng.model_books, {})
        self.assertIsNone(eng.model_worker)
        self.assertEqual(eng.inference_history, [])
        self.assertEqual(eng.model_apply_ready(), 0)
        self.assertEqual(eng.state()["inference"]["status"], {"enabled": False, "reason": "disabled"})
        self.assertEqual(threading.active_count(), threads0)
        for m in PRIVATE_MODULES:
            self.assertNotIn(m, sys.modules, m)


class TestEngineAcceptanceRecord(unittest.TestCase):
    def test_record_is_identical_and_has_no_local_paths(self):
        with open(os.path.join(E7, "acceptance_private_vs_public_engine.json")) as f:
            txt = f.read()
        rec = json.loads(txt)
        self.assertTrue(rec["identical"])
        self.assertEqual(len(set(rec["output_sha256"].values())), 1)
        self.assertEqual(rec["network_attempts"], 0)
        self.assertEqual(len(rec["results"]), 9)
        self.assertTrue(all(rec["own_feed_equals_input"].values()))
        for name, r in rec["results"].items():
            fast = r["fast"]["counts"]
            self.assertTrue(r["default"]["counts"]["epoch_reached"] and fast["epoch_reached"], name)
            self.assertTrue(fast["epoch_reseeds"]["reseeded"], name)
            self.assertEqual(len(fast["regions_unlocked"]), 3, name)
            self.assertGreater(r["fast"]["circuits"]["gen"], 0, name)
            self.assertEqual(fast["model_books"], 0)
        for bad in ("/" + "Users/", "/home/", "\\\\"):
            self.assertNotIn(bad, txt)

    def test_public_side_reproduces_recorded_hashes(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("_e7_accept", os.path.join(E7, "engine_acceptance.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with open(mod.RECORD) as f:
            rec = json.load(f)["results"]
        only = ["brainfeed_s7_n60", "corefeed_s5_n60"]
        saved_env = {k: v for k, v in os.environ.items() if k.startswith("DEGEN_")}
        try:
            out = mod.run_all(mod.generate_inputs_subset(only), True, only)["results"]
        finally:
            os.environ.update(saved_env)
        for name in only:
            self.assertEqual(out[name]["obs_sha256"], rec[name]["obs_sha256"], name)
            for config in ("default", "fast"):
                self.assertEqual(out[name][config], rec[name][config], (name, config))

    def test_negative_control_a_seed_change_is_detected(self):
        from degenbrain import brain
        from degenbrain.braincore import engine_run as ER
        with open(os.path.join(E7, "acceptance_private_vs_public_engine.json")) as f:
            rec = json.load(f)["results"]
        obs = [dict(o) for o in brain.SyntheticFeed(8, n_tokens=60)]
        self.assertNotEqual(ER.sha_json(obs), rec["brainfeed_s7_n60"]["obs_sha256"])


if __name__ == "__main__":
    unittest.main()
