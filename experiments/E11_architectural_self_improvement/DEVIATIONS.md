> Redacted for publication: non-normative comments/docs only; original sha256 eb806d068ea543f09e275e055a538b2a653a75acbc87290f110eca3faa339589

# AM-0041 deviations

## D1 — aborted first launch of the registered search (no output, no observation)
* 26 Nov 2026 02:38 CET: `suite.py search --out run` launched from the registered run commit 8194454 as a background job of the
  agent session. At 02:42 the job was terminated by SIGTERM (exit 143) during the agent runtime's end-of-turn cleanup
  of background processes, ~4 min into an ~1 h job.
* State at termination: `run/search/` empty (no arm-run completed, no champion, no fitness written), no
  `search_manifest.json`, no `champions.json`; `run/search.log` contains only a multiprocessing resource-tracker
  warning; seal openings ledger does not exist (no sealed set opened). No result of any kind was produced or seen
  (operator statement; see the provenance note below).
* Disposition: this is not a "registered run executed twice" case (project rule R2 needs a first OUTPUT; there is none).
  The identical command, code, PREREG (sha256 4ee23291…) and seeds are relaunched as a detached process that survives
  session cleanup. The aborted log is kept in the private study record (not published: it holds only a
  resource-tracker warning with local interpreter paths).

## D2 — second local launch stopped in favour of the remote-host run (no output, no observation)
* 26 Nov 03:08 CET this session relaunched the search on the local machine (from a later commit that adds only D1). At
  the same time another agent session, on the project lead's instruction, relaunched the registered search ONCE on a
  remote host from the registered run commit 8194454 with a byte-identical seal. To avoid two registered runs, the local
  launch was terminated at 03:09 (~1 min in): `run/search/` empty, no manifest, no champions, no sealed opening. Log
  kept in the private study record (not published).
* THE registered run is the remote-host run at 8194454. `confirm`/`transfer` must be executed there, on that same HEAD
  (`registered_guard` checks HEAD equality), so D1/D2 were committed separately and merged after transfer.

## Provenance note on D1/D2 (added for publication)
D1/D2 are disclosed operator provenance, corroborated only to a limited extent. The first log holds only a
resource-tracker warning; the second holds worker broken-pipe tracebacks of the interrupted process pool. Neither
contains a driver completion record, but the absence of that record does not prove that no worker result or
exception was produced. An independent cross-vendor review found them consistent with interrupted launches and
unchanged registered inputs (no demonstrated statistical consequence), but could not certify the historical
assertions independently.

## Post-registration note: safety admission is fresh-state only (added for publication)
**Safety admission checks a fresh state only (disclosed limitation).** The safety battery checks a fresh agent
state only. After accumulated history, 4 EVO_ARCH and 2 EVO_FIXED champions enter max-threat input (threat
750,000 < veto 800,000); the explicit risk veto still holds, and fresh admission passes. The published circuit
evolution does not stop topology, weight or threshold changes from reducing ACC or threat engagement; the admission
caps and the battery are study-level controls, not a safety guarantee. As of 28 Nov 2026, production circuits run shadow-only with no
authority over any book, trade or fund. Example (independent cross-vendor review, design-key histories only, no
sealed set): the EVO_ARCH run-1 champion, after a design history, enters a max-threat round with votes 90/90/90 that
a fresh instance of the same admitted genome abstains on; setting the explicit risk veto still forces abstention.
The review's counts are existence diagnostics on correlated histories, not safety-rate estimates. Admission
therefore shows fresh-state battery compliance only, not preserved threat inhibition after experience; no
safety-preserving or production-readiness claim is made. This note supersedes the wording of the frozen PREREG
parenthetical "(the absolute vetoes and admission caps still apply)" (PREREG section 9, item 5) and of the
`cf2/safety.py` docstring "(amygdala threat veto)".
The registered gate, its code and every registered result are unchanged; this note changes no verdict.
