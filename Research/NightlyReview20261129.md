# Nightly review · November 28, 2026 (23:44 PST)

Window November 28 17:21:35.143–November 29 07:44:16.430 UTC. One carried-over attempt completed: `train666-h2p-d2p-e100-s372/1`; no new off-plan attempts. [Window ledger](../reports/work/NIGHTLY-20261129/window.json). Scoring results below were already reported in chat; this review reconciles them, not a second experiment.

## What improved

B’s mosaic/square-batch treatment improves equal-app localization precision from A’s **45.2/43.4% to 60.3/67.5%** on the same 31 development layouts across five apps, with role accuracy losses, 57/36 lost control appearances versus A, and diagnostic A371 as one control. Recall is 61.6/67.1%. **No verified model improvement this review period.** Here “improvement” means a candidate clearing the paired model gates: neither B nor P does; the precision gain is a narrower measured result. No release qualification or acceptance. [Paired evidence](../reports/work/TRAIN666/h3-iteration-2/bp-20261128/README.md).

## What we learned

Explicit job/seed mapping repaired; all four B/P exports scored on identical 60 cases. D1 selector reproduction is exact. B locates 19/23 of 51 media pictures but correctly names only 0/1 as picture; most become cells. More boxes alone do not fix focus. P372 completed and its export hashes reverify. Saved fit records say best-epoch selection, contradicting a recent plan note. Annotation reliability does not establish transfer.

## What regressed

P recall 56.0/54.6% versus A 60.7/57.5%; its label-only correction misses the prediction. Comparative focus B: **37/44 correct, 11/9 wrong, 10/5 abstain** of 58; P: **44/36, 9/9, 5/13**. All four falsely pick Strimr Movies and abstain on Settings Balance (only two no-focus cases). Most wrong picks lack an eligible target box. No new iOS result; iOS/HCF/Watch Later remain paused.

## What runs next and what each test decides

Reuse prepared H3 role-oracle diagnostic to distinguish wrong role eligibility from ranking on unchanged boxes. Prepare B+D2p to test whether picture labels help under the mosaic recipe; reuse B controls only with matching training closure. Native mixed artwork/button coverage addresses documented losses. All remain within H2/H3; no filler or new hypothesis. [Prepared batch](../reports/work/NIGHTLY-20261129/next-batch.json).

## Queue health

Live runner is active and waiting, **0 running**. Global ready/dependent/blocked counts and ready duration are **unknown**: `/api/state` again reports stale data; it is not used as current evidence. This pass: **0 jobs released/admitted/continued**, 0 verified executable hours added. Planned B+D2p: about 25.4 h, dependency- and approval-bound. Window occupancy: completed execution **3.77 h**, failed **0 h**, idle **10.61 h**, no overlapping double-counting. No restart.

## Blockers and approvals

B+D2p exact fits are not approved; label ownership and matched closure must be resolved before a concrete admission request. No-focus review remains limited. No new TTR reply found in the mounted delivery/receipt locations (latest delivery November 24); coordinator messaging unavailable, so no acknowledgment claimed. Readiness freshness remains a bounded dashboard-owner issue, not permission to restart its service.

## Priority changes and reasons

Stop scaling P alone. Prioritize the cheap role-eligibility diagnostic and B+D2p preparation because B’s localized artwork is mostly given the wrong role. Keep button losses explicit. Defer selector retraining while missing focused-target boxes dominate. Reuse completed scoring; no repeated narrow runs. Tasks/catalog reconciled; models and benchmark unchanged.
