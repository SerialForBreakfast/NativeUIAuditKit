# LICENSE667 — YOLOX test: a tvOS detector without AGPL code or weights (plan, 2026-11-29, not admitted)

Owner: Maximum-mini-NUIAK. Joe, in chat, 2026-11-29: "Plan YOLOX spike".
Asked before that: "Is there an alternative to our training pipeline so that NUIAK can be packaged in a closed source app?"
Status: plan only. No download, install, fit or admission has started. Steps that need Joe's approval are listed under [Approvals needed](#approvals-needed).
This plan is technical evidence, not legal advice. Joe gets legal advice before a closed-source release.

## 1. Why

- The shipped and candidate tvOS detectors are Ultralytics YOLO11n. Ultralytics 8.4.124 and the `yolo11n.pt` start weights are AGPL-3.0, and the export metadata records AGPL-3.0 ([LicensingArchitecture](../LicensingArchitecture.md)).
- The NUIAK Swift code is MIT. FocusRing is a MobileNetV4 written in this repository and trained from scratch. Its weight licence is not recorded yet.
- So the detector is the only part that blocks a closed-source app. The other option is an Ultralytics Enterprise licence. Only Joe can ask for that quote.

## 2. Question and hypothesis row

Question: does a YOLOX detector with an Apache-2.0 licence, trained on the same data, score within seed noise of YOLO11n on the 31-layout benchmark?
- Row: H2 ("a real recipe ... beats H1"). The H2 scope already includes a change of architecture (YOLO11s, arm C). This test is H2 arm X. It adds no fourth row.
- If Joe wants a separate row, a row must close first (TRAIN666 rule). This is Joe's decision.
- Paired control: H2 arm B of the same seed. Arm B is the best detector so far (recall 0.616 / 0.671, precision 0.603 / 0.675) and also uses mosaic training.

## 3. Licence rules for this arm (written before any work)

1. Do not copy or adapt any Ultralytics code into the new trainer, data loader, augmentation or exporter. Write them from the YOLOX source, the PyTorch and coremltools documents, and this repository's own non-Ultralytics code.
2. Do not import `ultralytics` in the training or export path of this arm. The scorer (`scripts/tvbench.py`) is a development tool that is not shipped, so it stays unchanged.
3. Do not start from `yolo11n.pt` or any weights trained with Ultralytics. Do not use labels or distillation targets that come from an Ultralytics model.
4. Start weights: the YOLOX COCO weights from the official YOLOX release (Apache-2.0). Record the URL, size and SHA-256.
5. Vendor only the YOLOX model and loss files into `scripts/yolox_vendor/`, as for `focus_ring_backbone.py` (BP-47). Keep the Apache-2.0 licence text, the copyright headers and a NOTICE file with the source commit.
6. The YOLO text label format and the membership files are data formats, not Ultralytics code, so they stay.

## 4. Fixed inputs

| Item | Value |
|---|---|
| Membership | `reports/work/TRAIN666/membership/d2-v1` (5,728 train + 435 calibration rows), the same as arms A and B |
| Classes | the 10 D2 contract classes, the same order as arm B |
| Input | 640 × 640, centered letterbox with gray 114, as `NativeUIDetectionRequest` and `tvbench.py` do |
| Seeds | 371 and 372 |
| Benchmark | `reports/work/TRAIN666/h1-scoring-31layouts/manifest-31layouts.json` (60 cases, 31 layouts, 5 apps) |
| Scoring | `scripts/tvbench.py eval --conf 0.25 --roles --focusring` and S0n focus (`reports/work/TRAIN666/h2-arm-a/s0n.py`), unchanged |

## 5. Core ML contract (from the Swift code and the scorer)

The YOLOX package must give the same interface as the current packages, so that Swift and `tvbench.py` need no change:
- Inputs: `image` (640 × 640 color image), `iouThreshold` (double), `confidenceThreshold` (double).
- Outputs: `confidence` (N × 10) and `coordinates` (N × 4, normalized center x, center y, width, height).
- A Core ML pipeline: the YOLOX network, a decode step, then the Core ML `NonMaximumSuppression` model. Class names go in the model metadata.
- Preprocessing: YOLOX 0.2 and later expects BGR pixels from 0 to 255 with no normalization. Set the Core ML image input to BGR and scale 1. Check this in step 0.

## 6. Steps

| Step | Work | Time (estimate) |
|---|---|---|
| 0a | Get YOLOX source with Git at a pinned commit (approval 1). Read its licence and the model, head and loss code. Vendor the needed files (rule 5). | 1 h |
| 0b | Get the YOLOX-Nano and YOLOX-Tiny COCO weights (approval 2). Load them into the vendored model. | 0.5 h |
| 0c | Write `scripts/export_yolox_coreml.py` (section 5). Export the COCO YOLOX-Tiny model. Check that PyTorch and Core ML agree on 20 D2 calibration images (not benchmark images): boxes within 1 px and scores within 0.01 after NMS. Run `scripts/coreml_parity562.py` and an offline Swift load check. | 2–3 h |
| 0d | Measure the Core ML time per 640 frame for YOLOX-Nano, YOLOX-Tiny and Standard on this Mac. | 0.5 h |
| 1 | Write `scripts/train_yolox667.py`: load the membership with `detector_training419.prepare` output, letterbox, HSV and mosaic (written for this arm), fixed epochs, EMA, last epoch saved, a weight file saved at each 10 epochs. Add offline tests. Connect it to the queue as a new template next to T107 (with `scripts/hcf_templates395.py`). | 4–6 h |
| 1b | 1-epoch time probe on the runner, 1 seed, for YOLOX-Tiny. Use it to choose Tiny or Nano so that 100 epochs fit inside 86,400 s. It is a time probe, not a result. | about 1 h runner |
| 2 | 2 fits: the chosen size, 100 epochs (the last 15 without mosaic), seeds 371 and 372. Log both in `Research/ExperimentLog.md` before start. | from 1b; rough estimate 12–30 h per fit |
| 3 | Export both fits (step 0c tool). Score with section 4 scoring. Compare with arm B of the same seed. 1 short report. | 1 h |

Slow steps: the 2 fits. My work before the fits: about 8–11 h. The fit time is uncertain until step 1b. YOLOX-Tiny has about 2 times the compute of YOLO11n at 640 (published figures), so a Tiny fit can take more than 24 h. If it does, use Nano or ask Joe for an EXTENSION408 restart. Do not shorten the epochs or the data.

## 7. Expected change and decision rule (written before admission)

Published COCO figures (from memory; check them in step 0a): YOLOX-Nano 25.8 AP, YOLOX-Tiny 32.8 AP, YOLO11n 39.5 AP. So I expect YOLOX to be a little weaker than arm B.
Prediction, against arm B of the same seed on the 31 layouts:
- equal-app recall from 0 to 3 points lower;
- equal-app precision no more than 0.05 lower;
- role accuracy no more than 0.05 lower;
- Core ML time per frame no more than 2 times Standard.

Outcomes:
- **Supported (YOLOX can replace YOLO11n):** all 4 lines hold at both seeds.
- **Contradicted:** recall more than 3 points below arm B at both seeds, or Core ML conversion fails parity in step 0c.
- **Inconclusive:** the seeds disagree.
- **Regression lines (report, not a veto):** each app more than 3 points below arm B, and S0n focus correct and wrong against arm B.
- Also report media pictures and cells, and the H2 targets (recall 0.69 and so on). YOLOX is not expected to meet them. This test is about parity, not about the H2 targets.

If YOLOX is contradicted, the next candidate is D-FINE-N or DEIM-N (Apache-2.0, stronger published COCO figures). Their attention layers need a Core ML conversion check first. That is a separate plan and needs its own approval.

## 8. What this test does not decide

- It does not ship a model. Metrics approval and promotion stay separate (AGENTS.md, 2026-11-04).
- It does not change arms A, B or P, or any baseline.
- It does not settle the legal question. The weights come from COCO images, so their licence terms also need review.
- FocusRing still needs its own weight licence record before a closed-source release.

## Approvals needed

1. Download the YOLOX source with Git from `https://github.com/Megvii-BaseDetection/YOLOX` at 1 pinned commit, into `third_party/YOLOX` (project-local, not committed). No `pip install`. If a missing Python package is needed, I stop and ask.
2. Download the official YOLOX-Nano and YOLOX-Tiny COCO weights (about 8 MB and 40 MB) from the YOLOX GitHub release into `NativeUITrainer/yolox/`. Record size and SHA-256.
3. Admit H2 arm X: step 1b (1 time probe), then 2 fits of the chosen size (seeds 371 and 372), each with a limit of 86,400 s and 8 GiB.
4. Joe's choice: run arm X under the H2 row (my recommendation), or close a row first and add a new row.

## Priority decision — 2026-11-30

Joe selected “Yolox” in response to the nightly B+D2p versus YOLOX priority choice. Proceed with YOLOX preparation under H2 arm X; B+D2p is deferred. This resolves the prolonged-idle priority escalation. The choice does not itself authorize the separately listed downloads or exact probe/training jobs. Qualify source/weight provenance and Core ML parity before training admission; preserve the 31-layout benchmark and baseline exports.

## Acquisition readback — 2026-11-30

Joe approved the source and Nano/Tiny weight downloads ("Yes"). Source acquired at `6ddff4824372906469a7fae2dc3206c7aa4bbaee`; official 0.1.1rc0 weights saved with size/SHA-256 receipts. [Receipt](../../reports/work/LICENSE667/acquisition/receipt.json). No package installation or training. Upstream import currently fails on missing `tabulate`; `loguru` is also absent and directly imported by the head. Request only those two dependencies first; do not install the full requirements list. Upstream preprocessing uses top-left padding, unlike the planned centered NUIAK letterbox; the conversion/parity check must explicitly use a consistent transform. Published Nano/Tiny COCO figures are at 416 input, not our planned 640.

## Dependency/load check — 2026-11-30

Joe approved installing tabulate and loguru. Installed versions 0.10.0 and 0.8.0 respectively. Both official checkpoints strictly load; Nano (912,159 parameters) and Tiny (5,055,855) return finite [1,8400,85] outputs on a constant 640x640 CPU input. No accuracy claim, Core ML parity result, or training run follows from this smoke test. [Receipt](../../reports/work/LICENSE667/acquisition/model-load-check.json). Next: conversion/parity and runtime checks.

## Initial conversion result — November 30, 2026

Nano/Tiny pass 20-image calibration parity and native Swift load checks. Initial float32 exports fail the ≤2× runtime goal: Tiny 3.36× and Nano 2.70× Standard on the same Mac. Next: optimized export qualification and ten-role head checks; no fit admitted. [Evidence](../../reports/work/LICENSE667/conversion/README.md).

## Export optimization result — November 30, 2026

Nano float32 ML Program passes 20-image calibration parity and native Swift load, with matched median 4.053 ms versus Standard 2.068 ms (1.96×). This narrowly passes the desktop gate, not sustained tvOS qualification. Tiny is 3.83×. Generic float16 and upstream-fused float16 fail parity; stop those variants. Carry Nano float32 forward to ten-role head qualification; training stays unadmitted. [Evidence](../../reports/work/LICENSE667/optimization/README.md).

## Core AI diagnostic — December 1, 2026

Joe requests a bounded Core AI comparison against Nano FP32 on the same 20 calibration images, with parity before latency. This remains H2 arm X preparation. Keep the ten-role qualification independent.

Use the acquired Nano checkpoint, the existing centered BGR preprocessing, and the exact image IDs and hashes from conversion-program32/nano/parity-ALL.json. Preserve all 80 COCO classes for this compiler comparison. Compare all raw outputs against PyTorch and the passing Core ML FP32 export. Require coordinate error <= 1 source-input pixel, score error <= 0.01, and no unmatched post-NMS detections. Use existing class-aware NMS at confidence 0.25 and IoU 0.30. Save full raw outputs for each image. No latency result unless all 20 pass. If parity passes, measure both raw-network and common-NMS elapsed time with matched input/output materialization; report this separately from the existing Core ML pipeline timing.

Dependencies are isolated in reports/work/LICENSE667/coreai-comparison/python-packages; do not modify the training environment. Apple documents Core AI availability on tvOS 27.0. The installed AppleTVOS27.0 SDK contains CoreAI.framework and its arm64 tvOS Swift interface. This establishes API availability, not physical Apple TV runtime qualification. No model promotion or new fits.

### December 1 diagnostic result

OS Core AI passes all 20 images and 48 post-NMS matches. Serial raw inference is 11.642 ms versus Core ML FP32 6.174 ms. It provides no speed gain in this Python diagnostic. Core AI is available in the tvOS 27 SDK, and import type-check passes. Physical runtime is untested. Keep the Core ML baseline. [Core AI evidence](../../reports/work/LICENSE667/coreai-comparison/README.md).

Ten-role initialization, CPU parity and Swift loading pass. ALL-compute raw outputs pass, but the assembled NMS pipeline drops all 60 expected matches. This blocks automatic-hardware deployment qualification, not independent trainer preparation. No fits are admitted. [Ten-role evidence](../../reports/work/LICENSE667/ten-role/README.md).

### Automatic-compute correction — December 1

The ten-role export now materializes FP32 arrays through an identity network before native NMS. ALL and CPU each pass 20/20 calibration images with all 60 matches. The existing 80-class model retains all 48 matches. Native Swift automatic-compute prediction and threshold behavior pass. Original packages remain untouched. Controlled latency requires remeasurement; no trained accuracy claim follows. [Correction](../../reports/work/LICENSE667/ten-role-nms-fix/README.md).

### Trainer preparation — December 1

The independent trainer preparation validates all 5,728 training and 435 calibration images. Four offline tests pass. The implementation includes the loss/optimizer/scheduler/EMA loop and epoch-boundary checkpoints, but no optimizer step has run. Runner integration, execution and resume qualification, a timing probe, and exact fit approval remain outstanding. The declared augmentation is quadrant mosaic with HSV, not upstream random-center mosaic. Record that distinction in the eventual matched experiment. [Preparation evidence](../../reports/work/LICENSE667/trainer-preparation/README.md).

### Optimizer, runner and runtime preparation — December 1

CPU optimizer/checkpoint components qualify on actual batch-8 D2 inputs. Two updates match one update plus save/restore and the second update exactly for model, EMA and optimizer state. Five corrupted checkpoint cases are rejected. This is not a complete epoch or queue-level continuation test.

MPS reaches backward after device-aware dtype adapters, but deterministic index_put_with_accumulate_mps is unsupported. Strict determinism remains enabled. Prepare CPU jobs only.

T108 and its runner adapter are implemented. Four compiler/adapter tests and five trainer tests pass. Both exact CPU job drafts compile: train666-h2x-yoloxnano-d2-e100-s371-cpu and train666-h2x-yoloxnano-d2-e100-s372-cpu. Each requests 100 epochs, batch 8, full D2, 24 hours and 8 GiB. They are not registered or approved. Requested limits differ explicitly from compiler defaults. Full-epoch timing is unknown; a two-update extrapolation is not duration qualification. [Jobs](../../reports/work/LICENSE667/runner-preparation/README.md).

The corrected ten-role export measures 6.233 ms versus Standard 2.266 ms (2.75x) in the matched desktop timing pass. The existing <=2x gate remains unmet. No performance or model acceptance follows from prepared jobs. [Latency](../../reports/work/LICENSE667/nms-latency/README.md).

### Float16 export and MPS training — December 1 (Maximum-mini-NUIAK; Joe: "Continue with the YOLOX plan")

- Float16: 2 `max_pool` ops (SPP 9 and 13) ran on the CPU and split the Neural Engine graph. Cascaded pool-5 ops are exact (difference 0.0) and put all ops on the Neural Engine: 2.75 ms, about 1.2× Standard.
- But float16 fails parity: worst edge 95 px, worst score 0.15, 9 unmatched detections. PyTorch float16 drifts the same way, so the cause is the network numerics, not Core ML. A float32 decode does not help.
- Reference: the YOLO11n float16 export also breaks the 1 px / 0.01 rule (5.0 px, 0.020) but loses 0 detections. The rule is stricter than the shipped path; YOLOX float16 fails a YOLO11-level rule too.
- Decision: keep float32 (2.75×). Recheck float16 with the trained weights after a fit. The ≤ 2× gate stays unmet; Joe decides gate or report line. [Float16 evidence](../../reports/work/LICENSE667/mixed-precision/README.md).
- MPS: the 3 mask selections in `get_losses` now use `masked_select` (MPS only, exact values). Strict determinism stays on. CPU and MPS requalify (exact resume, 5 corrupt cases rejected). MPS is about 0.5–0.6 s per update against about 1 s on CPU: about 10–12 h per fit instead of about 20 h. [MPS evidence](../../reports/work/LICENSE667/mps-mask-fix/README.md).
- The CPU drafts are superseded, because their receipt binds the previous adapter hash. New unregistered drafts: `train666-h2x-yoloxnano-d2-e100-s371-mps` and `-s372-mps` (86,400 s, 8 GiB each). [Drafts](../../reports/work/LICENSE667/runner-preparation-mps/jobs.json).
- Still needed from Joe before any fit: approval of the 2 exact MPS jobs (or a timing probe first), and the latency decision.

### Admission and time overrun — December 1

- Joe in chat: "Approve both fits". Record `reports/work/user-approvals/license667-h2x-mps-fits-20261201.json`. Both specs submitted and approved (canonical 0e5fb380…, 4a1b0874…); limit records 86,400 s and 8 GiB written with `research_extensions.record_limits`. The dashboard server was not running; I started it once with `--priority-task LICENSE667`. Its runner first stopped with `execution_time_limit` (no limit record yet); after the records, `start-all` started `-s371-mps` at 17:28 PST.
- Overrun: epoch 1 took 1,378 s (about 1.9 s per update), not the estimated 6–7 min. Cause: `DataLoader(num_workers=0)` decodes 32 PNG images per mosaic batch in 1 thread; my 0.5 s per update came from pre-loaded batches. Estimate: about 35 h for 100 epochs, so the fit stops at the 86,400 s limit near epoch 60 and fails as incomplete. Seed 372 has the same loader.
- Samples are seeded per (seed, epoch, index), so loader workers would not change the samples. A fix needs a code change, requalification and new exact specs. Cancelling the running job needs Joe.

### Loader fix and restart — December 1

- Joe in chat: "Cancel and fix". Record `reports/work/user-approvals/license667-h2x-cancel-loader-fix-20261201.json`. `-s371-mps` cancelled (attempt kept); `-s372-mps` approval revoked.
- Change: `train_yolox667.epoch_loader` with 6 worker processes. Test: 0 and 2 workers give identical batches (mosaic and non-mosaic epochs). Loader: mosaic batch 1.08 → 0.19 s. Requalified CPU and MPS (`qualified-cpu-mps-loader`, trainer 2b6a0857…), same losses as before. [Measurements](../../reports/work/LICENSE667/loader-fix/measure.json).
- Successors `train666-h2x-yoloxnano-d2-e100-s371-mps-r2` and `-s372-mps-r2` submitted, approved, limits recorded (86,400 s, 8 GiB). `-s371-mps-r2` started 18:32 PST.
- Epoch 1 took 800 s (the cancelled run: 1,378 s), with the same training loss 5.955896909676451, so the batches are the same in production. Estimate: about 14–21 h per fit, inside the 86,400 s limit. If epochs stay near 800 s, the margin is about 3 h.

### Seed 372 result and seed 371 rerun — December 3

- Joe in chat: "You are approved to finishi this ..." Record `reports/work/user-approvals/license667-h2x-finish-20261203.json`.
- `-s372-mps-r2` complete (13.7 h). Against arm B s372 on the 31 layouts (provisional): recall 0.642 against 0.671 (−2.9, inside the rule), precision 0.595 against 0.675 (−0.080, outside), role accuracy 0.854 against 0.824 (inside), media cells 60 / 68 (best of all models), S0n 38 / 13 against 44 / 9. Latency still 2.75× (untrained timing).
- `-s371-mps-r2` made no progress after epoch 71 and timed out. Fix: 600 s loader timeout and epoch retry from the last epoch checkpoint (at most 3), test for the stalled-worker error, requalified (`qualified-cpu-mps-hangfix`). Successor `-s371-mps-r3` started 19:45 PST.
- Outcome waits for seed 371. Comparison and licence report: [comparison-and-licensing.md](../../reports/work/LICENSE667/comparison-and-licensing.md).
