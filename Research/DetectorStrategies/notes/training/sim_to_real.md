# Closing the synthetic-to-real gap for a YOLO11 tvOS/iOS UI detector

Method note: the session's network blocked direct fetches of arxiv.org, so most figures below come from search-result snippets of the primary papers (arXiv abstracts, CVF open-access pages, official GitHub READMEs), not from reading the full PDFs. Where snippets disagreed or were incomplete, this is flagged. All "Inferences" are my reasoning, not sourced fact.

## Q1. Semi-supervised / self-training detection (Unbiased Teacher, Soft Teacher, Efficient Teacher, Consistent-Teacher, YOLO pseudo-labelling): gains with few labels, class-imbalance pitfalls

### Takeaway
Teacher-student SSOD gives the largest gains when labels are scarce: about +9 to +14 AP at 1–10% of COCO labels for YOLOv5l with Efficient Teacher, and about +10 mAP over supervised for Unbiased Teacher at 0.5–2% labels. With full labels the gain shrinks to about +1 to +1.5 AP. Efficient Teacher is the only mature framework built for YOLO (v5/v6/v7/v8/YOLOX), but it is not Ultralytics-native. Class imbalance is the main known failure mode, and focal-style losses or soft confidence weighting are the standard fixes.

### Cited Findings
- **Efficient Teacher** (Xu et al., Alibaba; arXiv 2302.07577, 2023) is SSOD built for one-stage anchor-based YOLOv5. The official repo supports supervised and semi-supervised training for YOLOv5, YOLOX, YOLOv6, YOLOv7 and YOLOv8 — [arXiv](https://arxiv.org/abs/2302.07577v3); [GitHub](https://github.com/baibaidedongdong/efficientteacher)
- Efficient Teacher README, YOLOv5l on COCO-standard: 10% labels goes from 28.45 to 37.9 AP; 1% labels goes from 9.91 to 23.8 AP. COCO-additional (full train2017 plus unlabeled2017): YOLOv5l 49.00 to 50.45 AP (+1.45), YOLOv5s 37.2 to 38.1, YOLOv5m 45.4 to 46.4. The README figures were not cross-checked against the paper's tables — [GitHub](https://github.com/becauseofai/efficientteacher); [arXiv PDF](https://arxiv.org/pdf/2302.07577)
- **Unbiased Teacher** (Liu et al., ICLR 2021) argues that class imbalance in detection biases pseudo-labels and causes overfitting, and that adding those labels makes it worse. Its fix is an EMA teacher plus Focal loss. It reports +6.8 mAP over the prior state of the art at 1% COCO, and about +10 mAP over the supervised baseline at 0.5/1/2% labels. The authors say more balanced pseudo-labels also help minority classes — [arXiv](https://arxiv.org/pdf/2102.09480.pdf); [ICLR](https://iclr.cc/virtual/2021/poster/2757)
- **Soft Teacher** (Xu et al., Microsoft; arXiv 2106.09018, ICCV 2021) weights the classification loss of each unlabeled box by the teacher's score, and uses box jittering to pick reliable pseudo-boxes for regression. On full COCO plus unlabeled data it lifts a 40.9 mAP baseline to 44.5 — [arXiv](https://arxiv.org/pdf/2106.09018)
- **Consistent-Teacher** (Wang et al., CVPR 2023) reaches 40.0 mAP with R50 at 10% COCO, about 3 mAP above earlier pseudo-label baselines. In the ablation, a RetinaNet Mean Teacher at 35.5 rises to 40.0. With 100% labels plus unlabeled data it reaches 47.7 (an earlier preprint said 47.2). The code is MMDetection-based — [CVF](https://openaccess.thecvf.com/content/CVPR2023/html/Wang_Consistent-Teacher_Towards_Reducing_Inconsistent_Pseudo-Targets_in_Semi-Supervised_Object_Detection_CVPR_2023_paper.html); [GitHub](https://github.com/Adamdad/ConsistentTeacher); [supplement](https://openaccess.thecvf.com/content/CVPR2023/supplemental/Wang_Consistent-Teacher_Towards_Reducing_CVPR_2023_supplemental.pdf)
- **Ultralytics** has no semi-supervised training mode. Its documented route is offline pseudo-labelling: a large teacher runs `predict(save_txt=True)` with a confidence cutoff, and its confident detections become YOLO-format labels for retraining (the examples use YOLO26) — [Ultralytics glossary](https://www.ultralytics.com/glossary/semi-supervised-learning)
- **DreamStruct** (2024), on UI and slide synthetic data, uses two stages: pretrain on synthetic, then fine-tune on real, to handle the "element distribution gap". Synthetic UI pretraining improved element recognition by 5.20% — [arXiv](https://arxiv.org/pdf/2410.00201)

### Inferences
- This project has about 6k labeled synthetic frames, 20–100 labeled real frames and thousands of unlabeled real frames. That is close to the "1–10% labels plus a large unlabeled pool" regime where SSOD gains are largest (+9 to +14 AP for YOLOv5l). Because the unlabeled data is in the target domain, SSOD here also acts as domain adaptation.
- The cheapest path that fits the Mac/MPS budget is iterative offline pseudo-labelling inside Ultralytics, with no new framework:
  1. Train a teacher. This can be YOLO11s/m, or YOLO11n with test-time augmentation (`augment=True`), on synthetic plus real data.
  2. Pseudo-label the unlabeled real frames with per-class thresholds.
  3. Retrain on the union.
  4. Repeat 2–3 times.
  Each round costs about one fit (8–36 h) plus inference.
- Online EMA teacher-student (Efficient Teacher) needs about 2 forward passes per step, roughly doubling compute. It also targets YOLOv5-style code, not the YOLO11 head, so porting has a real cost.
- Class-imbalance pitfall for this project: the teacher's recall is weakest on large poster/artwork cards. A single global confidence threshold will under-label exactly those, and the student will learn to miss them more. Mitigations:
  - Per-class (or per-size) thresholds, set lower for "picture"/"cell".
  - Treat low-confidence boxes as "ignore" regions rather than background.
  - Use a soft-teacher-style score-weighted loss.
  - Manually spot-check about 50 pseudo-labelled frames per round.
- Focus state is a per-element attribute, so pseudo-labels for focus will be noisier. One option is to pseudo-label only geometry and role, and keep focus supervision on labeled data only.

### Gaps
- Exact Soft Teacher 1%/10% numbers were not in the snippets.
- No published SSOD result was found for YOLO11, for Apple MPS, or for UI/screenshot domains.
- Efficient Teacher's real cost on small models (YOLOv5n/s) under low labels was not found.

## Q2. Unsupervised domain adaptation for detection (adversarial alignment, mean-teacher DA, style transfer / AdaIN, image-to-image translation, Fourier DA): which work with single-stage YOLO?

### Takeaway
Several UDA methods have YOLOv5 implementations: ConfMix, SSDA-YOLO, MS-DAYOLO, SF-YOLO and CLDA-YOLO. The strongest general DAOD results come from mean-teacher-style methods, e.g. Adaptive Teacher at 50.9 mAP on Foggy Cityscapes. Pure adversarial alignment is increasingly criticised. Fourier and amplitude-spectrum augmentation (FDA, PASTA) is essentially free and detector-agnostic, so it plugs into Ultralytics as a dataset-level transform.

### Cited Findings
- **ConfMix** (WACV 2023; arXiv 2210.11539) is UDA for detection that mixes source and target images by region, based on the confidence of target pseudo-detections. It is built on YOLOv5 and runs at 76 FPS vs 79 FPS for plain YOLOv5 — [arXiv](https://arxiv.org/pdf/2210.11539)
- **SSDA-YOLO** (arXiv 2211.02213; CVIU) is semi-supervised DA on YOLOv5. It combines knowledge distillation with a mean teacher and uses CUT image translation to synthesise source-like and target-like images offline. It was evaluated on VOC→Clipart1k and Cityscapes→Foggy. Code: hnuzhy/ssda-yolo — [arXiv](https://arxiv.org/abs/2211.02213v2); [GitHub](https://github.com/hnuzhy/ssda-yolo)
- **Adaptive Teacher** (CVPR 2022, Faster R-CNN) combines domain-adversarial learning with a weak/strong-augmentation teacher-student. It reports 50.9% mAP on Foggy Cityscapes. Splits differ between papers, so cross-paper comparisons are unreliable — [arXiv](https://arxiv.org/pdf/2111.13216.pdf); [SF-YOLO paper noting split differences](https://arxiv.org/html/2409.16538v1)
- **Multiscale Domain Adaptive YOLO** (MS-DAYOLO, 2021) adds adversarial domain classifiers at several YOLO feature scales — [arXiv](https://arxiv.org/pdf/2106.01483)
- **CLDA-YOLO** (arXiv 2412.11812, late 2024) argues that discriminators used only for adversarial learning give no theoretical guarantee that the two domain distributions match. It uses visual contrastive learning instead — [arXiv](https://arxiv.org/html/2412.11812v1)
- **SF-YOLO** (2024) is source-free DA for YOLOv5, evaluated on Cityscapes→Foggy Cityscapes — [arXiv](https://arxiv.org/html/2409.16538v1)
- **PASTA** (ICCV 2023) perturbs the amplitude spectrum of synthetic images and keeps their phase. It is a training-time augmentation. On syn-to-real shifts, including Sim10K→Cityscapes detection, it outperforms more complex generalisation methods — [CVF](https://openaccess.thecvf.com/content/ICCV2023/papers/Chattopadhyay_PASTA_Proportional_Amplitude_Spectrum_Training_Augmentation_for_Syn-to-Real_Domain_Generalization_ICCV_2023_paper.pdf)
- **FIT** (frequency-based image translation for DAOD) swaps frequency components between source and target images. It was built on Faster R-CNN — [arXiv](https://arxiv.org/pdf/2303.03698.pdf)
- **"Large Self-Supervised Models Bridge the Gap in DAOD"** (arXiv 2503.23220, 2025) is recent 2025 work using foundation-model features for DAOD — [arXiv](https://arxiv.org/pdf/2503.23220)
- **Supervised virtual-to-real DA with YOLOv4** (arXiv 2302.13891) reached 74.457% mAP by fine-tuning backbone weights on real data — [arXiv](https://arxiv.org/pdf/2302.13891)

### Inferences
- **Highest value per effort: FDA/PASTA-style amplitude swapping.** Swap the low-frequency amplitude of synthetic frames with that of randomly sampled unlabeled real tvOS/iOS screenshots. It needs no labels, is an offline or dataset-level transform, adds essentially no training cost, and works with Ultralytics if images are pre-generated or a custom `Dataset` transform is added. UI gaps are largely global appearance: colour grading, blur/vibrancy materials, compression, and artwork texture statistics. That is the kind of gap low-frequency amplitude methods target. This is an inference, not a measured result on UI.
- **ConfMix-style mixing** fits naturally with the pseudo-labelling plan in Q1: paste high-confidence regions of real frames into synthetic frames. Its YOLOv5 code shows it works for single-stage detectors.
- **Adversarial feature alignment** (MS-DAYOLO) needs custom gradient-reversal heads inside the Ultralytics model. Given the criticism and the engineering cost, it ranks below self-training.
- **CUT/CycleGAN image translation** (as in SSDA-YOLO) needs training a GAN as well. On MPS this adds hours to days. Translation can also distort text and thin UI borders, so check box validity.

### Gaps
- No specific mAP numbers were retrieved for ConfMix or SSDA-YOLO (the arXiv full text was blocked).
- No source reported FDA gains with a YOLO detector specifically.
- No UDA work was found on GUI/screenshot domains.
- No published comparison of AdaIN style randomisation for YOLO was retrieved.

## Q3. Domain randomization vs photorealism: what to randomize; structured DR; rendering real assets into synthetic layouts

### Takeaway
Structured (context-aware) DR beats unstructured DR by a wide margin. For KITTI cars with 25k synthetic images, SDR scores about 65.6–65.8 moderate AP vs about 38 for plain DR, and it even beats 70k real BDD100K images from another domain. Synthetic data combined with real data beats real alone. In UI, the most relevant real-data reference point is Apple's Screen Recognition: 77k real iOS screens reach 71.3% mAP.

### Cited Findings
- **Structured Domain Randomization** (Prakash et al., NVIDIA; ICRA 2019; arXiv 1810.10093) places objects and distractors according to scene-context probability distributions. It is evaluated with Faster R-CNN at AP@0.7 on KITTI cars. One NVIDIA blog table gives easy/moderate/hard AP:

  | Data | Images | Easy | Moderate | Hard |
  |---|---|---|---|---|
  | SDR | 25k | 69.6 | 65.8 | 52.5 |
  | DR | 25k | 56.8 | 38.0 | 23.9 |
  | BDD100K (real) | 70k | 59.7 | 54.3 | 45.6 |

  A second table from the same source gives different figures:

  | Data | Images | Easy | Moderate | Hard |
  |---|---|---|---|---|
  | SDR | 25k | 77.3 | 65.6 | 52.2 |
  | DR | 25k | 56.7 | 38.8 | 24.0 |
  | Sim 200k | 200k | 68.0 | 52.6 | 42.1 |
  | VKITTI | 21k | 70.3 | 53.6 | 39.9 |

  The two tables conflict and I could not confirm which matches the final paper. SDR plus real KITTI beats real KITTI alone — [NVIDIA blog](https://developer.nvidia.com/blog/structured-domain-randomization-makes-deep-learning-more-accessible/); [arXiv](https://arxiv.org/pdf/1810.10093); [ar5iv](https://ar5iv.labs.arxiv.org/html/1810.10093)
- **YOLOv11 synthetic-to-real** (Niño & Gardi, arXiv 2509.15045, Sept 2025) trained only on synthetic soup-can images (Kaggle Synthetic2Real challenge). The main finding: synthetic diversity (varied viewpoints, complex backgrounds) plus carefully tuned augmentation was crucial. Exact mAP@50 not retrieved — [arXiv](https://arxiv.org/html/2509.15045v1)
- Also from 2025–2026, not read in detail: "Semantically-Guided Domain Randomization for Industrial Object Detection in Low-Image-Budget Regimes" (arXiv 2609.26505) and "Sim-to-Real Game State Detection for the Chef's Hat Card Game" (arXiv 2611.15524). Both appeared in searches — [arXiv 2609.26505](https://arxiv.org/pdf/2609.26505); [arXiv 2611.15524](https://arxiv.org/pdf/2611.15524)
- **Screen Recognition** (Zhang et al., Apple/CMU, CHI 2021 Best Paper):
  - Dataset: 77,637 screens from 4,068 iPhone apps, 12 element types (including picture, text, icon, container, tab-bar item). Split 72,635 train / 5,002 test.
  - Class imbalance: text has 741,285 annotations, slider 1,808. Handled with augmentation plus class-balanced loss.
  - Model: on-device SSD, 71.3% mAP — [Apple ML Research](https://machinelearning.apple.com/research/mobile-applications-accessible); [arXiv/ar5iv](https://ar5iv.labs.arxiv.org/html/2101.04893); [CMU news](https://www.cs.cmu.edu/news/2021/cmu-apple-team-improves-ios-app-accessibility)
- A synthetic GUI dataset card (FiftyOne/HF) warns that models may learn synthetic artifacts. It recommends tagging synthetic and real samples so they can be evaluated separately, and validating on held-out real data — [Voxel51 docs](https://docs.voxel51.com/dataset_zoo/datasets_hf/fiftyone_gui_grounding_train_with_synthetic.html)
- DeskVision (2025) notes that OS-Atlas's large synthetic desktop set "may not accurately reflect real-world application scenarios" — [arXiv](https://arxiv.org/html/2503.11170v1)

### Inferences
- The SDR lesson for this project: randomise inside realistic layout grammars, not uniformly.
  - Poster shelves at real tvOS aspect ratios (2:3 posters, 16:9 landscape tiles).
  - Real shelf spacing and real overscan safe areas.
  - Partial cards cut off at screen edges.
  - Hero banners spanning more than 30% of the screen.
  - Parallax/focus-lift scaling with shadows.
- The biggest misses are large artwork cards, so the key factor is probably the artwork content itself, not layout. Synthetic posters filled with flat colours or simple gradients teach "picture equals simple texture". Filling picture/cell slots with real photographic imagery would target this directly:
  - Frames cropped from the unlabeled real screenshots.
  - Open-licensed film-still or photo datasets.
  - Generated art (see Q4).

  This is the cheapest form of "rendering real assets into synthetic layouts".
- Distractors matter. Real media apps put text-over-artwork overlays, logos baked into artwork, and gradient scrims on cards. These cases confuse picture vs cell vs text and should be randomised explicitly.
- An Apple-scale real dataset (about 77k screens) is out of reach, but Screen Recognition's class-balanced loss plus augmentation recipe is a useful precedent for the text-heavy imbalance.

### Gaps
- No ablation was found isolating which factors (texture vs layout vs lighting) matter most for GUI detection.
- The conflicting SDR table values are unresolved.

## Q4. Generative augmentation (diffusion-generated images, inpainting real artwork into layouts): measured benefit

### Takeaway
Diffusion-generated detection data gives modest, consistent gains: about +1.4 to +2.3 AP in low-data settings and under +0.5 AP with full data on COCO. Generated instances help rare and long-tail classes most (+6.8 box AP on rare LVIS classes with X-Paste). For this project, the main use of diffusion is a source of diverse artwork textures to paste into known boxes. Full-scene generation, where labels must be inferred, is not the target use.

### Cited Findings
- **X-Paste** (Zhao et al., ICML 2023):
  - Pipeline: StableDiffusion-generated plus CLIP-filtered web instances, composed into training images by copy-paste. About 1k generated images per category; 150k generated plus 150k filtered real instances kept.
  - Results on LVIS with CenterNet2 Swin-L: +2.6 box AP / +2.1 mask AP overall, and +6.8 box AP / +6.5 mask AP on long-tail classes.
  - Poisson blending gave no further gain.
  - Code: yoctta/XPaste — [PMLR](https://proceedings.mlr.press/v202/zhao23f.html); [arXiv](https://arxiv.org/abs/2212.03863v2); [MSR](https://www.microsoft.com/en-us/research/?p=946128)
- **Gen2Det** (arXiv 2312.04566, 2023) generates scenes with grounded inpainting diffusion, filters the outputs, and adapts training to imperfect generations. On COCO it gives +2.27 box AP / +1.85 mask AP in the low-data regime, and about +0.45 box AP in the full-data regime — [arXiv](https://arxiv.org/pdf/2312.04566)
- **DiffusionEngine** (arXiv 2309.03893, 2023) freezes SD v2 and adds a detection adapter. It gives +1.4% mAP over the fully supervised baseline, and the paper notes that without generated data, longer schedules overfit — [arXiv](https://arxiv.org/pdf/2309.03893)
- Related work: InstaGen (2024), DetDiffusion (CVPR 2024), and a 2025 study on conditioning trade-offs for diffusion data in few-shot detection (arXiv 2507.02217) — [InstaGen](https://arxiv.org/pdf/2402.05937); [DetDiffusion](https://arxiv.org/pdf/2403.13304); [Trade-offs](https://arxiv.org/html/2507.02217v1)
- **AutoGUIWorld** (arXiv 2610.01215, 2026) uses image generators as GUI "world models". It measures the gap between synthetic and real screenshots with MMD, classifier two-sample tests and OmniParser detection — [arXiv](https://arxiv.org/pdf/2610.01215)

### Inferences
- For poster cards, label-preserving generation is the safe option. Keep the generator's exact boxes and only fill the picture/cell slots with diffusion art, e.g. prompts like "movie poster, key art, dark cinematic". This needs no box inference. On Apple silicon, SD-class models generate a few seconds to tens of seconds per image (not sourced), so a few thousand textures is an overnight job.
- Generating whole screenshots with diffusion is risky for detection labels: boxes must be inferred and text is garbled. The AutoGUIWorld-style MMD or classifier two-sample test is still useful as a cheap metric for checking whether a generator change moves synthetic data toward real data.

### Gaps
- No measured result was found for diffusion augmentation on GUI or screenshot detection.
- No timing benchmarks were found for diffusion generation on MPS.

## Q5. Copy-paste augmentation using real crops (Simple Copy-Paste) for large objects

### Takeaway
Simple Copy-Paste gives about +10 AP at 10% of COCO data and about +5 AP with full data (Mask R-CNN). It is one of the strongest low-data augmentations. In Ultralytics, `copy_paste` operates on segmentation polygons, so box-only UI labels need rectangles converted to polygons, or an offline paste script.

### Cited Findings
- **Simple Copy-Paste** (Ghiasi et al., CVPR 2021) pastes objects randomly between images, with large-scale jitter. Gains: +10 AP at 10% COCO data, about +5 AP at full data. SOTA results: 57.3 box AP / 49.1 mask AP on COCO test-dev. Supplement: EffNet-B7 box AP 48.5 → 50.0; R50-FPN +1.0 box AP — [CVF](https://openaccess.thecvf.com/content/CVPR2021/html/Ghiasi_Simple_Copy-Paste_Is_a_Strong_Data_Augmentation_Method_for_Instance_CVPR_2021_paper.html); [supplement](https://openaccess.thecvf.com/content/CVPR2021/supplemental/Ghiasi_Simple_Copy-Paste_Is_CVPR_2021_supplemental.pdf)
- In Ultralytics/YOLOv5 code, copy-paste is applied to segment polygons (`copy_paste(img4, labels4, segments4, p=hyp["copy_paste"])`), and the hyperparameter is documented as "segment copy-paste". No bug report about box-only data was found. Ultralytics v8.4.9 fixed CopyPaste mask shapes for single-channel inputs — [YOLOv5 PR](https://github-redirect.dependabot.com/ultralytics/yolov5/pull/12599); [Ultralytics v8.4.9 release](https://community.ultralytics.com/t/new-release-ultralytics-v8-4-9/1785); [Ultralytics augmentation guide](https://docs.ultralytics.com/guides/yolo-data-augmentation)

### Inferences
- **Inference from code, not confirmed:** with a plain detection dataset (no polygons), `copy_paste>0` is probably a no-op. UI elements are rectangles, so labels can be written as 4-point polygons to enable it at no loss. Alternatively, write an offline paster.
- **Recommended variant: "real-crop copy-paste".** Take the 20–100 labeled real frames, plus high-confidence pseudo-labels from Q1, and crop real poster/card instances, focus-lifted ones included. Paste them into synthetic shelf layouts at the right scale. This turns about 100 real frames into thousands of real-texture instances in realistic contexts. It is the context-aware (SDR-like) version of copy-paste. Large objects need care: paste whole cards with their real focus-shadow halo, and avoid occluding over 50% of underlying labeled elements.
- Compute cost is negligible: it is a data-time operation.

### Gaps
- No copy-paste study was found specific to large objects or UI elements.
- The Ultralytics box-only behaviour is not confirmed by an issue or docs.

## Q6. Test-time adaptation (TTA) for detectors

### Takeaway
Continual TTA for detectors reports roughly +3 to +5 mAP on corruption and weather shifts, with up to +7–9 on the hardest attributes. All of it uses backprop at inference, mostly with mean-teacher setups on two-stage or DETR detectors. For an offline auditing tool, the same benefit is easier to get by offline self-training on the target app's unlabeled frames (Q1), plus Ultralytics' built-in flip/scale test-time augmentation.

### Cited Findings
- **"What, How, and When Should Object Detectors Update in Continually Changing Test Domains?"** (arXiv 2312.08875; CVPR 2024): average +4.9 mAP points vs Direct-Test on corrupted domains, and +7–9 points on foggy/dawn attributes in SHIFT. A skip variant reduces backward passes without losing mAP — [arXiv](https://arxiv.org/pdf/2312.08875)
- **AMROD** (Cao et al., arXiv 2406.16439; revised June 2025): mean-teacher continual TTA with object-level contrastive learning, adaptive monitoring and randomized restoration. Up to +3.0 mAP in v1 and up to +3.2 mAP in v5 across four continual-TTA tasks — [arXiv v4](https://arxiv.org/html/2406.16439v4); [v1](https://arxiv.org/html/2406.16439v1)
- 2025 TTA work targets vision-language detectors: "Test-Time Adaptive Object Detection with Foundation Model" (arXiv 2510.25175, Grounding-DINO-based) and VLOD-TTA (arXiv 2510.00458). Headline gains were not retrieved — [arXiv 2510.25175](https://arxiv.org/html/2510.25175v1); [arXiv 2510.00458](https://arxiv.org/pdf/2510.00458)

### Inferences
- TTA mainly helps with appearance shifts such as corruptions and weather. The large-poster miss is more likely a semantic and texture gap, so TTA alone probably will not fix it.
- Per-app adaptation could work as "offline TTA". For each audited app, collect its frames, pseudo-label them with the base model, and fine-tune for a few epochs, which takes minutes to an hour for YOLO11n on MPS (not sourced). This is feasible but risks drift without a labeled check.
- Ultralytics `augment=True` (flip/scale test-time augmentation) is a zero-training option worth measuring on the real validation set, especially for teacher pseudo-labelling.

### Gaps
- No TTA result was found for YOLO-family detectors or GUI data.
- No compute figures were found for TTA on edge/Apple hardware.

