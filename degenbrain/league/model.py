"""Pure lineage read model: roots + descendants via parent_id ONLY (no invented descendants)."""
from ..keccak import keccak256

MAX_DEPTH = 64


def lineage_id_of(root_policy_id):
    return "0x" + keccak256(root_policy_id.encode("utf-8")).hex()


def build(rows):
    """rows: tournament intel_lineage dicts -> ({root_policy_id: lineage}, orphans[policy_ids]).

    A lineage = a root policy (parent_id NULL, kind='model', status != 'rejected') + every policy whose parent_id chain
    reaches it. Rejected policies (smoke-test failures), the ensemble and rule seeds are never lineages.
    """
    by = {r["policy_id"]: r for r in rows}
    roots = {r["policy_id"]: r for r in rows
             if not r.get("parent_id") and r.get("kind") == "model" and r.get("status") != "rejected"}
    members = {pid: [] for pid in roots}
    orphans = []
    for r in rows:
        if r["policy_id"] in roots:
            members[r["policy_id"]].append(r)
            continue
        if not r.get("parent_id") or r.get("status") == "rejected":
            continue                                     # ensemble / seed / rejected: not a lineage / not a competitor
        cur, depth, seen = r, 0, set()
        while cur is not None and cur.get("parent_id") and depth < MAX_DEPTH and cur["policy_id"] not in seen:
            seen.add(cur["policy_id"])
            cur = by.get(cur["parent_id"])
            depth += 1
        if cur is not None and cur["policy_id"] in roots:
            members[cur["policy_id"]].append(r)
        elif cur is not None and (cur.get("kind") != "model" or cur.get("status") == "rejected" or not cur.get("parent_id")):
            pass                                         # descends from a non-lineage root (e.g. the ensemble)
        else:
            orphans.append(r["policy_id"])
    out = {}
    for rid, root in roots.items():
        ms = sorted(members[rid], key=lambda x: (x.get("born_gen") or 0, x["seq"] if "seq" in x else 0, x["policy_id"]))
        active = [m for m in ms if m.get("status") == "active"]
        out[rid] = {"lineage_id": lineage_id_of(rid), "root_policy_id": rid, "root": root, "model": root["model"],
                    "provider": root.get("provider"), "family": root.get("family"), "born_gen": root.get("born_gen"),
                    "prompt_hash": root.get("prompt_hash"), "members": ms,
                    "status": "active" if active else ("candidate" if any(m.get("status") == "challenger" for m in ms) else "eliminated"), "active_members": [m["policy_id"] for m in active]}
    return out, sorted(orphans)


def active_after(member, gen):
    """Was this member still competing after generation `gen` finalized? Conservative on missing data."""
    b = member.get("born_gen")
    if b is None or b > gen:
        return False
    if member.get("status") == "active":
        return True
    e = member.get("eliminated_gen")
    return e is not None and member.get("status") == "eliminated" and e > gen
