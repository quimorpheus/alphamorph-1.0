"""Demo for the re-check: a wrong E11 run mapping must be REJECTED by the independent verifier even when every hash
is regenerated. Writes demo-wrongmap/experience.json + index.json (BEST_OF_N_r3 removed from CHAMP:BEST_OF_N:0 and
EVO_ARCH_r0 inserted), with export_sha256 and the index hashes recomputed exactly as the builder does."""
import hashlib, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from eim.common import canon
src, out = sys.argv[1], sys.argv[2]
X = json.load(open(os.path.join(src, "experience.json")))
I = json.load(open(os.path.join(src, "index.json")))
g = [x for x in X["genomes"] if x["genome_id"] == "CHAMP:BEST_OF_N:0"][0]
before = [r["run_key"] for r in g["e11_runs"]]
g["e11_runs"] = sorted([r for r in g["e11_runs"] if r["run_key"] != "BEST_OF_N_r3"] + [{"run_key": "EVO_ARCH_r0", "role": "champion"}], key=lambda y: y["run_key"])
X.pop("export_sha256", None)
X["export_sha256"] = hashlib.sha256(canon(X).encode()).hexdigest()
os.makedirs(out, exist_ok=True)
blob = canon(X).encode()
open(os.path.join(out, "experience.json"), "wb").write(blob)
I["export_sha256"] = X["export_sha256"]
I["experience_file_sha256"] = hashlib.sha256(blob).hexdigest()
for e in I.get("exports", []):                      # operative per-file hash used by the verifier's index check
    if "experience.json" in (e.get("file"), e.get("name"), e.get("path")):
        e["sha256"] = hashlib.sha256(blob).hexdigest()
        e["bytes"] = len(blob)
open(os.path.join(out, "index.json"), "w").write(canon(I))
print(json.dumps({"before": before, "after": [r["run_key"] for r in g["e11_runs"]], "new_export_sha256": X["export_sha256"]}))
