# Nightly review · December 2, 2026 (23:44 PST)

Window December 1 07:42:19.675–December 3 07:44:04.026 UTC; last persisted nightly was December 1. December 2 chat progress is not counted as a separate successful nightly. USB verified. [Attempt ledger](../reports/work/NIGHTLY-20261203/window.json).

## What improved
**No verified model improvement this review period.** CPU/MPS optimizer and checkpoint component tests pass, but neither paired fit has completed. No scoreboard update, acceptance or promotion.

## What we learned
T108 is executing the full D2 YOLOX pair (5,728 training / 435 calibration, 100 epochs, seeds 371/372). The loader successor preserved batches and was requalified. Seed 371 r2 saved 71 epochs; seed 372 r2 has 32 saved epochs and is currently running. The eight retained seed-371 checkpoint hashes match its attempt receipt. Hash integrity is not restoration proof. [Qualification](../reports/work/LICENSE667/optimizer-qualification/qualified-cpu-mps-loader/result.json).

## What regressed
Seed 371 r2 failed at the 24-hour timeout. Its last epoch record was at 10.62 hours, leaving roughly 13.4 hours without recorded epoch completion; cause unresolved. The original seed-371 attempt was separately cancelled under Joe’s loader-fix approval. Earlier 14–21-hour estimates are unreliable. NMS-fixed FP32 remains 2.75× Standard latency; float16 fails parity. No new focus/iOS accuracy or abstention evidence.

## What runs next and what each test decides
Let seed 372 continue. P1 Maximum-mini-NUIAK task: diagnose the seed-371 progress gap and qualify pinned checkpoint continuation through T108. The trainer has resume support, but the current adapter does not forward resume inputs. Acceptance: original identity and state retained; corrupt inputs rejected; adapter save/resume equivalence; immutable successor completes the remaining epochs. No new implementation during this review. After both full fits, export/parity and score the same frozen 31-layout benchmark against B by seed and Standard, including S0n, false picks and losses. [Bounded next work](../reports/work/NIGHTLY-20261203/next-batch.json).

## Queue health
Selected YOLOX tranche: **0 ready, 1 running, 1 blocked continuation**; paired scoring is dependent preparation, not an admitted job. Ready duration **0 h**; running completion estimate unknown (about 18.8 h remains under its 24-hour ceiling at cutoff). Global dependent/blocked counts unverified. Health busy, no runner error. Window: **0 h completed, 24.02 h failed, 0.79 h cancelled, 5.16 h running, 18.06 h idle**, non-overlapping wall intervals. No off-plan attempts observed. No jobs released, admitted or continued this pass.

## Blockers and approvals
Seed 371 exhausted its approved ceiling; a continuation needs verified restoration and explicit additional cumulative time/storage approval. Existing permission does not authorize more time. Do not restart it or edit sources used by seed 372. Coordinator tools unavailable and SMB share not mounted; TTR replies not verified. Shipped artifacts and original attempts preserved.

## Priority changes and reasons
Prioritize finishing the paired full-scale experiment and diagnosing the stall over additional generation or short diagnostics. Remove completed head/trainer/admission work from upcoming tasks. Keep the ≤2× latency gate unresolved; do not relax it based on training activity. iOS, HCF and Watch Later stay paused. All results provisional.
