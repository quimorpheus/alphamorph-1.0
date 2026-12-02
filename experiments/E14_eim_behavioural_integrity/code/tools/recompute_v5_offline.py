"""Review tool (package mode): re-derive every v5-val-1 classification and control with reader5's OWN code.

    python3 -B tools/recompute_v5_offline.py recorded-out/c2v5/validation v5-val-1

This is NOT the sanctioned reader and does NOT verify provenance. It runs `eim.reader5._verify` unchanged, except
that three provenance steps which need the private originals are replaced, and each replacement is reported:
  * registry reader-rule hashes: the package holds review copies of CHECKS-v4.1/v5 (different bytes);
  * manifest validation (`manifest.validate`): eim_code / source commitments refer to the unsanitised code and the
    private snapshot;
  * intrinsic plan check (`reader.plan_problems`): the plan file path is relative to the private tree.
Instead, this tool independently checks what CAN be checked offline:
  - the run files against the registry and the manifest output hashes;
  - champions.json against the published r9 file;
  - the plan content against the committed plan.
Everything after the provenance steps (admission, every control, every label, coverage, run verdict) is reader5's
unmodified recomputation. The sanctioned in-tree result (provenance included) is in
recorded-out/c2v5/validation-result.json (author evidence).

Rescue (CHECKS-v5.1): reader5 now runs the strict schema of every record and the file-level bindings of
CHECKS-v5.1 §3 itself (pre file = manifest.pre, output hashes, result keys/scenarios/checkpoints = pre-run
commitment, genome sets, per-genome hashes), so those no longer disappear with the replaced `manifest.validate`
(QA-GPT-v6 finding 4). This tool additionally re-derives, without running any agent: the episode digests, the
base-parameter hash and both digests of every resolved genome. Still NOT checked offline, and reported as such:
rule-file bytes, source/snapshot hashes, eim code hashes, the plan file path. Exit 0 is a recomputation result on
the delivered bytes; it is not provenance verification and it does not make the run protocol-compliant.
"""
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from eim import reader5 as R5, c2v5 as C5, reader as R      # noqa: E402
from eim import c2v4 as V4, manifest as MF0, statedigest as SD   # noqa: E402
from eim.common import sha_obj                                # noqa: E402

d, rid = sys.argv[1], sys.argv[2]
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()   # noqa: E731
ps = R._paths(d, rid)
ent = R.registry_entries(d, rid)
man = json.load(open(ps["manifest"]))
offline = {
    "registry_single_entry": len(ent) == 1,
    "registry_hashes_match_files": len(ent) == 1 and all(ent[0][k] == sha(ps[f]) for k, f in
                                                         (("manifest_sha256", "manifest"), ("verdict_sha256", "verdict"), ("pre_sha256", "pre"))),
    "manifest_output_hashes_match_files": all(man["post"]["outputs"][os.path.basename(ps[f])] == sha(ps[f]) for f in ("pre", "result", "states")),
    "manifest_result_file_sha256": man["post"]["result_file_sha256"] == sha(ps["result"]),
    "champions_sha256_equals_published_r9": None,
    "plan_content_equals_committed_plan": R5.S.same(json.load(open(os.path.join(d, "..", "validation-plan.json"))), man["pre"]["plan"]["content"]),
}
r9 = os.environ.get("EIM_CF2_DIR")
if r9:
    offline["champions_sha256_equals_published_r9"] = \
        sha(os.path.join(r9, "run/registered/search/champions.json")) == man["pre"]["inputs"]["champions"]["sha256"]
try:                                                           # offline-checkable input commitments (no agent is run)
    inp = man["pre"]["inputs"]
    offline["episode_digests_equal_regenerated"] = inp["episodes"] == MF0.episodes(V4.T, inp["scenarios"], inp["keys"])
    offline["base_params_sha256_equals_code"] = inp["base_params_sha256"] == sha_obj(V4.T.BASE_PARAMS)
    offline["genome_digests_equal_resolved_genomes"] = all(
        gi["genome_sha256"] == sha_obj(V4.resolver(g)) and gi["state_digest"] == SD.digest(V4.resolver(g))
        for g, gi in inp["genomes"].items())
except Exception as e:
    offline["input_commitments_error"] = False
    offline["input_commitments_error_text"] = repr(e)[:200]
C5.reader_rules5 = lambda: dict(ent[0]["reader_rules"])        # replaced step 1 (reported)
R5.MF.validate = lambda *a, **k: []                            # replaced step 2 (reported)
R5.R.plan_problems = lambda *a, **k: []                        # replaced step 3 (reported)
R5.plan_file_problems = lambda *a, **k: []                     # replaced step 3, CHECKS-v5.2 file part (reported)
res = R5.verify_run(d, rid)
out = {"mode": "OFFLINE RECOMPUTATION (provenance steps replaced, see docstring)", "offline_checks": offline,
       "recompute": res}
print(json.dumps(out, indent=1, sort_keys=True))
sys.exit(0 if res.get("status") == "RUN_VALID" and all(v is not False for v in offline.values()) else 1)
