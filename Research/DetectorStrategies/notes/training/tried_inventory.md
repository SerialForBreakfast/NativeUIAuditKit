# Inventory of training strategies already tried, planned or rejected in NativeUIAuditKit

Scope: what the local repository says, as of 2026-11-27. All paths are relative to the repository root. Almost every result is marked "provisional" in its source because Joe (the maintainer) has accepted only one scoreboard row (`Research/Scoreboard.md`). Status labels: **shipped**, **tried-rejected**, **tried-inconclusive**, **planned/running**, **proposed-not-run**.

## Q1: Which data strategies were tried, and what happened?

### Takeaway
Scaling data from about 300 screens to about 5,600 rows (D1) was the one lever that clearly helped. Aligning the generator's labels with real apps (whole-cell boxes, platter margins, roles, Rule B) produced the biggest development gains. Broad layout breadth, small fine-tunes and FocusRing crop hard negatives either regressed or gave results within seed noise. Poster/media data plus a few real frames (H2) is the current bet and is running.

### Cited Findings
- **Full-scale D1 (generator `cells6` 4,035 frames + Fixture compositions 1,592 frames, YOLO11n, pretrained, 100 epochs, seeds 371/372). Status: tried, and it is the H1 baseline.** On the 31-layout set its equal-app localization recall is 0.588 and 0.610, against Standard at 0.561. The intervals overlap, and Plozz regresses (62 and 59 of 137, against 85 for Standard). — [Research/Plans/H2Recipe666.md](../../../../Research/Plans/H2Recipe666.md)
- **One-epoch D1 probe.** Originally reported as 378/438 against 103/438 for the shipped model. That was later corrected: the two reports used different manifests, so the comparison does not hold. On a matched replay the probe got 398/460 and Standard 404/460. Equal-app rates were 93.8% for the probe and 77.6% for Standard, but NewsTV contributed 437 of the 460. — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md) (H1 correction section)
- **Generator label alignment (ROLES559, PILLS560, RA557/558). Status: R5 was adopted as a development candidate. It is not promoted.**
  - Moving to 13 functional roles removed tab-text misclassification.
  - Negative platter margins raised NewsTV pill IoU from 0.454 to 0.631. Pill recall went from 27/170 to 169/170, and active focus coverage from 8/21 to 15/21.
  - R5 development results: pills 168/170, focus 18/21, cards 60/60. These screens also guided the tuning. — [Research/ADR-0032-Real-App-Grounded-Tuning-and-Synthetic-Alignment.md](../../../../Research/ADR-0032-Real-App-Grounded-Tuning-and-Synthetic-Alignment.md), [Research/Scoreboard.md](../../../../Research/Scoreboard.md)
- **PILLS560 arms R2 to R4.**
  - R2: pills 160/170, focus 12/21, but it missed 57/102 PIN `textField` slots (R1 missed 5).
  - R3: inconclusive. PIN slots 64/64, but focus fell to 8/21 and tab-label `text` fell from 0.944 to 0.447.
  - R4: "Rule B" was adopted. A `text` box at least 90% inside a `button` box is dropped. — [Research/Plans/Pills560.md](../../../../Research/Plans/Pills560.md)
- **Whole-cell boxes on synthetic data (RA557-13). Status: tried, with a real-app regression.** Synthetic card IoU rose from 0.852 to 0.997, but NewsTV card recall fell from 27 to 12 of 54, and `label` lost 0.049 AP50. The stated cause is low family diversity: for example, `tvOSTopTabBar` had only 4 unique screens out of 200, against 1/153 tab-pill recall. A follow-up asked for at least 150 unique screens per family. — [Research/Plans/RealLikeCells558.md](../../../../Research/Plans/RealLikeCells558.md)
- **Broad layout breadth fine-tunes (BREADTH662). Status: tried and rejected.** Both broad arms lost all 33 previously correct NewsTV buttons. Watch Later rows were +15 for one arm and −10 for the other. Effects were +4.9 points at seed 371 and −0.75 at seed 372. The nightly review says to "stop broad layout-seed expansion and width-only refits on this generator". — [Research/NightlyReview20261115.md](../../../../Research/NightlyReview20261115.md), [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md)
- **Small fine-tunes cause forgetting.** R5 keeps 5/30 Fixture buttons. Standard keeps 14/437 NewsTV buttons. Recommendation: "Train 1 model on the union of the data". — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md)
- **Fixture `batch-v1` (1,287 to 1,392 rows of `media_shelf` and `grid_matrix`). Status: rejected for training.** Its labels are incomplete: unlabelled controls would train as background. 0 rows pass. — [Research/Plans/H2Recipe666.md](../../../../Research/Plans/H2Recipe666.md)
- **Poster/artwork data and real-frame training, D2 (H2 arms A and B). Status: running.**
  - Contents: the `composition:poster_grid` hold-out was released to training (279 unique rows), plus 219 newly captured poster rows (the plan called for about 2,000; capture was interrupted by a TTR Simulator conflict), plus 20 real frames (NewsTV 19, Photo Guessing Game 1). D2 has 5,728 train and 435 calibration rows.
  - Predictions written in advance: equal-app recall at least 0.69, posters at least 50/68, artwork at least 25/51.
  - Stop rule: if arm A gains less than 2 points, the data is not the cause. — [Research/Plans/H2Recipe666.md](../../../../Research/Plans/H2Recipe666.md)
- **App-level real-data split. Status: planned/running.** Training apps are NewsTV, Photo Guessing Game and TVCatalog. Benchmark apps (Swiftfin, Plozz, Strimr, TVSettings, HeadBoard) never enter training. Before 16 November, all real data was evaluation-only ("Training is 100 % synthetic"). — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md)
- **TTR SDK in real open-source apps as a label source. Status: proposed as "the main route for real-app training data".** The SDK reports 23 registered elements per NewsTV snapshot, 2 for Photo Guessing Game and 0 for Swiftfin. — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md) addendum, [Research/NightlyReview20261104.md](../../../../Research/NightlyReview20261104.md)
- **Benchmark-miss-to-recipe loop. Status: proposed.** Misses by class, size and layout become TTR recipe requests. — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md) addendum
- **Hard-negative diversity for FocusRing (ADR-0010). Status: accepted policy.** It requires at least 500 hard-negative pairs in light and high-contrast themes, plus photometric jitter (±10%) and HDMI/compression noise. It was prompted by fdr001 scoring 270/270 with n=0 hard negatives, all from the dark theme. — [Research/ADR-0010-Hard-Negative-Diversity-and-Edge-Case-Induction.md](../../../../Research/ADR-0010-Hard-Negative-Diversity-and-Edge-Case-Induction.md)
- **HARDNEG596 (generator cells and plain-background negatives mixed with native crops, 4 arms, 30 epochs, from fdr001). Status: tried-inconclusive, then paused.**
  - ART599 Programme arm: 7 versus 2 correct at seed 371 and 9 versus 0 at seed 372, but seed 371 lost both shelf successes.
  - Mixed hard-negative arm: 5 and 8.
  - Standard raw-proposal comparisons showed no improvement. — [Research/Plans/HardNeg596.md](../../../../Research/Plans/HardNeg596.md), [Research/ArtworkComparison599.md](../../../../Research/ArtworkComparison599.md)
- **Verified TTR competitor negatives (COMP600). Status: tried-inconclusive, then stopped.**
  - The design swapped 237 unfocused presentations for crops of TTR-observed competitors (912 + 1,608 competitors).
  - Seed 371 recovered 3, lost 2 and added 1 wrong pick. Seed 372 recovered 9 and lost none.
  - The 25 "gained appearances" were 3 controls repeated on 12 screens. Train666 calls this work "trained the wrong model". — [Research/VerifiedCompetitors600.md](../../../../Research/VerifiedCompetitors600.md), [Research/NightlyReview20261116.md](../../../../Research/NightlyReview20261116.md), [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md)
- **Augmentation of focus transition data (FOCUS348). Status: tried, with a rejected trade-off.** Authored-target false changes fell from 587 to 26, but correct movement detections fell from 444 to 372. — [Research/BestPractices.md](../../../../Research/BestPractices.md) (FOCUS348)
- **OHEM (online hard example mining) for iOS Phase 6a detectors.** It was tried and caused an IndexError crash; same-length replacement fixed it. No accuracy result was found. — [Research/BestPractices.md](../../../../Research/BestPractices.md) BP-29
- **Strip tiling for extreme aspect ratios (Create ML objectPrint, iOS).** Before the fix, navigationBar AP was 0.00 and textField AP was 0.00. The fix uses horizontal strips at 22% of image height with 50% overlap, which brings a 16:1 box to about 3.5:1. It was implemented. — [Research/BestPractices.md](../../../../Research/BestPractices.md) BP-26
- **Family-holdout style tests (iOS Phase 6a).** `pageControl` was 97.5% missed on held-out families, and `textField` was matched as `listRow` 314/500 times. Holding out a family tests style, not counts. — [Research/BestPractices.md](../../../../Research/BestPractices.md) BP-32

### Inferences
- These have not been run as a training strategy for the tvOS detector, so a proposal for them would be novel: classic domain randomization beyond the generator's own variation, copy-paste augmentation, style transfer for the tvOS detector, and pseudo-labels from real-app video. Pseudo-labels are listed as "Gated" and need new authority (`TasksBacklog20261109.md` line ~3141).
- Script names (`compose_style210.py`, `train_style210.py`, `artwork204_campaign.py`, `run_augmentation47.py`) show earlier style and artwork campaigns. I did not read their results.

### Gaps
- I did not read the outcomes of STYLE210, ARTWORK204/213 and AUGMENT47.
- H2 arm results are not yet in the repository. The `reports/work/` directory is not present in this checkout.

## Q2: Which model and recipe strategies were tried?

### Takeaway
The detector recipe has been narrow until now: YOLO11n, imgsz 640, mosaic off, `rect=True`, fixed last epoch. Only inference-time resolution changes (960 and 1280) were tested, and they did not help. Weight-space editing, teacher distillation and model merging for FocusRing were tried and rejected. RL and prompt optimization are separate navigation/QA tracks, not perception training.

### Cited Findings
- **Baseline recipe.** `train_detector604.py` uses `mosaic=0`, `fliplr=0`, `mixup=0`, `rect=True` and a fixed last checkpoint. Recent fits used 60 images and 369 labels for 100 epochs. The plan says "this setup memorizes". — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md)
- **Augmentation (H2 arm B). Status: running.** A code review found that arm B adds only mosaic and shuffled square batches (`rect=False`). HSV, scale and translate jitter are already Ultralytics defaults in arm A and D1, and no random crop was added. Arm B takes about 640 s per epoch against 390 s for arm A. — [Research/Plans/H2Recipe666.md](../../../../Research/Plans/H2Recipe666.md)
- **YOLO11n versus YOLO11s (H2 arm C). Status: not submitted.** At about 1,300 s per epoch a fit would take about 36 h, which is over the 86,400 s limit. Joe must choose between adding checkpoint resume and dropping the arm. The plan expects at most 3 points from it. — [Research/Plans/H2Recipe666.md](../../../../Research/Plans/H2Recipe666.md)
- **Earlier iOS Phase 6a runs used YOLO11m.** Run 007 reached best mAP50 0.984 at epoch 39 on synthetic data. — [Research/BestPractices.md](../../../../Research/BestPractices.md) BP-30
- **Resolution: 640 versus 960 and 1280.**
  - Inference at 960 on detectors trained at 640 recovered none of Standard's 33 buttons. Watch Later recovered 0/244 child buttons at both seeds.
  - 1280 training and 2×2 tiles were dropped from H2 because large artwork, not small targets, is the main miss. Objects over 2% of the screen were missed 59 of 135 times.
  - SDK528 "960 versus 1280 geometry" is still an open P1 item. — [Research/NightlyReview20261115.md](../../../../Research/NightlyReview20261115.md), [Research/NightlyReview20261116.md](../../../../Research/NightlyReview20261116.md), [Research/Plans/H2Recipe666.md](../../../../Research/Plans/H2Recipe666.md), [TasksBacklog20261109.md](../../../../TasksBacklog20261109.md)
- **Checkpoint selection.** The plan moves from fixed-last to best epoch on the calibration split. In D2 the calibration rows are D1-only (435), so `best.pt` may not reflect the media gap. Export may always use `best.pt`, even for D1 with `selection: last`; this is unverified. — [Research/Plans/H2Recipe666.md](../../../../Research/Plans/H2Recipe666.md)
  - A retention-only checkpoint choice was shown to fail. FDR-010 kept 18/18 on its retention set every epoch, yet found 3/19 real positives. — [Research/BestPractices.md](../../../../Research/BestPractices.md)
- **Training length.** An earlier 1,800 s time cap truncated runs before convergence. A 12 h hang guard replaced it. — [Research/ADR-0032-Real-App-Grounded-Tuning-and-Synthetic-Alignment.md](../../../../Research/ADR-0032-Real-App-Grounded-Tuning-and-Synthetic-Alignment.md)
- **Taxonomy.** A flat 41-class detector got Run 013 mAP50 0.6322 against Run 009 0.5549 on 13 supported classes. The DS-G8 gate (0.85) was not met. It was replaced by 13 roles and then by 10 contract classes. — [Research/ADR-0014-Hierarchical-Detection-and-OCR-Fusion.md](../../../../Research/ADR-0014-Hierarchical-Detection-and-OCR-Fusion.md), [Research/Plans/Roles559.md](../../../../Research/Plans/Roles559.md)
- **Weight-space programming (WSP, ADR-0033). Status: tried-rejected.**
  - Task-vector blending (α=0.20) on FocusRing gave "10/10 pills" only at a score above 0.01, not at 0.85. That claim was withdrawn.
  - Head projection kept 270/270 legacy crops, but "solves forgetting" was also withdrawn.
  - The four FocusRing surgery arms F0 to F3 (bias +0.5, delta-blend in the classifier only or in conv_head + classifier) all ran, and "none recovers a full-screen selection".
  - The detector initializer comparison "loses 4 controls".
  - Random versus projected detector heads is still open. — [TasksBacklog20261109.md](../../../../TasksBacklog20261109.md) lines 178–285, [Research/MetricClaimsAudit571.md](../../../../Research/MetricClaimsAudit571.md), [Research/NightlyReview20261104.md](../../../../Research/NightlyReview20261104.md), [Research/Plans/WeightSurgeryTrial20261103.md](../../../../Research/Plans/WeightSurgeryTrial20261103.md)
- **Teacher preservation / distillation (TEACHER495/496). Status: rejected.**
  - TEACHER495 got 68 known-box correct selections, against 62 for Standard and 65 for the native fit. It kept all 16 consumer false positives and lost 6 negative successes.
  - TEACHER496 recovered 1 true positive and kept the 16 false positives.
  - Verdict: "Stop this teacher sequence." Comparing rehearsal alone with rehearsal plus distillation is still an open FOCUS373 item. — [Research/Teacher495Results.md](../../../../Research/Teacher495Results.md), [TasksBacklog20261109.md](../../../../TasksBacklog20261109.md)
- **Higher head capacity and frozen context fusion for FocusRing (FOCUS-CONTEXT-04). Status: rejected.**
  - The arms were nonlinear, +geometry and +frozen scene features. None produced an eligible checkpoint, and artwork hits were 0, 1 and 1 of 12.
  - The baseline FDR021 is a frozen MobileNetV3-small with a 577-parameter head: 12/14 frames and 3/288 false positives.
  - "Do not repeat the failed context recipe unchanged." — [Research/ADR-0015-Context-Aware-Focus-Detection.md](../../../../Research/ADR-0015-Context-Aware-Focus-Detection.md), [Research/ADR-Index.md](../../../../Research/ADR-Index.md)
- **BatchNorm-buffer correction (FOCUS583). Status: planned diagnostic.** No result was read. — [Research/Plans/FocusBatchNorm583.md](../../../../Research/Plans/FocusBatchNorm583.md)
- **Quantization.** Only engineering was done: INT8 weight-only linear quantization of an FP16 mlprogram. Palettization was SIGKILLed on YOLO11m. An earlier note says "quantized and FP16 qualification" recovered 16/16 HCF selections with corrected proposals. Quantization was not studied as an accuracy lever. — [Research/BestPractices.md](../../../../Research/BestPractices.md) BP-31, [TasksBacklog20261109.md](../../../../TasksBacklog20261109.md) line ~1487
- **RL (ADR-0031). Status: proposed only, for a separate navigation policy.** It is "documentation only". Demonstrations come first, and simulator RL only if a sequential gap is measured. — [Research/ADR-0031-Reinforcement-Learning-and-TTR-Iteration.md](../../../../Research/ADR-0031-Reinforcement-Learning-and-TTR-Iteration.md)
- **Prompt optimization (ADR-0035, QA666). Status: phases A to C done, as local LLM QA, not perception training.** `gemma4:12b` with a goal planner passed 7 of 8 Settings tasks. The oracle explained 109/109 differences. 40 tasks are frozen. — [Research/ADR-0035-Prompt-Optimization-for-Local-tvOS-QA.md](../../../../Research/ADR-0035-Prompt-Optimization-for-Local-tvOS-QA.md)
- **Foundation-model semantics (ADR-0016). Status: deferred.** It waits until detection exposes a semantic gap. Apple Vision OCR and rectangle tests are diagnostic only; fast OCR gave identical text on 24/24 pairs, which does not prove correctness. The repo contains a historical "24-frame Qwen packet", which is a Fixture set. — [Research/ADR-0016-Evidence-Bound-Foundation-Model-Semantics.md](../../../../Research/ADR-0016-Evidence-Bound-Foundation-Model-Semantics.md), [Research/Vision353Results.md](../../../../Research/Vision353Results.md), [Research/VerifiedCompetitors600.md](../../../../Research/VerifiedCompetitors600.md)
- **Gated, never run:** pretrained-feature and contrastive pretraining, a Siamese architecture, pseudo-labels, RT-DETR, and HCF stages over 1 GPU-hour. — [TasksBacklog20261109.md](../../../../TasksBacklog20261109.md) line ~3141

### Inferences
- These have never been run for the tvOS detector: imgsz 1280 training, tiled training, YOLO11s or larger at full scale, other detector families (RT-DETR is gated), distillation from a large detector or VLM, and VLM pseudo-labelling.

### Gaps
- I found no recorded detector-level distillation, quantization-aware training or test-time augmentation.
- The outcome of the WSP detector-head comparison is not recorded in the files I read.

## Q3: Which focus-detection formulations were tried?

### Takeaway
The crop classifier (FocusRing) at threshold 0.85 has essentially failed on real apps. The comparative selector with a nested-box filter (S0n) is the best formulation so far. A `focused` detector class (arm F) is somewhat worse. The remaining errors are detector misses on media cards, not a selector problem.

### Cited Findings
- **FocusRing v0.1 threshold 0.85. Status: shipped, but it fails.**
  - 0/15 on the REALAPP554 pilot (the only accepted row).
  - 0 to 4 of 36 on dev42, 1/18 on Kanopy, 0/34 on AX-dev.
  - It scores unfocused bright artwork about 1.000 (Sam 1.000 over the focused Alex at 0.996), and gets 0/8 TTR native-truth frames right. — [Research/Scoreboard.md](../../../../Research/Scoreboard.md), [Research/Plans/H3Focus666.md](../../../../Research/Plans/H3Focus666.md), [Research/Plans/HardNeg596.md](../../../../Research/Plans/HardNeg596.md)
- **The detector is the limit for focus.** Shelf focus swaps are 30/30 with supplied boxes and 14/30 with detector boxes. — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md)
- **Comparative selector (Arm B / S0, gate 0.28). Status: integrated in Swift (`ComparativeFocusSelector`).** It got 29/36 on R5 boxes, while FocusRing got 0/36 even with supplied boxes. On AX-dev it is seed-unstable: 23, 24 and 15 of 34. On the 31-layout set S0 gets 0.45 to 0.47 equal-app top-1, with 16 to 22 wrong picks out of 58. — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md), [Research/Plans/H3Focus666.md](../../../../Research/Plans/H3Focus666.md)
- **Arm S, refitting the selector on D1 boxes (S1). Status: contradicted.** S1n has 1 to 2 wrong picks but 14 to 18 abstentions. — [Research/Plans/H3Focus666.md](../../../../Research/Plans/H3Focus666.md)
- **Nested-candidate filter (S0n). Status: best so far, provisional.** It reaches 42 and 40 of 58 with D1 (S0 got 36 and 29). It was designed on AX-dev, so it is optimistic there. — [Research/Plans/H3Focus666.md](../../../../Research/Plans/H3Focus666.md)
- **`focused` as an 11th detector class (arm F, 5,063 rows; unknown-focus rows dropped; `indicator` lost). Status: tried.** It got 33 and 37 of 58, below S0n. — [Research/Plans/H3Focus666.md](../../../../Research/Plans/H3Focus666.md)
- **Wrong-pick gate (arm G). Status: not run, because its stop rule was met.** In 7 of 10 S0n wrong picks (7 of 8 for D1), no detector box covers the focused control. All are media grids or lists. — [Research/Plans/H3Focus666.md](../../../../Research/Plans/H3Focus666.md)
- **Temporal (before/after frame) evidence (TEMPORAL544).** Removing the before-frame lost the focus-movement success for all 3 models on 1 pair, so it is supportive but only n=1 group. FOCUS348 transition augmentation traded false changes for missed movement. Action-level transition scoring is a best practice. — [Research/Temporal544Ablation.md](../../../../Research/Temporal544Ablation.md), [Research/BestPractices.md](../../../../Research/BestPractices.md)
- **ADR-0034 scale cue.** It proposes predicting a cell when focused/unfocused width and height ratios exceed 1.00, using only paired temporal observations. — [Research/ADR-0034-Artwork-Target-Localization-and-Role.md](../../../../Research/ADR-0034-Artwork-Target-Localization-and-Role.md)
- **Stopped focus tracks.** FocusRing crop variants (COMP600, HARDNEG596, Programme) are stopped. — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md) W5

### Inferences
- An end-to-end screen-level focus model beyond arm F, or a temporal model trained at scale, has not been run.

### Gaps
- No-focus false-selection rates are unmeasured: there are only 2 to 9 `known_no_focus` screens, and at least 10 are needed. — [Research/Plans/H3Focus666.md](../../../../Research/Plans/H3Focus666.md)

## Q4: What does the project say causes the synthetic-to-real gap?

### Takeaway
The project's own analysis names several causes: mismatches between generator labels and real-app box rules, low layout diversity, missing media/poster layouts, no real data in training, timid recipes, and forgetting in small fine-tunes. More recently it adds missing boxes on large artwork, and a process that optimized evidence quality instead of the model.

### Cited Findings
- Synthetic holdout mAP is above 0.98, yet NewsTV gets 23/207 (AP50 0.206) and tab pills 1/153. The listed causes are:
  - artwork-only boxes, where real apps box the whole cell;
  - `.scaleEffect` before `.captureFrame` inflating boxes by 6–10%;
  - platter-boundary mismatch (IoU 0.45);
  - the 41-class taxonomy and nested-text conflicts;
  - an 1,800 s training cut-off. — [Research/ADR-0032-Real-App-Grounded-Tuning-and-Synthetic-Alignment.md](../../../../Research/ADR-0032-Real-App-Grounded-Tuning-and-Synthetic-Alignment.md)
- Low per-family variety: `tvOSAlert` has 2 unique screens out of 200, `tvOSTopTabBar` 4. — [Research/Plans/RealLikeCells558.md](../../../../Research/Plans/RealLikeCells558.md)
- D1 "has no poster-grid Fixture layout and no real app". Media misses: posters 31/68, artwork 10/51, bars 0/8, buttons 164/302. "The gap is large artwork, not small targets." — [Research/Plans/H2Recipe666.md](../../../../Research/Plans/H2Recipe666.md)
- Train666 lists: training is 100% synthetic; tiny training sets with augmentation off; small targets shrunk 6× at 640 (although H2 later deprioritized this); label-policy churn moved denominators (114 NewsTV articles changed from cell to button); there is no benchmark; seed noise is larger than the effects. Root cause: "The team optimizes evidence quality per experiment. It does not optimize the model." — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md)
- RESET604 adds that the zero-loss acceptance veto rejected real gains. Example: native selections went from 12/48 to 42/48, and the candidate was rejected for 1 lost legacy case. — [Research/Plans/Reset604.md](../../../../Research/Plans/Reset604.md)
- Coupled confounds: background, content, effect, geometry and label visibility vary together in the existing recipes. FDR-010 gets 75% synthetic macro recall but 0/32 on artwork and 0/3 on real buttons and tabs. — [Research/BestPractices.md](../../../../Research/BestPractices.md)
- Reliable TTR labels do not remove the gap. Shipped Standard finds 14/437 NewsTV buttons. — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md) addendum

### Inferences
- The project treats coverage and realism, not label accuracy, as the current limit: "The limit moves from label quality to coverage and realism."

### Gaps
- No quantified domain-shift analysis (feature or embedding distance between synthetic and real) was found.

## Q5: Which ideas are explicitly proposed but not yet run?

### Takeaway
These are proposed in the repository but not yet run: TVBench v1 with a noise floor, the remaining W4 grid arms (1280, tiles, YOLO11s), TTR-SDK real-app training frames, a 3-arm TTR-native comparison, the benchmark-miss recipe loop, WSP detector-head projection, rehearsal versus distillation, RL, foundation-model semantics, and the gated items (pseudo-labels, contrastive pretraining, Siamese, RT-DETR).

### Cited Findings
- **TVBench v1.** 150 layout-distinct screens, at least 8 sources, a 3-seed noise floor and a minimum detectable effect. Status: 0 of 150 screens labelled, sealed set at 0/100. — [Research/Scoreboard.md](../../../../Research/Scoreboard.md), [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md)
- **W4 grid.** imgsz 1280 and 2×2 tiled training with Core ML latency checks, YOLO11s, and best-epoch selection. 1280 and tiles are deferred unless arm A shows a small-object gap. — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md), [Research/Plans/H2Recipe666.md](../../../../Research/Plans/H2Recipe666.md)
- **First TTR-native fit, 3 arms.** TTR synthetic only, TTR synthetic plus SDK real-app frames, and the D1 baseline. — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md) addendum
- **Earlier E track.** E1 real-screen error taxonomy, E2 640 versus 1280 inference, E3 diversity versus volume fine-tune, E4 capture-artifact augmentation. — [TasksBacklog20261109.md](../../../../TasksBacklog20261109.md) ~line 3140
- **FOCUS373 open items.** Conflict-aware updates, rehearsal versus distillation, and uniform versus failure-targeted generation at equal budget. — [TasksBacklog20261109.md](../../../../TasksBacklog20261109.md)
- **ADR-0014.** Hierarchical detection with OCR fusion, as a proposed experiment. The OCR fusion policy exists only as an inference-time association rule. ADR-Index says "Add OCR only where retained errors justify its cost." — [Research/ADR-0014-Hierarchical-Detection-and-OCR-Fusion.md](../../../../Research/ADR-0014-Hierarchical-Detection-and-OCR-Fusion.md), [Research/OCRFusionPolicy.md](../../../../Research/OCRFusionPolicy.md), [Research/ADR-Index.md](../../../../Research/ADR-Index.md)
- **ADR-0020.** Prompt-rendered (generated) focus effects are kept as a stretch proposal, not a substitute for native evidence. — [Research/ADR-0020-Procedural-Focus-Rendering-Feasibility.md](../../../../Research/ADR-0020-Procedural-Focus-Rendering-Feasibility.md)
- **ADR-0022.** Screen context needs a measured failure first. **ADR-0024.** Opt-in model feedback reuses TTR receipts. — [Research/ADR-Index.md](../../../../Research/ADR-Index.md)
- **Capture of no-focus screens** (video playback, launch, loading) for the benchmark. — [Research/Plans/H3Focus666.md](../../../../Research/Plans/H3Focus666.md)
- **Process constraints any new proposal must meet:**
  - at most 3 active hypotheses (H1, H2, H3);
  - an `expectedScoreboardChange` stated before the run;
  - no decision below 30 independent layouts;
  - lost cases are listed but are not a veto. — [Research/Plans/Train666.md](../../../../Research/Plans/Train666.md)

### Inferences
- A novel proposal should avoid repeating: crop-classifier hard-negative and competitor variants, inference-only resolution changes, broad layout-seed expansion, small domain fine-tunes, teacher-preservation weight and seed sweeps, WSP FocusRing edits, and frozen context-fusion heads.

### Gaps
- The `Research/ExperimentLog.md`, `Research/CurrentState.md` and `reports/work/*` files that the plans cite are not in this checkout, so per-arm details (for example the H2 fit outcomes and arm F localization recall) could not be checked.
