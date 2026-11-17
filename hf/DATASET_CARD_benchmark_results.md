---
license: cc-by-4.0
pretty_name: AlphaMorph benchmark runs 1-4 (published artefacts; no improvement demonstrated)
tags: [benchmark, negative-results, paper-trading]
size_categories: [n<1K]
---
# Published benchmark artefacts (redacted)

**What it is.** Four stored runs (bench-1, bench-2 x3) of a pre-registered benchmark on growing prefixes of one private observation database (observations up to 62,363 / 66,470 / 76,826 / 93,652). Overall verdict in every run: `NO_IMPROVEMENT`. Class-B paper-executed mean return per closed trade: -6.4% to -11.8%, all 95% intervals below zero.

**Redaction.** Removed before release: aggregates of real project trades (`LIVE_EXECUTED`) and inference-spend fields. The unredacted result hash is recorded in each meta file as attribution (`original_result_hash_attributed`); it cannot be verified from these files. `published_body_sha256` verifies the published file.

**Files.** `bench_run_N.json.gz`, `bench_run_N.meta.json`; `verify_results.py` (code repository).

**Limits.** One launchpad, about five days, a falling market. The benchmark was not re-run for this release; its input database is private. Windows reused across analyses. Circuit and hosted-model policies appear whose code is private. Phantom-shaped closes were not checked in the benchmark replay (CLAIMS limitation 7).

**Not for.** Claims of profitability or of strategy quality beyond "none of these beat its reference here".

**What the benchmark artefacts measure, and what they do not.** The artefacts report outcomes of AlphaMorph paper-trading policies, including policies that follow the decisions of the named models. They do not measure, and must not be read as measuring, the reliability, latency, throughput, availability, price or quality of service of any hosting provider or aggregator, and they do not identify the provider that served any call. `failed_queries` counts applied results that carry no valid model decision (for example malformed output) and `inference_calls` counts calls; neither is a service metric. Model identifiers (for example `mistral-large`) are the strings recorded in the aggregator's catalogue at evaluation time; they do not necessarily establish the exact model snapshot, variant, checkpoint or upstream host. Naming a model does not imply that its provider endorses or is affiliated with this project.
