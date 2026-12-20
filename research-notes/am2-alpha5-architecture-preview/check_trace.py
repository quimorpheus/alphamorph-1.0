#!/usr/bin/env python3
"""Consistency checker for the aggregate trace of the AlphaMorph 2.0 alpha.5 architecture preview (TRACE.json, v3c).

This is NOT AlphaMorph. It does not execute AlphaMorph, re-run any search or reproduce the underlying experiment;
it only reads TRACE.json. Standard library only. It checks the internal consistency of the published aggregate trace:
  1. lifecycle order: six steps, init/run/final per generation, each linked to the previous step;
  2. generation link: generation 2's parent is generation 1, and it starts from generation 1's final proposer state;
  3. knowledge bookkeeping: counts match label lists; retained = inherited + acquired; generation 2 inherits exactly
     generation 1's retained set; the candidate prior of generation 2 holds the inherited item;
  4. gate arithmetic: per block net = gained - lost; total = sum of block nets; the listed
     failing behavioural clauses are exactly those implied by the declared thresholds; a failure implies "reject";
  5. lifecycle consequences: no adoption, so no monitor look, no rollback; final hold-out check equal (net 0);
  6. counterfactual table: exactly the six declared variants (a, b, c, d, e1, e2) with all fields present; variant a
     reproduces the recorded strategy and draw index; draw index and `last` context follow selector and bookkeeping;
     strategies agree within draw-index groups in the reported rows.

Not checked: sign-test p-values, record identity (an equal hold-out result does not prove the same record), the
gate's validity and cost clauses, and anything in the private records. This variant omits task counts, absolute
solve counts and exact CPU usage, so nothing about them is checked.

A pass means every implemented check passed. It does not re-run the search, verify any private record, show that
inheritance helped, or separate the draw index from the posterior update (that rests on separate private probes).
Usage: python3 -B check_trace.py [TRACE.json]
"""
import json
import sys

VARIANT_IDS = ["a", "b", "c", "d", "e1", "e2"]
VARIANT_FIELDS = {"id", "variant", "selector", "bookkeeping", "inherited_item_available", "draw_index",
                  "last_context", "strategy", "knowledge_items_in_candidate_prior",
                  "inherited_item_in_candidate_prior"}


def main(path="TRACE.json"):
    t = json.load(open(path))
    fails = []

    def check(cond, msg):
        print(("PASS " if cond else "FAIL ") + msg)
        if not cond:
            fails.append(msg)

    def guarded(fn, msg):
        try:
            check(bool(fn()), msg)
        except (KeyError, IndexError, TypeError, ValueError) as e:
            check(False, f"{msg} (malformed trace: {type(e).__name__} {e})")

    guarded(lambda: t["format"] == "alphamorph/2.0-alpha5-preview-trace/v3c", "trace format is v3c")

    # 1. lifecycle order
    st = t.get("steps", [])
    guarded(lambda: [s["id"] for s in st] == [f"S{i}" for i in range(1, 7)], "six lifecycle steps S1-S6")
    guarded(lambda: [s["previous"] for s in st] == ["family", "S1", "S2", "S3", "S4", "S5"],
            "each step links to the previous one")
    guarded(lambda: [(s["generation"], s["kind"]) for s in st] ==
            [(1, "init"), (1, "run"), (1, "final"), (2, "init"), (2, "run"), (2, "final")],
            "init, run, final for generation 1, then for generation 2")
    guarded(lambda: t["family"]["lifecycle_steps"] == len(st) and t["family"]["runner_invocations"] == 1,
            "one runner invocation produced all steps")

    g1, g2 = t["generations"]

    # 2. generation link
    guarded(lambda: g1["parent_generation"] is None and g2["parent_generation"] == 1,
            "generation 2's parent is generation 1")
    guarded(lambda: (not g1["proposer_at_start"]["inherited"]) and g2["proposer_at_start"]["inherited"],
            "generation 1 starts fresh, generation 2 inherits")
    guarded(lambda: g2["proposer_at_start"]["state"] == g1["proposer_at_end"],
            "generation 2 starts from generation 1's final proposer state")
    guarded(lambda: g2["proposer_at_start"]["thompson_draw_index_used"]
            == g1["proposer_at_start"]["thompson_draw_index_used"] + 1,
            "the inherited proposer draws one position further along its random sequence")
    guarded(lambda: t["family"]["task_overlap"] == 0, "no task shared between generations")
    tm = t["transmission"]
    guarded(lambda: tm["knowledge_equal_to_generation_1_final"] and tm["knowledge_digest_matches_configuration"]
            and tm["provenance_reverified_against_generation_1_run_record"]
            and tm["mechanism_records_byte_identical"] == 3,
            "transmission recorded: equal knowledge, matching digest, re-verified provenance, 3 identical records")

    # 3. knowledge bookkeeping
    for g in (g1, g2):
        k, n = g["knowledge"], g["generation"]
        guarded(lambda: len(k["inherited_labels"]) == k["inherited"] and len(k["acquired_labels"]) == k["acquired"]
                and len(k["retained_labels"]) == k["retained_at_end"], f"g{n}: counts match label lists")
        guarded(lambda: k["retained_at_end"] == k["inherited"] + k["acquired"]
                and sorted(k["retained_labels"]) == sorted(k["inherited_labels"] + k["acquired_labels"]),
                f"g{n}: retained = inherited + acquired")
    guarded(lambda: g2["knowledge"]["inherited_labels"] == g1["knowledge"]["retained_labels"],
            "generation 2 inherited exactly generation 1's retained set")
    guarded(lambda: g2["cycle_runs"]["candidate"]["inherited_items_in_search_prior"] == 1
            and g2["cycle_runs"]["incumbent"]["inherited_items_in_search_prior"] == 0,
            "in generation 2 the inherited item is in the candidate's prior only")
    guarded(lambda: g2["proposal"]["knowledge_items_in_candidate_prior"]
            == g2["cycle_runs"]["candidate"]["knowledge_items_in_search_prior"],
            "generation 2 proposal and candidate run agree on prior size")

    # 4. gate arithmetic and 5. consequences
    for g in (g1, g2):
        gate, n = g["gate"], g["generation"]
        th = gate["behavioural_thresholds"]
        ok, tot, clauses = True, 0, []
        for b, v in gate["blocks"].items():
            ok &= v["net"] == v["gained"] - v["lost"]
            tot += v["net"]
            if v["net"] < th["min_net_per_block"]:
                clauses.append(f"{b} net {v['net']} < {th['min_net_per_block']}")
        if tot < th["min_net_total"]:
            clauses.append(f"total net {tot} < {th['min_net_total']}")
        check(ok, f"g{n}: block net = gained - lost")
        check(tot == gate["total_net"], f"g{n}: total net {tot} equals the recorded total")
        check(clauses == gate["failing_behavioural_clauses"], f"g{n}: failing clauses follow from the thresholds: {clauses}")
        check((not clauses) or gate["decision"] == "reject",
              f"g{n}: a failed behavioural threshold implies rejection (decision '{gate['decision']}')")
        check(g["adoptions"] == 0 and g["monitor_looks"] == 0 and g["rollbacks"] == 0,
              f"g{n}: no adoption, so no monitor look and no rollback")
        fc = g["final_check"]
        check(fc["final_equals_initial"] is True and fc["net"] == 0,
              f"g{n}: final hold-out check equal and net 0 (consistent with no adoption)")
        check(g["proposer_feedback_net"] == gate["total_net"], f"g{n}: proposer feedback uses the gate's total net")

    # 6. counterfactual table
    cf = t["counterfactual_generation_2_proposal"]
    guarded(lambda: [c.get("id") for c in cf] == VARIANT_IDS, "exactly the six declared counterfactual variants, in order")
    guarded(lambda: all(set(c) == VARIANT_FIELDS for c in cf), "every variant has exactly the declared fields")
    guarded(lambda: cf[0]["strategy"] == g2["proposal"]["strategy"] and cf[0]["selector"] == "inherited"
            and cf[0]["draw_index"] == g2["proposer_at_start"]["thompson_draw_index_used"],
            "variant a reproduces generation 2's recorded strategy and draw index")
    guarded(lambda: all((c["selector"] == "inherited") == (c["draw_index"] == 2) for c in cf),
            "draw index 2 exactly where the selector is inherited")
    guarded(lambda: all((c["bookkeeping"] == "inherited") == (c["last_context"] == -1) for c in cf),
            "last context -1 (the ancestor's rejection) exactly where bookkeeping is inherited")
    guarded(lambda: all(c["inherited_item_available"] or not c["inherited_item_in_candidate_prior"] for c in cf),
            "the inherited item enters a prior only where it is available")
    groups = {}
    for c in cf:
        groups.setdefault(c.get("draw_index"), set()).add(c.get("strategy"))
    guarded(lambda: len(groups) == 2 and all(len(v) == 1 for v in groups.values()),
            f"strategies agree within draw-index groups in the reported rows: {groups}")

    print(f"\n{len(fails)} failed check(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
