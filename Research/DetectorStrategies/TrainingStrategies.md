# Train next on real artwork, not more layouts

The untried strategies most likely to lift NativeUIAuditKit's real-app recall attack one cause the project has already isolated: **large poster and artwork cards are missed because the detector has never seen realistic artwork pixels in realistic shelf layouts**. Layout counts and small-target resolution are not the problem. The best candidates, ranked by expected benefit for the cost, are as follows. First, two free checks on the H2 checkpoints: weight averaging (a seed "soup") and test-time augmentation. Second, filling synthetic poster slots with real or generated artwork, plus copy-paste of real card crops from the training apps. Third, a short second-stage fine-tune that oversamples the ~20 real frames while replaying synthetic data, which fixes the forgetting that sank earlier small fine-tunes. Fourth, a gated pseudo-labelling round on unlabelled frames from training apps only, with frames picked by seed disagreement. Focus detection gains mainly through these detector fixes. In 7 of 10 S0n wrong picks, no detector box covers the focused card, so another focus classifier would repeat stopped work. Every literature effect size below comes from natural-image benchmarks, and the researchers read them from search-result extracts because arxiv.org was blocked. Treat them as direction, not forecasts. The 31-layout, 5-app benchmark also cannot resolve effects of 2–3 points with 2 seeds. Every proposal therefore needs a paired, app-clustered comparison and a pre-stated effect before admission. It also has to fit under the existing H2 or H3 rows, because the programme allows at most 3 active hypotheses.

## Past failures rule out breadth, crop classifiers and inference-only resolution

The project has already done a lot, and the record narrows the field. Scaling data from about 300 screens to D1's 5,645 rows was the one lever that clearly helped. Aligning generator labels with real-app box rules gave the largest development gains: negative platter margins took NewsTV pill recall from 27/170 to 169/170 ([ADR-0032](../ADR-0032-Real-App-Grounded-Tuning-and-Synthetic-Alignment.md)). Against that, **broad layout-seed expansion (BREADTH662) lost all 33 previously correct NewsTV buttons**, and the nightly review says to stop it ([NightlyReview20261115](../NightlyReview20261115.md)). Small fine-tunes caused forgetting: R5 kept 5/30 Fixture buttons, and Train666 recommends training one model on the union ([Train666](../Plans/Train666.md)). Inference at 960 recovered none of the missed buttons. 1280 training and tiling were dropped from H2 because objects over 2% of the screen are the worst band, missed 59 of 135 times ([H2Recipe666](../Plans/H2Recipe666.md)). On the focus side, FocusRing hard-negative, competitor, teacher-distillation, weight-surgery and frozen-context variants were all tried and stopped. A `focused` detector class (arm F, 33 and 37 of 58) scored below the comparative selector with nested filter (S0n, 42 and 40 of 58) ([H3Focus666](../Plans/H3Focus666.md)).

What remains genuinely untried for the tvOS detector is easy to see once those are removed. It includes copy-paste and real-texture augmentation, generative artwork, frequency-domain style augmentation, pseudo-labels (listed as gated in [TasksBacklog20261109](../../TasksBacklog20261109.md)), active learning, weight averaging, test-time augmentation, sampling or assigner changes for large objects, ignore-region training on incomplete labels, and web or public-dataset pretraining. H2 itself (D2 = D1 + 279 released poster rows + 219 new poster rows + 20 real frames; arms A and B) is still running. Every experiment below is therefore written as a follow-up arm under H2 or H3 that starts only after H2's A and B scores land. That respects the 3-hypothesis cap and lets H2's outcome redirect the plan. If arm A gains less than 2 recall points, H2's own stop rule says data is not the cause, and the recipe-side diagnostics in tier 2 move up.

## Ranked candidates: real pixels on large cards beat recipe tweaks

The table checks each candidate against [tried_inventory](notes/training/tried_inventory.md). Runner hours are my estimates from H2 arm A's measured 390 s per epoch on 5,728 rows (about 10.8 h per 100-epoch YOLO11n fit, so about 22 h per two-seed arm) ([H2Recipe666](../Plans/H2Recipe666.md)). Short stage-2 fits on about 1,200 rows are scaled from the same rate. Benefit is ranked by how directly the candidate attacks the measured miss (large media cards), how strong the external evidence is, and whether it fits the Apple-silicon runner.

| Rank | Candidate | Status vs. tried inventory | Benefit | Runner hours (2 seeds) | Labelling | Risk | How tested |
|---|---|---|---|---|---|---|---|
| 1 | Seed soup / checkpoint averaging of H2 fits | New (WSP task-vector edits were FocusRing-only) | Low–medium | ~1 h eval only | None | Soup may collapse: different seeds re-initialise the 10-class head | Paired 31-layout score vs. each seed |
| 2 | Test-time augmentation (`augment=True`) | New (no TTA recorded; differs from the failed 960 inference) | Low | ~1 h eval | None | Flip in TTA may hurt text; latency | Same as 1; also used as teacher for 6 |
| 3 | Real/generated artwork in poster slots | New (check unread ARTWORK204/STYLE210 results first) | High | ~45 h + capture | Asset licence review | Pasted art without real scrims looks too clean | Equal-row-count arm vs. default-art arm |
| 4 | Copy-paste of real card crops from training apps | New | High | Folded into 3 or ~22 h | Uses existing 20 frames | Very few unique crops; overfitting to NewsTV look | Arm vs. D2 control; per-app recall |
| 5 | Stage-2 fine-tune: real frames oversampled + synthetic replay, low LR, optional frozen backbone | Variant of tried small fine-tunes: adds replay and ratio control | Medium | ~6 h | None (labels exist) | Forgetting, as R5 showed | Retention guard on Fixture buttons + benchmark |
| 6 | Pseudo-labelling of unlabelled training-app frames | New, but gated: needs Joe's authority | High if teacher is good | ~25–45 h + inference | Spot-check ~50 frames per round | Confirmation bias: under-labels the very cards it misses | Arm with vs. without pseudo-labels |
| 7 | Active-learning frame selection (seed disagreement + diversity) | New | Medium (label efficiency) | ~1 h inference | Joe corrects ~40 frames | Pool must exclude benchmark apps | Random vs. AL-picked frames at equal count |
| 8 | Repeat-factor sampling of poster/artwork images | New | Medium | ~22 h, or within 5 | None | Over-weights a few poster families | Arm vs. D2 |
| 9 | Ignore regions for unlabelled controls (rescues `batch-v1`) | New; revisits the rejected `batch-v1` | Medium | ~22 h + loss code | Teacher marks unknown controls | Loss-mask bug risk | Arm vs. D2; label audit |
| 10 | Assigner topk/beta, P6 head for very large boxes | New | Unknown | Diagnostic ~1 h; arm ~22 h | None | No published YOLO11 evidence; P6 config unconfirmed | Per-GT anchor-count log by size band first |
| 11 | Fourier amplitude (FDA/PASTA) style augmentation | New (ADR-0010 photometric jitter is a different transform) | Low–medium | ~22 h | None | Gap is semantic texture, not global colour | Arm vs. D2 |
| 12 | Web-rendered tvOS-like pages / DOM-labelled pretraining | New | Medium, slow payoff | 20–40 h + crawl | None | Explorer finds generic GUI pretraining unreliable | Pretrain + fine-tune vs. D2 |
| 13 | Public UI datasets (CLAY, VINS, GroundCUA) pretraining | New | Low | ~30 h | Taxonomy mapping | Licences unclear; mobile/desktop domain | As 12 |
| — | YOLO11s, 1280, tiles, focus class, crop classifiers | Already tried or planned (arm C waits on Joe) | — | — | — | — | Excluded; arm C stays in H2 |
| — | Adversarial DA, CycleGAN translation, online TTA with backprop | New | Low | High | None | Heavy engineering on MPS | Not recommended now |

### Tier 1: free checks that also reduce seed noise

Averaging weights costs almost nothing. **SWA, which averages 12 checkpoints from extra cyclical-LR epochs, improves COCO by about 1.0 AP across six detectors including YOLOv3** ([SWA Object Detection](https://arxiv.org/abs/2012.12645)). Model soups average models fine-tuned from one shared start at no inference cost ([Model Soups](https://arxiv.org/abs/2203.05482)). Two cautions apply here. Ultralytics already keeps an EMA of weights, so the gain over EMA should be smaller. And the two H2 seeds share COCO-pretrained backbones but re-initialise a 10-class head, so they do not share a basin, and the soup can fail outright. Last-N-epoch SWA within one run is the safer variant. The H2 fits cannot supply it, because `scripts/train_detector604.py` does not set `save_period`, so per-epoch weights are not kept. Every later fit should save them, so that SWA becomes a free extra arm. Ultralytics flip/scale test-time augmentation is the other zero-training check. It is also the natural teacher setting for the offline pseudo-labelling route Ultralytics documents ([Ultralytics glossary](https://www.ultralytics.com/glossary/semi-supervised-learning)).

### Tier 2: put real artwork texture where the misses are

This is where most of the benefit should be. Structured domain randomisation, which places objects in context-plausible layouts, beat plain randomisation by a wide margin on KITTI. One NVIDIA table gives **65.8 versus 38.0 moderate AP at 25k images**, but a second table from the same source gives different values, so the exact figures are unresolved ([NVIDIA blog](https://developer.nvidia.com/blog/structured-domain-randomization-makes-deep-learning-more-accessible/); [arXiv 1810.10093](https://arxiv.org/pdf/1810.10093)). The project already has the structure: the varied `--poster` recipes cover 2:3, 16:9 and square cards with up to 7 columns. What it lacks is content. If synthetic posters carry flat or seeded art, the detector learns that "picture" means simple texture, and real key art with baked-in logos and gradient scrims falls outside that. Before building anything, check which artwork the `grid-uniform-poster` recipes actually render, and read the unread ARTWORK204 and STYLE210 outcomes, since they may already cover part of this.

Two complementary routes exist. **Simple Copy-Paste gave about +10 AP at 10% of COCO and about +5 AP with full data** ([Ghiasi et al., CVPR 2021](https://openaccess.thecvf.com/content/CVPR2021/html/Ghiasi_Simple_Copy-Paste_Is_a_Strong_Data_Augmentation_Method_for_Instance_CVPR_2021_paper.html)). In this project, that means cropping real cards, focus-lift shadow included, from the training-app frames (NewsTV, TVCatalog, Photo Guessing Game) and pasting them into synthetic shelves at the right scale. Ultralytics' `copy_paste` works on segment polygons ([Ultralytics augmentation guide](https://docs.ultralytics.com/guides/yolo-data-augmentation)), so with box-only labels it is probably a no-op. That is an inference from the code, not a confirmed behaviour. The fix is to write rectangles as 4-point polygons or to paste offline. The second route is label-preserving generative fill: keep the generator's exact boxes and fill only the picture slots with diffusion-made "movie key art". **X-Paste reports +6.8 box AP on LVIS long-tail classes** from generated instances ([X-Paste, ICML 2023](https://proceedings.mlr.press/v202/zhao23f.html)), and Gen2Det reports +2.27 box AP in low-data COCO ([arXiv 2312.04566](https://arxiv.org/pdf/2312.04566)). Neither was measured on UI. Generating whole screenshots is not recommended, because boxes would have to be inferred and text comes out garbled.

The stage-2 fine-tune is a variant of tried work, and the difference matters. The earlier small fine-tunes trained only on new data and forgot old classes. The published two-stage pattern fine-tunes a synthetic-trained model on real data at a low learning rate (0.0001 in the DIMO study) and finds that a few real images already help ([arXiv 2211.16066](https://arxiv.org/pdf/2211.16066)). The same study saw gains grow up to about a 5:1 synthetic:real ratio. A 2014 study says the best ratio depends on the model and should be tuned, because too much synthetic data drowns the real ([arXiv 1411.7911](https://arxiv.org/pdf/1411.7911)). DreamStruct used the same pretrain-then-fine-tune design on synthetic UI screenshots ([arXiv 2410.00201](https://arxiv.org/pdf/2410.00201)). In D2, the 20 real frames are 0.35% of rows. Oversampling them to 5:1 or 1:1 against a replayed synthetic subset is a different experiment from anything run so far. Explorer found that fine-tuning from generic GUI data does not reliably beat training from scratch ([arXiv 2504.09352](https://arxiv.org/pdf/2504.09352)), so frozen and unfrozen backbones should both be tested rather than assumed.

Repeat-factor sampling (per-class r = max(1, √(t/f))) gave **+2.2 AP overall on LVIS at −0.6 AP on frequent classes** ([LVIS](https://arxiv.org/pdf/1908.03195)). In Ultralytics it amounts to duplicating poster-image paths in the train list. Ignore regions deserve a mention because they could rescue the 1,392 `batch-v1` rows that were rejected for incomplete labels. Soft Sampling lost only about 5% mAP after 30% of annotations were removed ([arXiv 1806.06986](https://ar5iv.labs.arxiv.org/html/1806.06986)). The catch is that Ultralytics has no native ignore mask, so this needs a change to the classification loss. Large-object assigner changes (topk above 13, lower beta, a P6 stride-64 head) have no published YOLO11 evidence ([Ultralytics TAL reference](https://docs.ultralytics.com/reference/utils/tal); [yolov5 #2110](https://github.com/ultralytics/yolov5/issues/2110)). Run them only if a one-hour diagnostic shows that missed large cards receive few positive anchors.

### Tier 3: label and pretraining routes that need new authority or longer payoff

Self-training has the strongest effect sizes in the scarce-label regime. **Efficient Teacher's README reports YOLOv5l at 1% COCO labels going from 9.91 to 23.8 AP**, though those figures were not cross-checked against the paper ([GitHub](https://github.com/becauseofai/efficientteacher)). Unbiased Teacher warns that class imbalance biases pseudo-labels ([arXiv 2102.09480](https://arxiv.org/pdf/2102.09480.pdf)). That warning hits this project directly, because the teacher is weakest on exactly the large cards. The workable form is offline Ultralytics pseudo-labelling, which needs no new framework. Use per-class thresholds set lower for cell and picture, treat low-confidence boxes as ignore or crop them out, and spot-check about 50 frames per round. Pseudo-label geometry and role only, and keep focus supervision on human labels. The unlabelled pool must come only from NewsTV, TVCatalog, Photo Guessing Game or apps Joe newly designates as non-benchmark. Pseudo-labels are gated in the backlog, so Joe must grant that authority first.

Active learning makes the human labelling count. PPAL-style selection, uncertainty first and then k-means++ diversity, needs no detector change ([arXiv 2211.11612](https://arxiv.org/html/2211.11612v2)). Elezi et al. report up to an 82% cut in labelling cost on VOC/COCO ([arXiv 2106.11921](https://arxiv.org/pdf/2106.11921)). The project already has a free committee: its two seeds disagree a lot. Boxes that one seed finds and the other misses are therefore a ready uncertainty score. A teacher ensemble adds strength here. OmniParser `icon_detect_v3` handles controls and is now MIT-licensed ([OmniParser README](https://raw.githubusercontent.com/microsoft/OmniParser/HEAD/README.md)). An open-vocabulary detector prompted for "poster" can cover cards, with a VLM accepting or rejecting each box in the DART style ([arXiv 2407.09174](https://arxiv.org/abs/2407.09174)). No GUI accuracy has been published for any of these labellers.

Pretraining on web UIs has real support: WebUI's 400k pages improved mobile detection on VINS ([arXiv 2301.13280](https://arxiv.org/abs/2301.13280)), and UGround's 95%-web data transferred to desktop and mobile ([ICLR slides](https://iclr.cc/media/iclr-2025/Slides/32062.pdf)). But the payoff is slow, DOM boxes are noisy (OS-Atlas kept 7.7M of 37M web elements; [arXiv 2410.23218](https://arxiv.org/abs/2410.23218)), and no tvOS dataset exists. One benchmark-hygiene point applies: any crawl must exclude the web clients of media servers that benchmark apps front. Swiftfin, for example, is a Jellyfin client, so the Jellyfin web client is off limits. Fourier amplitude augmentation (PASTA) is nearly free and beat more complex methods on synthetic-to-real shifts ([PASTA, ICCV 2023](https://openaccess.thecvf.com/content/ICCV2023/papers/Chattopadhyay_PASTA_Proportional_Amplitude_Spectrum_Training_Augmentation_for_Syn-to-Real_Domain_Generalization_ICCV_2023_paper.pdf)). It mostly targets global colour and blur, while the poster gap looks semantic, so it ranks mid-table. Adversarial alignment draws theoretical criticism ([CLDA-YOLO](https://arxiv.org/html/2412.11812v1)) and would need custom heads on MPS. It is not worth the cost now.

### Numbers the notes mark as unverified

All literature figures above reached the researchers through search-result extracts. arxiv.org, docs.ultralytics.com and huggingface.co were blocked, so none of the papers was read in full. These figures are flagged specifically:

| Claim | Problem |
|---|---|
| "5% real ≈ all real, peak near 1:1" ([arXiv 1907.07061](https://arxiv.org/pdf/1907.07061)) | Search extract only |
| SDR vs. DR KITTI tables | Two conflicting tables from one source |
| Efficient Teacher 9.91→23.8 and 28.45→37.9 AP | README only, not cross-checked |
| Consistent-Teacher 47.7 vs. 47.2 mAP ([CVF](https://openaccess.thecvf.com/content/CVPR2023/html/Wang_Consistent-Teacher_Towards_Reducing_Inconsistent_Pseudo-Targets_in_Semi-Supervised_Object_Detection_CVPR_2023_paper.html)) | Preprint and final disagree |
| PAL needs ~20.7% fewer labels than PPAL ([arXiv 2605.10349](https://arxiv.org/pdf/2605.10349)) | Snippet-level |
| TAL alpha 1.0 (official) vs. 0.5 (blog) | Sources conflict |
| yolo-mlx 2.07× inference, "significantly faster" training ([PyPI](https://pypi.org/project/yolo-mlx/)) | Vendor-reported, and it targets YOLO26, not YOLO11 |
| Ultralytics `copy_paste` is a no-op without polygons | Inferred from code |
| YOLO11n seed SD 0.69 pp; 3→5 seeds raised an SD estimate 8× ([arXiv 2608.20663](https://arxiv.org/pdf/2608.20663)) | Extract only |

## Focus detection gains mostly through card recall

The focus evidence points one way. With supplied boxes, shelf focus swaps are 30/30. With detector boxes they are 14/30 ([Train666](../Plans/Train666.md)). In 7 of the 10 S0n wrong picks, no detector box covers the focused control, and all of those are media grids or lists ([H3Focus666](../Plans/H3Focus666.md)). The highest-value focus work is therefore tier 2 above. Every experiment should score S0n focus alongside recall, so that detector gains show up as focus gains.

Two cheap additions do not repeat stopped work. The first is a single-frame sibling-size outlier rule: within a row of same-sized, y-aligned cards, the focused card is larger and offset. That is a variant of ADR-0034's scale cue ([ADR-0034](../ADR-0034-Artwork-Target-Localization-and-Role.md)), which needs paired before/after frames, while this rule works on one frame. It can also propose a box where the detector found the siblings but missed the lifted card. The second is a frame-difference proposal around D-pad presses: scale and shadow changes concentrate the difference on the old and new focus. That extends TEMPORAL544, whose single group was supportive ([Temporal544](../Temporal544Ablation.md)), from a scoring cue into a box generator. FOCUS348's trade-off (587→26 false changes, but 444→372 movements) shows why this must be scored on both sides. Neither rule has published TV-UI validation, and no academic TV-focus benchmark exists. VLM focus labels for training-app frames are new but wait on ADR-0016's deferral. A focused-card class was already tried as arm F, so it should be revisited only if detector recall on cards improves first. Measuring no-focus false selections still needs at least 10 `known_no_focus` screens, and only 2 to 9 exist.

## A 31-layout benchmark cannot see 3-point effects

H2 predicts gains of 2–8 points, while D1's own two seeds differ by 2.2 points (0.588 versus 0.610) and their intervals overlap Standard's ([H2Recipe666](../Plans/H2Recipe666.md)). The evaluation literature recommends a hierarchical bootstrap that resamples apps first and then layouts within apps ([arXiv 2606.26422](https://arxiv.org/pdf/2606.26422)). Row-level resampling of correlated rows understates variance ([arXiv 2607.21356](https://arxiv.org/pdf/2607.21356)). With only 5 benchmark apps, the app-level bootstrap is coarse, so report leave-one-app-out deltas next to it. Arms should be compared paired on the same layouts, with permutation tests ([arXiv 1712.07487](https://arxiv.org/pdf/1712.07487)). A rough guide treats differences under about 2× the seed SD as noise, though its authors call that factor uncalibrated ([arXiv 2608.30835](https://arxiv.org/pdf/2608.30835)). Two seeds give no usable SD estimate. The rule of 2 seeds per arm should stay the floor, and Joe could approve 3–5 seeds for the cheap stage-2 arms, where one extra seed costs about one hour.

Three process changes would raise the value of every fit. First, label TVBench v1 (0 of 150 screens today) and grow the benchmark in number of apps, not layouts per app. Roughly 320 independent objects are needed for a ±5 pp interval at recall 0.7. That is my binomial estimate, and correlation within apps pushes the real requirement higher. Second, the D2 calibration split is D1-only (435 rows), so `best.pt` selection is blind to the media gap. Hold out part of the new poster capture as calibration. Third, measure synthetic-to-real distance before fitting, using an MMD or classifier two-sample test on backbone features as AutoGUIWorld does ([arXiv 2610.01215](https://arxiv.org/pdf/2610.01215)). That gives a minutes-long pre-check of whether a data change moves the synthetic distribution toward real apps. The project has no such measure today. On speed, the cheapest wins are workflow changes: short stage-2 fits instead of 100-epoch refits, `cache='ram'`, and a one-off worker and batch-size profile. MPS training is widely reported as slow ([Apple Community](https://discussions.apple.com/thread/256057418)). Renting CUDA time would also cut fit times, but it needs Joe's decision on data leaving the Mac.

## Licences constrain teachers and the shipped model

The detector itself is Ultralytics YOLO11, which is AGPL-3.0 unless an enterprise licence is bought. That holds whatever training data is used, and it covers the shipped Core ML weights, so it needs a legal decision independent of this research. Using AGPL teachers only offline to label data probably does not contaminate the shipped weights, but that is the researchers' inference and needs legal review. OmniParser's `icon_detect_v3` (YOLOv9-E, retrained July 2026) and its caption models are MIT, but **earlier Ultralytics-based OmniParser detectors keep AGPL** ([OmniParser README](https://raw.githubusercontent.com/microsoft/OmniParser/HEAD/README.md)). Pin v3 if it is used as a teacher. yolo-mlx is AGPL-3.0 ([PyPI](https://pypi.org/project/yolo-mlx/)). Among datasets, OS-Atlas is marked non-permissive ([arXiv 2511.07332](https://arxiv.org/abs/2511.07332)). GroundCUA is ambiguous: MIT on its HF card, "research and educational purposes only" in its package docs ([PyPI](https://pypi.org/project/groundcua/)). The CC BY 4.0 tag on VINS belongs to a Roboflow re-upload, not the original ([Roboflow](https://universe.roboflow.com/products-detection-xuygq/mobileapps-ui-elements-detection-vins/dataset)). Licences for Rico, WebUI, MUD and UGround were not confirmed. The notes do not cover diffusion-model or film-still licences for generated or pasted artwork, so the artwork arm needs its own asset-licence check before capture.

## Proposed first four experiments

These run after H2 arms A and B are scored, as follow-up arms under H2 (detector) with S0n focus scored as H3 evidence. They add no hypothesis. Each plan needs Joe's admission, and all results stay provisional until he approves them. "Start" below means the better H2 arm's checkpoint, seed-matched. Every arm uses seeds 371 and 372, the 31-layout manifest, `tvbench.py eval --roles`, and S0n focus. Benchmark apps never enter training data, crops, pseudo-label pools or AL pools.

### E1: free checks on H2 weights (soup, TTA)

**Hypothesis:** averaging the H2 seeds, or adding test-time flip/scale, raises recall at no training cost and narrows the seed gap.

| Arm | Model | Question |
|---|---|---|
| S371, S372 | H2 best arm, each seed | Baseline |
| SOUP | Mean of S371 and S372 weights, BatchNorm statistics re-estimated on calibration | Do the seeds share a basin? |
| TTA | S371 and S372 with `augment=True` | Does test-time augmentation help large cards? |

**Cost:** about 1 h of evaluation. No labels. **Expected scoreboard change:** SOUP equal-app recall at least the better single seed, and the seed gap gone by construction. TTA +1 to +2 points on poster cells (of 68), and equal-app precision no worse than −0.03. **Stop:** if SOUP recall falls below 0.5, the seeds do not share a basin; drop soups and use last-N SWA (set `save_period`) in E2 instead.

### E2: real and generated artwork in poster slots

**Hypothesis:** large-card misses come from unrealistic artwork content, not layout. Same layouts with realistic art close more of the gap than the same number of default-art rows.

| Source | Rows | Content |
|---|---|---|
| D2 | 5,728 | As admitted |
| `poster-v1b` resume | about 2,000 | Remaining poster recipes (recipes 15–349) |
| Art fill | same rows | Picture slots filled with licence-checked stills/generated key art, plus pasted real card crops from NewsTV, TVCatalog, Photo Guessing Game |
| Calibration | about 200 of the new rows | Held out so `best.pt` sees media |

| Arm | Data | Question |
|---|---|---|
| P0 | D2 + `poster-v1b`, default art | Completes H2's planned 2,000 posters |
| P1 | D2 + `poster-v1b`, art fill | Does real artwork texture matter at equal rows? |

**Cost:** about 1–2 h capture (pilot rate: 92 rows in 144 s) + about 45 h of fits. Asset-licence review. Save per-epoch weights for free SWA. **Expected scoreboard change (P1 vs. P0):** artwork pictures +8 of 51, poster cells +5 of 68, Plozz no worse than P0, buttons within −3% of 302. S0n focus +2 of 58. **Contradicted:** P1 gains under 2 points over P0 on both seeds.

### E3: stage-2 fine-tune with replay and real oversampling

**Hypothesis:** the 20 real frames are drowned at 0.35% of D2. A short low-LR fine-tune at a controlled real ratio, with synthetic replay, transfers to benchmark apps without the forgetting seen in R5.

| Arm | Data per epoch | Recipe | Question |
|---|---|---|---|
| R0 | 1,000 replay rows (all poster rows + stratified D2) | lr0 = start/10, 30 epochs | Control: does continued training alone help? |
| R1 | R0 + 20 real frames × 10 (≈5:1) | Same | Does real oversampling transfer? |
| R2 | R1 with `freeze=10` (check YAML) | Same | Does freezing the backbone limit drift? |

**Cost:** about 6 h (my estimate, about 1 h per fit). No new labels: all 20 frames passed the completeness audit. **Expected scoreboard change (R1 vs. R0):** equal-app recall +2 points, poster cells +3 of 68. Retention guard: Fixture buttons at least 90% of Start (R5 kept 5 of 30). **Regression:** any app −3 points; list lost cases, no veto.

### E4: gated pseudo-labels with seed-disagreement selection

**Hypothesis:** more real pixels from training apps beat more synthetic rows. Human correction of the most uncertain frames does better than random frames.

| Step | Work |
|---|---|
| Authority | Joe grants pseudo-label authority; optionally designates new non-benchmark apps |
| Pool | Unlabelled captures from NewsTV, TVCatalog, Photo Guessing Game (+ designated apps) |
| Teacher | Best of E1–E3, with TTA; per-class thresholds, lower for cell and picture; low-confidence boxes ignored or cropped out |
| Selection | 40 frames by seed disagreement, then k-means++ diversity, capped per app; 40 random frames as control |

| Arm | Data | Question |
|---|---|---|
| AL | Start + 40 AL frames (Joe-corrected) | Are uncertain frames worth more? |
| RND | Start + 40 random frames (Joe-corrected) | Label-count control |
| PL | AL + confident pseudo-labels on the pool | Does self-training add on top? |

**Cost:** about 1 h of inference + E3-style stage-2 fits (about 6 h), or about 45 h if run as full refits. Joe corrects 80 frames and spot-checks about 50 pseudo-labelled frames. **Expected scoreboard change:** AL at least +2 points equal-app recall over RND. PL a further +2 points, with equal-app precision no worse than −0.05. **Stop:** if pseudo-labels miss more than 30% of spot-checked cards, do not train on them. The teacher would teach the student to miss cards.

## Conclusion

The project's own forensics have already done the hard part. They moved the diagnosis from "too few layouts" to "large artwork cards with no box". The literature's strongest low-label results (copy-paste, self-training, structured randomisation) all work by putting more realistic target-domain pixels in front of the model, and that is the lever the project has not pulled. The cheapest decisive test is E2's equal-row-count art swap, because it separates content from layout, which every earlier data experiment left confounded. The process changes matter just as much. Until the benchmark grows in apps and arms are compared paired and app-clustered, a real 3-point gain and seed noise look the same. That is exactly how D1 ended up "better" with overlapping intervals. Before scaling any winner into the shipped Core ML model, settle the YOLO11 AGPL question.
