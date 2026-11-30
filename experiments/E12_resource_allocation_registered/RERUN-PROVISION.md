# AM-0054 — the rerun prohibition and archival reproduction (interpretation; 30 Nov 2026)

Scientific owner: Forge. This is an interpretation, not a change of protocol. PREREG.md (sha256 05db0289…22022, freeze
e87e669) is unchanged. Nothing described here has been executed or authorised for execution.

## 1. Governing provisions (verbatim)
* **PREREG:161-163 (§6), the rerun provision:**
  > "A guard stop or crash ⇒ that stage and the study are INCOMPLETE; no relaunch with a larger budget and no
  > outcome-dependent extra runs; a relaunch with the identical config is allowed only for a stage that never opened a
  > sealed set and is disclosed."
* **PREREG:60 (§2):** "One registered opening per set."
* **PREREG:37-39 (§0, claim rules):**
  > "INVALID/INCOMPLETE suppress every claim, commercial and module word. Artefacts that are not REGISTERED (MINI,
  > REHEARSAL) or come from an exploratory opening never produce a registered conclusion: study_verdict =
  > DIAGNOSTIC_ONLY, mode recorded, commercial suppressed."
* **PREREG:190 (§9):** "One registered search, one confirm, one transfer, one decide, from one frozen commit; …"
* **Enforcement:**
  - `cb1/sealed4.py:85-89`: a second registered opening of a set raises; later openings are only exploratory, and
    each opening appends a row to the authoritative ledger.
  - `acra.py` §9 checks: registered mode refuses an output directory already holding that stage's artefacts.

## 2. What the provisions govern
* **Their object is the registered study's evidence.**
  - §6 restricts relaunches of a *stage* after a crash: who may produce the registered stage artefact, and when.
  - §2 and the sealed4 guard make each set's registered opening single-use.
  - §9 fixes the registered record to one execution per stage.
  - PREREG:37-39 already contemplates non-registered evaluations (exploratory openings, MINI, REHEARSAL) and fixes their
    consequence: they **"never produce a registered conclusion"**.
* **The protocol does not mention post-closure publication or archival verification.** Nothing in it forbids
  disclosing consumed salts (PREREG:58-59 calls the scheme "commit-reveal").
* **Applied to the confirm stage (FINAL, ABL):** it completed and was not crashed, so §6's relaunch clause does not
  reach it. Re-executing it as a *registered* stage is forbidden by §2/§9: one registered opening, one confirm.
* **Applied to the transfer stage:** it crashed after opening SHIFTED. §6 expressly forbids relaunching it ("only for
  a stage that never opened a sealed set"). Any registered or substitute transfer result is excluded.

## 3. Interpretation
An **independent archival reproduction** using consumed salts **is not prohibited**, provided it is neither a
registered stage nor a relaunch. That means all of the following conditions hold. If any one fails, the activity
becomes a prohibited relaunch, an outcome-dependent extra run, or replacement evidence:
* **A1, no registered mode.** It runs outside the registered driver: no `--registered`, no registered identity
  envelope, no write to `results/`, `run/registered/` or the study's decision path.
* **A2, no ledger mutation.**
  - It does not call `sealed4.open_set`, which would append to the authoritative ledger; the ledger stays at its 4
    rows (sha256 9b8dbc5b…).
  - Keys are derived from salts verified against the frozen commitments (`cb1/commitments.py`, sha256(salt)).
  - This is permitted only after the Founder decides to reveal the salts.
* **A3, cannot alter the record.** Its output is a separate verification report. It compares recomputed values with
  the frozen stored values at a tolerance declared **before** execution, and reports MATCH or MISMATCH.
  - It never replaces, amends or supplements any stored number, hypothesis label, gate or verdict.
  - A mismatch is reported as a reproducibility finding, not as a corrected result.
* **A4, same inputs only.**
  - Frozen code: d6d0624 or the path-only adapter (MANIFEST-v2).
  - Frozen champions (`results/registered/champions.json`, sha256 b40ae0b6…).
  - Frozen config, and the same FINAL/ABL keys.
  - No new champions, no new panels or keys, no parameter or budget change, and no extra runs selected after seeing
    outcomes.
* **A5, FINAL/ABL only. SHIFTED is excluded absolutely.**
  - Evaluating the shifted panel would produce, for the first time, the transfer outcome the study never recorded.
  - That is replacement evidence for a crashed, already-opened stage, which §6 forbids in substance even if labelled
    archival.
  - Revealing the SHIFTED salt for commitment verification is a separate question: it permits anyone outside to
    compute the missing transfer outcome. That result would itself be non-registered and DIAGNOSTIC_ONLY under PREREG:37-39,
    and must never be cited as AM-0054 transfer evidence.
* **A6, labelling and authority.** The result is labelled **"ARCHIVAL REPRODUCTION — not a registered stage; cannot
  alter AM-0054's results, hypothesis decisions or official INCOMPLETE verdict"**. It requires:
  - Founder authorisation;
  - a frozen reproduction declaration (inputs, code hash, tolerance, outputs);
  - execution under the CPU guard;
  - disclosure in the R10 record.

  It is not currently authorised.

**Preferred first step (no salts, no keys).** The registered FINAL per-episode tables are now in the errata
evidence (sha256 742fbc2e…). The FINAL-panel statistics H1, H2, H3, H3b, THROUGHPUT, H6 and L can be regenerated by
pure computation from that file and frozen `cf2/stats.py`, without any episode evaluation. This avoids the salt
question entirely for those statistics. H4 and the mechanism groups need the ABL panel, which was never persisted;
reproducing them requires A1–A6.

## 4. Remaining authority
This interpretation is the scientific owner's reading. It is submitted with the errata to the independent closure
review and needs the Founder's acceptance. It authorises nothing by itself.
