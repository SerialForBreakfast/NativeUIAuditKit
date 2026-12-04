# Nightly review · November 30, 2026 (23:42 PST)

Window November 30 07:43:01.113–December 1 07:42:19.675 UTC. USB mounted and active checkout verified. No runner attempts overlap the window; no new off-plan runner attempts observed. Export diagnostics were performed outside the runner and are not training occupancy. [Ledger](../reports/work/NIGHTLY-20261201/window.json).

## What improved

**No verified model improvement this review period.** Export representation improves Nano median inference from **5.596 ms to 4.053 ms** on the same 20 calibration images, with no post-NMS mismatches; this is a provisional conversion/runtime result, not UI accuracy or a trained model gain. Standard is 2.068 ms, so Nano narrowly meets the 2× desktop gate (1.96×). Five retained export/parity hashes and the timing artifact reverify. [Evidence](../reports/work/LICENSE667/optimization/README.md).

## What we learned

Both float32 ML Programs pass all 20 calibration frames and native Swift loading. The selected Nano export still has an 80-class COCO head; the planned ten-role interface and trained accuracy are unqualified. The ~0.08 ms margin below twice Standard is narrow. These calibration images are not independent real-app release evidence. No acceptance/promotion occurred.

## What regressed

Generic float16 fails every frame’s strict parity checks; Nano reaches 66.9 px edge error and 0.141 score error, and upstream layer fusion does not fix it. Float16 is slower; Tiny float32 ML Program is 3.83× Standard. Stop these export variants. No new focus accuracy, false-pick, abstention or iOS result; prior benchmark failures remain unresolved.

## What runs next and what each test decides

Joe selected YOLOX under H2 on November 30; no renewed priority choice needed. Existing sequence: qualify Nano’s ten-role head and transfer policy on the same calibration pixels; implement the independent trainer/queue adapter; prepare the bounded time probe and paired full-scale fits against B. Require the normal ten-role loader, parity ≤1 px/0.01 and matched runtime; structural tests cannot claim accuracy. Existing D2 membership, held-out benchmark and seeds 371/372 remain fixed. [Plan](Plans/PermissiveDetector667.md).

## Queue health

Runner active/waiting, **0 running**. Global ready/dependent/blocked counts and ready duration are **unverified**: detailed readiness is still stale. Current YOLOX sequence: 0 admitted runnable jobs; three dependent preparation stages (head, trainer/adapter, exact-job admission). No jobs released/admitted/continued; 0 verified ready execution hours added. Window occupancy: **0 h completed execution, 0 h failed execution, 23.99 h idle**. Last fit completed 58.58 h ago. No active-runner restart.

## Blockers and approvals

Source, weights and the two dependencies are approved and complete; completed items removed from current acquisition blockers. Training time remains unmeasured; proposed two-fit ceilings are not admission authority. Maximum-mini-NUIAK owns ten-role qualification and independent trainer/adapter implementation; acceptance and exact requirements already in LICENSE667. The long idle period remains visible, but Joe’s priority decision resolved the choice: it does not authorize unspecified fits. Coordinator replies are unavailable; mounted delivery freshness checked separately, no acknowledgment inferred.

## Priority changes and reasons

Carry Nano float32 forward; defer B+D2p as Joe directed. Stop float16/fusion and repeated epoch sweeps. Prioritize getting the ten-role model through the existing loader and a reviewable full-scale training specification. Do not fill the queue with small diagnostics. iOS/HCF/Watch Later remain paused; shipped models and benchmark unchanged.
