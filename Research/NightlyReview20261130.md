# Nightly review · November 29, 2026 (23:43 PST)

Window November 29 07:44:16.430–November 30 07:43:01.113 UTC. Mounted USB verified. No runner attempts overlap this window; no new off-plan admissions observed. Existing diagnostic scoring occurred outside the runner and is not counted as training occupancy. [Ledger](../reports/work/NIGHTLY-20261130/window.json).

## What improved

**No verified model improvement this review period.** The authorized best-versus-last diagnostic completed for eight existing fits; all eight saved Core ML exports match their prediction pins and all reports use 60 cases / 31 layouts. No model or selection rule accepted. [Verified readback](../reports/work/NIGHTLY-20261130/last-epoch-readback.json).

## What we learned

Checkpoint selection does not explain the H2 failure: seven of eight recall changes are at most 1.3 points. D1 seed 372 rises 61.0→64.4%, but seed 371 falls 58.8→58.1%; no paired gain. A372 comparative focus rises 44→47 correct of 58, while A371 stays 46; both remain provisional, and A371 retains its failed-authorization diagnostic status. [Diagnostic report](../reports/work/TRAIN666/h2-lastpt/README.md).

## What regressed

Last-epoch B371 focus falls 37→35 correct, wrong picks rise 11→13; P371 falls 44→42 correct and P372 adds a wrong pick (9→10). All eight S0n runs falsely select on one of the same two known-no-focus cases. B/P conclusions do not change. No new iOS findings; iOS/HCF/Watch Later stay paused.

## What runs next and what each test decides

Existing H2 B+D2p design asks whether added picture labels help under B’s mosaic recipe; H3 saved-box role diagnostic separates eligibility from ranking. New LICENSE667 proposes YOLOX under H2, comparing a different detector implementation against B; it is plan-only, not a fourth hypothesis or an admitted fit. Do not infer license clearance from the proposal. No additional experiment preparation after the drift threshold below. Reuse these designs rather than another epoch sweep.

## Queue health

Runner active/waiting, **0 running**. Global ready/dependent/blocked counts and ready duration remain **unknown** because the sole detailed readiness read is stale. No jobs released/admitted/continued. Window: **0 h completed execution, 0 h failed execution, 23.98 h runner idle**. Last completed attempt ended **34.59 h** before this review. No restart of the active runner.

## Blockers and approvals

The Model Improvement Loop’s “more than 1 day without a running fit” drift sign is met. Stop new work and request Joe’s priority: proceed toward the existing B+D2p comparison, or prioritize the proposed YOLOX arm under H2. This is not approval of unspecified fits. B+D2p still needs matched-input/source verification and exact-job approval. YOLOX needs source/weight download authority, implementation/parity validation and exact probe/fit approval (2 fits, proposed 24 h/8 GiB each; probe separate). No new TTR delivery appeared in the mounted directory after November 24; coordinator acknowledgment remains unverified. [YOLOX plan](Plans/PermissiveDetector667.md).

## Priority changes and reasons

Retire checkpoint-choice investigation as a primary explanation. Keep detector coverage and role errors ahead of selector retraining. Escalate the prolonged idle period instead of adding filler diagnostics. Catalog and Tasks updated with the same unresolved decisions; shipped models, benchmark membership and paused tracks unchanged.
