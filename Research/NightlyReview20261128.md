# Nightly review · November 28, 2026

Window November 24 07:47:02.458–November 28 17:21:35.143 UTC, after the last successful nightly. Six attempt IDs and approval timestamps recorded; all belong to TRAIN666. [Ledger](../reports/work/NIGHTLY-20261128/window.json). Results remain provisional unless explicitly accepted as evidence; no model promotion.

## What improved

Full-scale D1 improves equal-app localization precision from **0.236 to 0.438/0.540** on 60 reviewed development cases in 31 layouts across five apps, with Plozz recall regression and seed 371 diagnostic after final-authorization failure. Role accuracy rises 0.494→0.841/0.878; recall intervals overlap. Joe accepted this evidence November 25, not the models. Manifest, score and scorer hashes reverified. [H1](../reports/work/TRAIN666/h1-scoring-31layouts/README.md).

## What we learned

The 31-layout benchmark prerequisite is met. Original NewsTV capture blocker was traced to an app render loop; patched controlled builds and populated media captures supplied reviewed references. Arm A plus S0n adds four correct picks per seed (42→46 and 40→44 of 58), but still has seven wrong selections per seed without a target box: H3 iteration-2 gate fails. D2 Fixture labels omit 10,067 artwork picture boxes; arm P tests that correction at full scale. No result for P is inferred from training completion. [Arm A](../reports/work/TRAIN666/h2-arm-a/README.md).

## What regressed

Arm A misses its detector prediction: same-seed recall changes +1.9/−3.5 points, pictures remain 1/51. Seed 372 loses Swiftfin controls 90→76 and Strimr 58→51. Arm A371 execution failed final authorization on changed compiler code; retained outputs are diagnostic. No new iOS result. TTR interruption QA reports delivered-without-effect and focus-restoration gaps; peer acceptance is unverified.

## What runs next and what each test decides

B371/B372 and P371 completed; their export/checkpoint hashes verify. P372 runs. Next score both B seeds and paired P against same-seed controls on the frozen manifest, with per-app recoveries/losses, picture/cell coverage, S0n wrong picks/abstentions and missing-target failures. **Scoring blocker found:** `score_h2.py` hard-codes original jobs, omits B `-r2`/P and parses seeds from suffix. Recorded a bounded mapping fix; prepared explicit jobs/arms/seeds. No code change during this review. [Next batch](../reports/work/NIGHTLY-20261128/next-scoring-batch.json).

## Queue health

Current health: **1 running**, P372, approximately **3.5 h remaining** using P371 elapsed time. Global ready/dependent/blocked counts and ready duration are unverified: detailed API returned `stale=true`; old counts rejected. Non-overlapping window occupancy: completed execution **45.49 h**, failed **10.16 h**, running **6.55 h**, idle **43.37 h**. Four completed attempts, one failed, one running. No off-plan attempts observed; no jobs released/admitted/continued here. [Artifact checks](../reports/work/NIGHTLY-20261128/artifact-verification.json).

## Blockers and approvals

No new fit approval needed for current work; arm P replacement of unstarted C has recorded approval. New no-focus packet has no saved reviews; existing two-screen evidence is too small for robust no-focus claims. Coordinator replies unavailable this pass; shared peer status is stale, so no acknowledgment claimed. No runner restart.

## Priority changes and reasons

Move from capture repair to scoring completed B/P outputs and verifying missing artwork-label impact. Do not repeat resolved capture checks or fit another gate while target boxes are missing. H2 stays full-scale; H3 reuses its boxes. iOS/HCF/Watch Later remain paused. Catalog B405-298 updated; completed capture items removed from upcoming work.
