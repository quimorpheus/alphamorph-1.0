# ACRA-2 — binding clarifications from re-review D3 (SOUND_WITH_CHANGES)

Applied to the design (design only; carried verbatim into the future PREREG). D3 found no new material issue.

1. **Root covers every feature.** Every registered Φ component (incl. time-left and CARRY block-budget state) has a
   present, non-zero root input edge and must pass the root distinguishability / non-saturation gate. The
   "time-left → none" example in RESPONSE-D2 is withdrawn.
2. **Transition totality.**
   * Refused memory (unaffordable): memory is marked used-and-refused for the round, nothing is charged, no new
     evaluation, never retried; decoding continues at step 4.
   * Risk refused or failed: no other pathway can be bought that round (environment risk-first rule); the round
     stops with the latest evaluation's action (a failed risk call is charged its fee and re-evaluated once, per
     the failed-pathway rule, then stops).
   * Order gene: REMOVED from the architectural package. Memory-versus-escalation order is expressed only through
     the evolvable `mem_gate` / `buy_gate_s` sources and thresholds under the fixed decode priority, so there is no
     gene that contradicts the priority. E2−E3 package = {internal edges, AM-0041 module switches}.
3. **Verdict rules.** The PREREG freezes multiplicity-adjusted confidence bounds, one global claim-family alpha
   allocation, and a precedence rule: if superiority (H2a) and equivalence (H2-eq) both pass, the reported word is
   determined by the frozen order (superiority requires lb > 0 AND point ≥ Δ_min; equivalence requires the adjusted
   interval inside ±Δ_eq; the thresholds are chosen disjoint so both cannot hold). H2b is reported separately;
   H2a alone is described as "architecture beyond numeric tuning", never as "beyond input/readout architecture".

Cost note accepted: one-regime search 4.2–6.0 CPU-h; total ≈ 32–52 CPU-h provisional; wall time assumes sustained
4-core use and is not a guarantee; stage caps come from rehearsal and need separate approval. D3 also records that
the AM-0054 transfer guard ended FAILED_rc-15; the OOM attribution is the one recorded in AM-0054 DEVIATIONS.md D8,
and the guard record alone does not prove it.
