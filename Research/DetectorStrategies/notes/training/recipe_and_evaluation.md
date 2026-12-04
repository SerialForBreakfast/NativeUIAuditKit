# Training recipe, data process and evaluation strategies for small YOLO detectors with few real labels

Research-session caveat: web *search* worked, but direct page fetches to arxiv.org and docs.ultralytics.com were blocked by this session's network allowlist. Findings below come from search-result extracts of the cited pages (primary sources wherever possible). Numbers should be re-checked against the full papers before they are quoted in a final report. Items from 2025–2026 are marked **[2025]** / **[2026]**.

## 1. Fine-tuning strategies: two-stage synthetic to real, freezing, mixing ratios, LR, EMA/SWA/soups

### Takeaway
The best-supported recipe is to pretrain on synthetic data, then fine-tune on the small real set at a low LR, while keeping some synthetic data in the mix. A few real images help a lot, and the best synthetic:real ratio depends on the detector and data, so tune it on a validation set. Checkpoint averaging (SWA) gives about +1 AP on COCO across detectors, YOLOv3 included. It is a cheap way to reduce dependence on which checkpoint or seed you happen to pick.

### Cited Findings
- In an analysis of synthetic data for detection (DIMO-based experiments, 2022), fine-tuning a synthetic-trained network on real images beat mixing the two datasets in one training run. A small number of real images already made a significant difference. Fine-tuning retrained the whole network at LR 0.0001. — [Analysis of Training Object Detection Models with Synthetic Data, arXiv 2211.16066 (2022)](https://arxiv.org/pdf/2211.16066)
- The same study found that adding a small number of real images to the synthetic set boosted performance, and gains kept growing up to about a 5:1 synthetic:real ratio. — [arXiv 2211.16066](https://arxiv.org/pdf/2211.16066)
- "How much real data do we actually need" (2019): mixing in only 5% of the real dataset gave performance similar to using all the real data, with peak performance near a 1:1 real:synthetic ratio (search-extract summary; the full paper was not fetched). — [arXiv 1907.07061 (2019)](https://arxiv.org/pdf/1907.07061)
- An older study (2014) found that the best ratio depends on the algorithm: about 100 synthetic per real image for AdaBoost, 50 for DPM, and 15–20 for a CNN. It recommends choosing the ratio on a validation set, because too many synthetic images can "drown out" the real ones. — [On Rendering Synthetic Images for Training an Object Detector, arXiv 1411.7911](https://arxiv.org/pdf/1411.7911)
- A literature review notes a scientific gap on how many synthetic images to use for training detectors. — [arXiv 2211.16066](https://arxiv.org/pdf/2211.16066)
- UI-specific: **DreamStruct [2024]** generates synthetic slide and UI screenshots, pretrains on them, then fine-tunes on real data. Its synthetic-trained models beat those trained on human-annotated data in mAP, and gains leveled off at about 2x the size of the human-annotated set. — [DreamStruct, arXiv 2410.00201](https://arxiv.org/pdf/2410.00201)
- UI-specific caution: **Explorer [2025]** reports that fine-tuning from generic GUI datasets (VINS, a 7k-website set) does not reliably help. Training from scratch often beat fine-tuning, depending on how closely the target GUI's appearance matched the pretraining data. — [Explorer: Robust Collection of Interactable GUI Elements, arXiv 2504.09352](https://arxiv.org/pdf/2504.09352)
- WebUI (2023) pretrains an element detector on web screenshots and fine-tunes on a smaller mobile dataset, with gains from the transfer. — [WebUI, arXiv 2301.13280](https://arxiv.org/pdf/2301.13280)
- Ultralytics `freeze` argument: it freezes the first N layers (int) or the listed layer indices (list), which reduces the number of trainable parameters. The fine-tuning guide shows `model.train(data=..., epochs=50, freeze=10)` and a two-stage pattern: freeze the backbone and train the neck and head first, then unfreeze. — [Ultralytics fine-tuning guide](https://docs.ultralytics.com/guides/finetuning-guide); [Ultralytics cfg reference](https://docs.ultralytics.com/cfg/)
- The legacy YOLOv5 guide says that after a frozen run you can start a new run from the frozen model's best.pt without freezing to fine-tune the whole network, "typically with a lower learning rate". In YOLOv5, `freeze=N` freezes all modules before index N. — [Ultralytics YOLOv5 transfer learning with frozen layers](https://docs.ultralytics.com/yolov5/tutorials/transfer_learning_with_frozen_layers)
- No Ultralytics doc found here recommends a specific number of frozen layers for very small datasets. — [Ultralytics fine-tuning guide](https://docs.ultralytics.com/guides/finetuning-guide)
- **SWA Object Detection (Zhang, Wang, Dayoub, Sünderhauf, Dec 2020):** training a detector for 12 extra epochs with a cyclical LR and averaging the 12 checkpoints improves COCO by about 1.0 AP for Mask R-CNN, Faster R-CNN, RetinaNet, FCOS, YOLOv3 and VFNet. VFNetX went from 52.2 to 53.4 AP (+1.2). Code: github.com/hyz-xmaster/swa_object_detection. — [arXiv 2012.12645](https://arxiv.org/abs/2012.12645); [GitHub](https://github.com/hyz-xmaster/swa_object_detection)
- **Model Soups (Wortsman et al., 2022):** averaging the weights of models fine-tuned from the same pretrained start with different hyperparameters often improves accuracy and robustness, at no extra inference or memory cost (unlike an ensemble). — [arXiv 2203.05482](https://arxiv.org/abs/2203.05482)
- **MonoSoup [2026]** notes that soups need several good checkpoints, which is often impractical, and proposes a single-checkpoint alternative. It is not a detection study. — [arXiv 2602.09689](https://arxiv.org/pdf/2602.09689v1)
- No study was found that tests model soups or averaging across seeds on YOLO specifically. Ultralytics' glossary pages describe soups for YOLO but give no benchmark numbers (vendor content). — [Ultralytics glossary: model soups](https://www.ultralytics.com/glossary/model-soups)

### Inferences
- Concrete recipe to test (one arm each, under the evaluation protocol in section 5):
  - (a) Use the current synthetic model as stage 1.
  - (b) Stage 2: fine-tune on real frames plus a synthetic replay subset at about 5:1 to 1:1 synthetic:real per batch, by oversampling real frames (duplicate the image list entries in the Ultralytics data YAML).
  - (c) Use a low LR (for example lr0 about 1/10 of stage 1) for a short schedule (tens of epochs). Training only on 20 real frames would overfit.
- Freezing: with about 20 real frames, freezing the backbone (YOLO11 backbone is roughly layers 0–10; verify in the model YAML) in stage 2 limits drift away from the synthetic features. Explorer's result suggests checking both frozen and unfrozen variants rather than assuming one is better.
- SWA or soup across the 2 seeds: averaging seeds trained from the same stage-1 init (the "soup" condition is a shared pretrained start) is cheap, needs no retraining, and directly targets seed disagreement. Averaging the last N epoch checkpoints of one run is the SWA analogue. Recompute BatchNorm statistics, or use the EMA weights, after averaging.
  - This is an unverified engineering step. Ultralytics already keeps an EMA of weights in its trainer, so SWA's extra gain on top of EMA may be smaller than +1 AP.
- Seed models trained from different random inits (not a shared fine-tune start) will probably not average well. Soups need a shared basin.

### Gaps
- No primary source found for YOLO-specific stage-2 LR or epoch counts with fewer than 50 real images.
- No published result for EMA versus SWA on top of Ultralytics EMA.
- The 1907.07061 numbers (5% real, 1:1 peak) come from a search extract only; the original was not fetched.

## 2. Active learning for object detection: criteria, label efficiency, labelling cost

### Takeaway
Hybrid uncertainty-then-diversity selection (PPAL, NORIS, Elezi et al.) consistently beats random sampling on VOC and COCO. Reported savings go up to about 82% of labelling cost in the best case. For screenshots, diversity across apps and layouts probably matters as much as uncertainty, because the benchmark is clustered by app.

### Cited Findings
- **PPAL (Plug and Play Active Learning; Yang, Huang, Crowley, 2022/2024):**
  - It is a two-stage method: uncertainty-based sampling first, then diversity-based sampling with a modified k-means++ over object-level features.
  - It needs no change to the detector architecture or training pipeline, so it can be applied to YOLO.
  - It was evaluated on COCO and VOC with several detectors; code is public.
  - [arXiv 2211.11612](https://arxiv.org/html/2211.11612v2)
- **Elezi et al., "Not All Labels Are Equal" (2021/2022):** combines uncertainty and robustness, plus auto-labeling to limit distribution drift. It reports up to a 7.7% mAP gain, or up to an 82% cut in labelling cost, on VOC07+12 and COCO. — [arXiv 2106.11921](https://arxiv.org/pdf/2106.11921)
- **NORIS (2023):** a hybrid method that defines diversity with object-level detector features rather than whole-image features, to avoid selecting redundant images. — [arXiv 2307.08414](https://arxiv.org/pdf/2307.08414)
- **ALBench (2022):** existing AL detection methods use different evaluation paradigms and are not directly comparable. ALBench standardises an incremental pipeline (small seed set, then iterative selection). — [arXiv 2207.13339](https://ar5iv.labs.arxiv.org/html/2207.13339)
- **Portable Active Learning (PAL) [2026]:** matches or beats PPAL while PPAL uses on average about 20.7% more annotations (snippet-level; verify). — [arXiv 2605.10349](https://arxiv.org/pdf/2605.10349)
- **[2026] Controlled AL benchmark (IJACSA):** benchmarks PPAL with YOLOv8n on class-imbalanced waste detection against Random, Rarity-Aware and Entropy strategies, at 5–20% labelled-image budgets. This is the closest YOLO-n-scale AL evidence found. — [IJACSA Vol 17 No 10 Paper 123](https://thesai.org/Downloads/Volume17No10/Paper_123-A_Controlled_Benchmark_of_Active_Learning_Strategies.pdf)
- **Performance-guided Reinforced AL for detection [2026]** exists as a newer direction (details not extracted). — [arXiv 2601.15688](https://arxiv.org/html/2601.15688)
- **Sbeyti et al. [2025]:** a detector-agnostic object-similarity metric (OSS) for evaluating and comparing AL strategies, using only labelled object crops. — [arXiv 2508.19906](https://arxiv.org/html/2508.19906v1)

### Inferences
- A practical criterion for this project:
  1. Run the current model on a pool of unlabelled real screenshots.
  2. Score each image by (i) the mean or max of 1 − |2p − 1| over predictions near the confidence threshold, (ii) disagreement between the 2 seeds (a free committee: boxes found by one seed but not the other, or with IoU < 0.5), and (iii) the count of large-region predictions with intermediate confidence, which targets the weak poster/artwork band.
  3. Then pick diverse images with k-means++ over image embeddings (for example the backbone's pooled features), with a cap per app. This is a PPAL-style two-stage selection.
- Seed disagreement is a measured, existing signal here ("seeds disagree a lot"). Using it as a query-by-committee score turns a problem into a selection tool.
- Labelling cost: with model pre-labels, the human corrects boxes instead of drawing them. Elezi et al.'s auto-labeling idea supports this. No source here gave minutes per screenshot.

### Gaps
- No UI-screenshot active-learning study found.
- No YOLO-specific percentage of label savings was extracted (the IJACSA paper's tables were not read).
- No source on human labelling time per box for UI elements.

## 3. Loss/assignment changes for large-object recall; imgsz; P6; class imbalance

### Takeaway
Evidence for large-object fixes in YOLO11 is thin. The documented levers are:
- a P6 (stride-64) head for extra-large objects, documented in YOLOv5; no YOLO11 P6 config was confirmed;
- the TAL assigner hyperparameters (topk 13, alpha 1.0, beta 6.0 per the Ultralytics reference);
- repeat-factor sampling for scarce classes.

All need empirical testing.

### Cited Findings
- YOLOv5 maintainers: standard models output P3 (stride 8, small objects) to P5 (stride 32, large). The P6 output at stride 64 is "intended for extra-large objects". P6 models do best at imgsz 1280 but can run down to 64 with decreasing accuracy. The backbone is extended to P6 and the PANet head goes back up to P6. — [ultralytics/yolov5 issue #2110](https://github.com/ultralytics/yolov5/issues/2110)
- The official YOLO11 docs found cover only the n/s/m/l/x detect variants at 640. No YOLO11 P6 YAML was confirmed. — [Ultralytics YOLO11 docs](https://docs.ultralytics.com/models/yolo11/)
- Ultralytics `TaskAlignedAssigner`:
  - defaults topk=13, alpha=1.0, beta=6.0;
  - alignment metric = cls_score^alpha × IoU^beta, with the top-k anchors kept per ground truth;
  - anchors claimed by more than one ground truth are resolved (multi-GT filtering).
  - [Ultralytics reference: utils/tal](https://docs.ultralytics.com/reference/utils/tal)
- A CSDN blog claims YOLOv8 ships with alpha 0.5 and beta 6.0. This conflicts with the official reference (alpha 1.0). It also advises lowering beta slightly for low small-object recall, with no experimental evidence. — [CSDN blog](https://damodev.csdn.net/6aa3cd1a1a35784c8420fbce.html)
- **Repeat Factor Sampling (LVIS, Gupta et al., 2019):**
  - per-category repeat factor r_c = max(1, sqrt(t/f_c)), where f_c is the fraction of images containing category c;
  - per-image factor r_i = max over the image's categories of r_c;
  - result: overall AP +2.2 at a small cost to frequent classes (−0.6 AP_f).
  - Class-aware sampling raised rare AP from 3.2 to 8.5 but hurt overall AP, so RFS was the better trade-off.
  - [LVIS, arXiv 1908.03195](https://arxiv.org/pdf/1908.03195)
- Instance-aware RFS (2023) extends RFS by counting instances as well as images. — [arXiv 2305.08069](https://ar5iv.labs.arxiv.org/html/2305.08069)
- Seesaw Loss reports +6.0 AP over a random sampler and +2.1 AP over RFS with Mask R-CNN on LVIS. Loss-based remedies can add on top of RFS. — [Seesaw Loss, arXiv 2008.10032](https://arxiv.org/pdf/2008.10032v4)

### Inferences
- Large objects (more than 2% of the screen) at 640 px should already map to P5 (stride 32). For full-width hero posters, a 640×360 letterboxed 16:9 frame gives the largest objects receptive-field limits rather than resolution limits. A P6 head or a larger imgsz is a plausible but unverified fix.
  - Cheaper first checks: does recall loss come from the assigner (too few positive anchors per large ground truth because topk=13 is spread across levels) or from NMS or confidence?
  - Diagnose by logging, per ground truth, how many anchors are assigned, by size band.
- For posters and artwork (a visually diverse, textured class that synthetic data probably renders poorly), RFS at the image level is easy in Ultralytics: duplicate image paths in the train list in proportion to r_i. No code change is needed.
- Increasing topk (for example 13 → 20) and lowering beta raises the number of positives for large ground truths. This is cheap to try, but no published YOLO evidence was found.
- Mosaic and scale augmentation crop or shrink large objects. `close_mosaic` (switching mosaic off for the last epochs) and limiting `scale` are relevant knobs. These are Ultralytics args; their effect on large-object recall here is unverified.

### Gaps
- No paper found that measures large-object recall versus TAL topk/beta or P6 in YOLOv8/11.
- No confirmed YOLO11-P6 config.
- The Ultralytics box/cls/dfl loss-weight defaults were not verified in this session.

## 4. Label quality: incomplete labels (unlabelled controls trained as background)

### Takeaway
Missing annotations penalise the classifier because unlabelled objects become negatives. The "sparsely annotated object detection" literature shows that soft-sampling or ignore strategies and pseudo-positive mining recover most of the loss. Soft Sampling found only about a 5% mAP drop after removing 30% of annotations.

### Cited Findings
- **SparseDet (Suri et al., 2022/2023):** standard training assumes exhaustive annotations, so missing objects are wrongly treated as background. It uses pseudo-positive mining, benchmarked by deleting annotations from COCO and VOC. — [arXiv 2201.04620](https://arxiv.org/pdf/2201.04620)
- **Soft Sampling (Wu et al., 2018):** after dropping 30% of annotations, mAP dropped by only about 5%. The method down-weights the gradients of negatives by their overlap with positives. — [arXiv 1806.06986](https://ar5iv.labs.arxiv.org/html/1806.06986)
- **Niitani et al. (2019):** use co-occurrence logic and pseudo-labeling for missing annotations. Rambhatla et al. recast the problem as region-level semi-supervised detection. — [arXiv 1811.10862](https://arxiv.org/pdf/1811.10862); [arXiv 2201.04620v1](https://arxiv.org/abs/2201.04620v1)
- **Bernhard & Schubert (2022):** a teacher-student framework with a correction module for imprecise and missing annotations (remote sensing). — [arXiv 2210.12989](https://arxiv.org/pdf/2210.12989)

### Inferences
- Cheapest version in Ultralytics without changing the loss: mask, inpaint or blur unlabelled control regions in the real frames so they no longer act as background evidence. Or crop real frames to fully labelled regions.
- Second option: pseudo-label the real frames with the current model or an ensemble (for example both seeds, keeping boxes above high confidence that both agree on), then have a human verify. This follows the SparseDet and teacher-student pattern.
- A true ignore region needs a custom loss mask in `v8DetectionLoss`: zero the classification BCE for anchors whose centre falls inside an ignore box. This is a modest code change, not supported out of the box (inferred; no Ultralytics docs found).
- Because the synthetic data is presumably fully labelled, label incompleteness matters mainly in the about 20 real frames. Those frames carry outsized weight when oversampled, so the problem gets worse under section 1's oversampling. Fix the labels before oversampling.

### Gaps
- No missing-label method validated on YOLO or on UI data.
- No Ultralytics-native ignore-region support confirmed.

## 5. Evaluation with tiny benchmarks: cluster bootstrap, paired tests, seeds, sequential testing, sample size

### Takeaway
With 31 layouts from about 5 apps:
- resample at the app (cluster) level, or hierarchically (apps, then layouts within apps);
- compare arms paired on the same images;
- use permutation tests rather than parametric tests;
- treat any difference smaller than about 2x the seed-to-seed SD as noise.

Three seeds can badly understate variance; use 5 or more if variance itself matters.

### Cited Findings
- ILSVRC computed per-method confidence intervals by bootstrap: resampling N test images with replacement from the N available. — [ILSVRC, arXiv 1409.0575](https://arxiv.org/pdf/1409.0575)
- Bootstrapping 100 subsets of 30% of a validation set showed overlapping mAP distributions across detectors, so rankings can flip depending on the test set. — [arXiv 2501.09456](https://arxiv.org/pdf/2501.09456)
- Permutation tests suit mAP comparisons because, unlike most tests, they do not assume a distribution for the test statistic. — [Attribute CNNs for Word Spotting, arXiv 1712.07487](https://arxiv.org/pdf/1712.07487)
- Clustered data:
  - Cluster and hierarchical bootstraps give proper coverage for repeated-measures data (AUC example). — [PMC10728486](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10728486/)
  - **[2026]** A hierarchical bootstrap samples clusters, then items within clusters. The cluster-only version is less conservative; the hierarchical one also captures within-cluster variation. — [arXiv 2606.26422](https://arxiv.org/pdf/2606.26422)
  - **[2026]** A cluster-robust sandwich variance estimator handles CIs and paired comparisons of metrics under clustering. — [arXiv 2606.03656](https://arxiv.org/html/2606.03656)
  - **[2026]** Row-level resampling of correlated rows reproduces the variance understatement of row-level testing. — [arXiv 2607.21356](https://arxiv.org/pdf/2607.21356)
- **[2026]** Equivalence testing and run-count design for stochastic ML experiments: which levels to resample depends on the assumed data model and study design. — [arXiv 2610.23700](https://arxiv.org/pdf/2610.23700)
- Seed variance in detection:
  - **[2026]** A YOLO11n study reports a seed SD of 0.69 pp mAP50. Going from 3 to 5 seeds raised one per-class SD estimate 8x (to 0.0245), so 3-seed estimates can badly understate variance. — [arXiv 2608.20663](https://arxiv.org/pdf/2608.20663)
  - **[2026]** A remote-sensing YOLO variant reports SD 0.34 pp mAP50 over 3 seeds. — [arXiv 2609.10156](https://arxiv.org/pdf/2609.10156)
  - On COCO, SD was 0.06–0.15 AP over 3 seeds (per search extract). — [arXiv 2512.17514](https://arxiv.org/pdf/2512.17514)
- **[2024]** Fixed-seed runs show significantly lower variance than random-seed runs (p = 0.031 validation, 0.041 test, 20 runs per group). Fixing seeds understates true variability. — [GeoAI Reproducibility, arXiv 2404.10108](https://arxiv.org/pdf/2404.10108)
- Sim2real detection: training stochasticity and synthetic-generation seeds cause deviations of comparable size. — [arXiv 2208.04171](https://arxiv.org/pdf/2208.04171)
- **[2026]** Heuristic: a difference that excludes zero under bootstrap but is smaller than about 2x the seed-to-seed SD should not be reported as a finding. The authors say this factor is not calibrated. — [arXiv 2608.30835](https://arxiv.org/pdf/2608.30835)
- **[2026]** With 3 seeds there are few degrees of freedom to estimate the SD of paired differences. — [arXiv 2606.01896](https://arxiv.org/pdf/2606.01896)
- **[2026]** A non-significant result means insufficient evidence at the current sample size, not equivalence. — [arXiv 2604.10766](https://arxiv.org/pdf/2604.10766)

### Inferences
- Recommended protocol for this benchmark:
  1. Use recall per object as the base unit, aggregated per layout, and resample apps (5 clusters) and then layouts within apps. With only 5 apps a cluster bootstrap is very coarse, so also report leave-one-app-out results.
  2. Make arm comparisons paired: same images, compute delta-recall per layout, then bootstrap or permute the deltas at the app level. Pairing removes the large between-layout variance that drives wide unpaired CIs.
  3. Treat seeds as a second random factor: average arms over seeds before taking differences, and report the seed SD of the delta. Two seeds per arm give an unusable SD estimate; prefer 3–5 short-schedule seeds over 2 long ones where that is affordable.
  4. Make decisions with a pre-stated minimum effect (for example ≥3 pp recall) plus an equivalence or "no-regress" margin, rather than significance alone.
- Rough sample-size reasoning (binomial, unverified): if per-object recall is about 0.7, a ±5 pp 95% CI needs about 320 independent objects. Objects within a layout and app are correlated, so the effective n is much lower. 31 layouts from 5 apps cannot reliably resolve differences of a few points. Growing the benchmark in number of apps matters more than layouts per app.
- Sequential testing: given 8–36 h fits, evaluate arms on a fixed paired benchmark and stop early only with a pre-registered rule, for example a sequential probability ratio test or a Bonferroni split (0.05 divided by the number of looks). No detection-specific sequential-testing source was found.

### Gaps
- No detection-specific power analysis or "minimum test-set size" recommendation was found.
- No published method for sequential A/B testing of detector checkpoints.

## 6. Training speed on Apple MPS; alternatives (MLX, Create ML)

### Takeaway
PyTorch-MPS YOLO training is widely reported as slow, with poor GPU utilisation, and AMP on MPS is unreliable or gets disabled. A pure-MLX YOLO port **[2026]** reports about 2x faster inference than PyTorch-MPS and "significantly faster" training (vendor-reported, AGPL). Create ML's detector is a YOLOv2-based full network, or a head-only transfer-learning model. It is not a drop-in replacement for YOLO11.

### Cited Findings
- Reports of slow YOLO training on M3 Max: poor GPU utilisation, much faster on NVIDIA. Trying Python and torch versions (including nightly), batch sizes 4–32, and worker counts did not help; the thread closed without a fix. — [Apple Community thread 256057418](https://discussions.apple.com/thread/256057418)
- An M1 Pro user found YOLO MPS training "reaaallly slow". — [Apple Developer Forums 756252](https://developer.apple.com/forums/thread/756252)
- MPS can be slower than CPU because of MPS↔CPU data-transfer overhead. — [Apple Developer Forums 735997](https://developer.apple.com/forums/thread/735997); [PyTorch forum: dataloader slows on MPS](https://discuss.pytorch.org/t/dataloader-slows-down-when-training-with-mac-mps/196185)
- Ultralytics docs: Apple-silicon training uses `device='mps'`. — [Ultralytics train docs](https://docs.ultralytics.com/modes/train)
- Ultralytics release notes mention opt-in `torch.compile` with up to about 30% faster training, and broader MPS device support. MPS-specific speedups were not stated. — [Ultralytics v8.3.204 release](https://community.ultralytics.com/t/new-release-ultralytics-v8-3-204/1522); [v8.3.196](https://community.ultralytics.com/t/new-release-ultralytics-v8-3-196/1447)
- AMP: Ultralytics enables AMP by default and disables it automatically if a pre-training check finds that mixed precision diverges from full precision. If losses are NaN, train with `amp=False` (ROCm guide). — [Ultralytics AMD integration docs](https://docs.ultralytics.com/integrations/amd)
- A YOLOv5 forum thread shows the MPS AMP check failing and AMP being disabled. — [yolov5 issue #7908 mirror](https://github.imc.re/ultralytics/yolov5/issues/7908)
- NaN or Inf losses on MPS have been reported; many were fixed in newer PyTorch releases. — [PyTorch forum](https://discuss.pytorch.org/t/loss-becomes-nan-or-inf-when-using-mps/164774)
- The PyTorch MPS backend needs macOS 14+ for current stable PyTorch (per the search extract, 2.11.0). — [Apple: Accelerated PyTorch training on Mac](https://developer.apple.com/metal/pytorch)
- **yolo-mlx [2026] (webAI):**
  - a pure-MLX port of Ultralytics YOLO26 that supports training;
  - yolo26n inference at 170.6 FPS versus 82.6 FPS on PyTorch MPS (2.07x), and up to 3.56x versus CPU;
  - training "significantly faster" than MPS, with numbers only in charts;
  - tested on M4 Pro, macOS 26.3.1, Python 3.14.3; MLX ≥0.30.3,<0.31; AGPL-3.0.
  - Vendor-reported, not independently verified.
  - [PyPI yolo-mlx](https://pypi.org/project/yolo-mlx/); [webAI blog](https://www.webai.com/blog/running-yolo26-natively-on-apple-silicon-with-mlx)
- Create ML:
  - The full-network detector is based on YOLOv2 and has been the default since 2019; a model is about 65 MB (33 MB quantized).
  - The transfer-learning mode trains only a head on the OS-shipped "object print" backbone (about 7 MB model). Apple says it "does well with as few as 80 training examples per class".
  - [Apple Tech Talk 10155](https://developer.apple.com/videos/play/tech-talks/10155/)
- A user reports Create ML object-detection training not using the GPU or MPS. — [Apple Developer Forums 806521](https://developer.apple.com/forums/thread/806521)

### Inferences
- Biggest wall-clock wins are probably workflow changes, not backend changes:
  - (a) Run stage-2 fine-tunes (short, small data) instead of 100-epoch full fits for each arm.
  - (b) Use `cache='ram'` (or disk) so JPEG decoding and augmentation on CPU do not starve MPS.
  - (c) Benchmark `workers` and batch size once with a profiling run.
  - (d) Shorten the 6k synthetic schedule and use SWA or EMA over the final epochs.
- These Ultralytics args exist, but MPS-specific speedup numbers were not found. Profile GPU utilisation in Activity Monitor or powermetrics first.
- Rented cloud CUDA GPUs would probably cut 8–36 h fits to around 1 h for YOLO11n on 6k images (inference, not sourced). This may be the most cost-effective fix if the data can leave the Mac.
- yolo-mlx targets YOLO26, not YOLO11. Switching changes the architecture as well as the backend, which confounds comparisons. Treat it as a separate arm, and check its AGPL licence.
- Create ML (YOLOv2-based) is very unlikely to beat YOLO11n on recall. Its transfer-learning mode is head-only and fits the very-few-labels regime, but its features are generic natural-image features.

### Gaps
- No Ultralytics GitHub issue was found quantifying YOLO11 MPS versus CPU speed.
- No independent yolo-mlx training benchmark.
- No confirmation of the current Ultralytics AMP behaviour on MPS (whether it is forced off) for YOLO11.
- arxiv.org and docs.ultralytics.com could not be fetched directly in this session; the allowlist would need updating for full-text verification.
