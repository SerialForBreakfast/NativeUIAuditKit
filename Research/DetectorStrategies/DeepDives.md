# Fill the posters, then find focus geometrically

The deep dives keep the earlier report's main bet and change most of the ways it would be tested. **Realistic artwork in poster slots is still the best untried lever for the tvOS detector.** It is new only for that detector, though. The iOS detector already tried native artwork, and its replay follow-up was rejected because false positives rose from 4,346 to 7,786. A tvOS art arm therefore needs a precision guard, not only a recall target. Every card on a Fixture poster screen today is a copy of one content template, so varying content per card is also new. Reading the pinned Ultralytics 8.4.124 source changes four planned tests. `copy_paste` does nothing on box-only labels, so real-crop pasting has to be done offline. Test-time augmentation runs only in PyTorch, mirrors UI text and cannot ship in Core ML, so the earlier TTA arm is withdrawn. Checkpoints store only fp16 EMA weights and `best.pt` is picked on mAP50-95 alone. And `resume=True` is not an exact continuation, so H2 arm C's "exact checkpoint resume" option cannot be delivered as worded. On focus, the new evidence adds a cheap route that needs no training. Shelves are equal-size lattices, so a focused card the detector missed can be inferred from its neighbours: a gap in the lattice, an odd one out in the row, or a title baseline that drops. Frame differencing and XCUITest `hasFocus` labels can confirm it. Each of these needs a reliability check, because platform focus APIs are known to disagree with what is visibly focused. All results stay provisional until Joe approves them. Every arm keeps 2 seeds and a pre-stated scoreboard change, and benchmark apps (Swiftfin, Plozz, Strimr, TVSettings, HeadBoard) never enter training, crops, pools or label harnesses used for training.

## Earlier recommendations: four confirmed, seven changed, three withdrawn

The earlier report ranked 13 candidates and proposed four experiments ([earlier report](TrainingStrategies.md)). The table below gives each one's status in light of the four deep dives. "Confirmed" means the new evidence supports the recommendation as written. "Changed" means the idea stands but the method, cost or expected effect moves. "Withdrawn" means it should not be run as proposed.

| Earlier recommendation | Status | What changed and why |
|---|---|---|
| Real or generated artwork in poster slots (rank 3, E2) | **Changed** (still the top detector lever) | New for the tvOS detector only. iOS ARTWORK204, REPLAY216/217 and FocusRing ARTPARITY595 already used realistic art. iOS replay regressed on precision, so a false-positive guard is added. Per-card content variation is added. Fixture has no confirmed asset importer, so an offline in-slot fill is the fallback. The licence-safe sources and generation cost are now known. |
| "Read the unread ARTWORK204/STYLE210 results first" | **Resolved** | STYLE210 is UIPageControl style coverage, not artwork. ARTWORK204 and WORKER-213 were iOS-only. WORKER-213's numeric outcome is not in this checkout. |
| Copy-paste of real card crops (rank 4) | **Changed** | Confirmed that the built-in version is a no-op on box labels. Real-crop pasting becomes offline compositing. Polygon conversion is a separate, low-ranked ablation, because it also changes geometric augmentation. Copy-paste has never been tried on any model. |
| Seed soup (rank 1, E1 SOUP arm) | **Changed** | Still free to evaluate. The weights are fp16 EMA, so upcast them before averaging and re-estimate BatchNorm. Expect less, because EMA already smooths. |
| Test-time augmentation (rank 2, E1 TTA arm) | **Withdrawn as a shippable arm** | PyTorch-only, flips left-right (mirrors text), and ignored for Core ML. It is kept only as an offline teacher setting for pseudo-labels. |
| Last-N-epoch SWA via `save_period` | **Confirmed, with details** | `epochN.pt` files are 0-indexed fp16 EMA snapshots, and they keep optimizer state. |
| Hold out poster rows as calibration | **Confirmed and strengthened** | `best.pt` fitness is mAP50-95 only, measured on D1-only calibration rows. The benchmark uses recall at IoU ≥ 0.5. |
| Stage-2 fine-tune with replay (rank 5, E3) | **Confirmed** | Build the replay set as an explicit list, because `fraction` takes the alphabetically first N files. `freeze=N` semantics are now known. |
| Repeat-factor sampling (rank 8) | **Changed** | There is no sampler. The only routes are duplicating paths (dedupe behaviour unverified) or a custom loader. `cls_pw` weights classes, not images. |
| Assigner topk/beta, P6 head (rank 10) | **Changed (costlier)** | The assigner is hardcoded at topk = 10, alpha = 0.5, beta = 6.0. There is no YOLO11 P6 config. A custom YAML builds, but most of the head would train from scratch. It stays diagnostic-only. |
| Pseudo-labels and active learning (ranks 6–7, E4) | **Confirmed** | Ultralytics has no built-in semi-supervised support, so an external loop is needed. Still gated on Joe's authority. |
| H2 arm C "exact checkpoint resume" | **Changed** | `resume=True` restores the optimizer, EMA and scheduler, but not RNG state or raw weights. It can only be reported as "resumed". |
| One-off worker and batch-size profile | **Withdrawn** | On MPS, workers are forced to 0 and AutoBatch is disabled. `cache='ram'` stays. |
| AMP as a speed lever on the Mac | **Withdrawn** | `check_amp` returns False on MPS, so training is always fp32. |
| Sibling-size outlier and frame-difference focus proposals | **Confirmed and expanded** | Now covers lattice completion, odd-one-out scoring, title-baseline breaks, change-type gating and API-plus-difference labels. |
| Ignore regions, FDA/PASTA, web and public-dataset pretraining (ranks 9, 11–13) | **Unchanged** | Not re-examined by the deep dives. |

## Ultralytics 8.4.124 turns three planned arms into code work

A source read of the pinned version (the one in `scripts/requirements-yolo-eval.txt`, with smoke tests and no training) settles several questions the earlier report could only infer ([verification note](notes/deep-dives/ultralytics_verification.md)).

### Built-in copy-paste cannot deliver real crops

**`CopyPaste.__call__` returns early whenever an image has no polygon segments**, before it chooses between `flip` and `mixup` mode (`ultralytics/data/augment.py:1922-1932`). A smoke test confirmed this. With box-only labels, two boxes went in and two came out in both modes. With 4-point polygon labels in `flip` mode, four boxes came out ([verification note](notes/deep-dives/ultralytics_verification.md)). Polygon conversion has to cover every file. A file that mixes polygon and box rows is marked corrupt. A dataset where only some files have segments silently drops all segments (`data/utils.py:335-339`, `data/dataset.py:245-252`).

Conversion also has side effects. Once segments exist, `RandomPerspective` recomputes boxes from the transformed polygons, and its candidate-area threshold drops from 0.10 to 0.01. So "polygon labels" is itself a recipe change and needs its own control arm. Three further limits make the built-in route a poor fit for this project. `flip` mode pastes mirrored copies of the image's own objects, so mirrored text appears. `mixup` mode pastes objects from another sampled training image, and real frames are 0.35% of D2, so it almost never pastes real pixels. And `close_mosaic` disables copy-paste for the last 10 epochs. The earlier idea of pasting NewsTV and Photo Guessing Game card crops into synthetic shelves therefore becomes an offline compositing script that writes ordinary box labels. Both trainers hard-code `copy_paste=0` today ([train_detector604.py](../../scripts/train_detector604.py) line 123), and no compositing script exists ([artwork overlap note](notes/deep-dives/artwork_overlap.md)).

### TTA, checkpoints and fitness reshape the "free checks"

TTA in 8.4.124 runs three passes: scale 1.0, scale 0.83 with a **left-right flip**, and scale 0.67. **For exported formats such as Core ML, validation warns and ignores it** (`nn/tasks.py:531-591`, `engine/validator.py:197-199`). A TTA gain could not ship, and the flip pass mirrors UI text that the H2 recipe deliberately never flips ([H2Recipe666](../Plans/H2Recipe666.md)). TTA stays useful only as a teacher setting for offline pseudo-labelling.

Every checkpoint (`last.pt`, `best.pt`, `epochN.pt`) is written from one snapshot. That snapshot holds **only the EMA weights in fp16**, with the raw model stored as `None` (`engine/trainer.py:712-763`). The EMA decays at 0.9999 with a 2,000-update ramp. A seed soup or an SWA average is therefore an average of already-smoothed fp16 EMA weights. Upcast to fp32 first, re-estimate BatchNorm on training rows, and expect a smaller effect than the published SWA gain over raw weights. `save_period` is disabled by default. When it is set, it names files by the 0-indexed epoch. Those files keep optimizer state, because only `last.pt` and `best.pt` are stripped ([verification note](notes/deep-dives/ultralytics_verification.md)).

**Fitness for `best.pt` is mAP50-95 alone** (`utils/metrics.py:1007-1010`). H2 picks the best epoch on 435 D1-only calibration rows ([H2Recipe666](../Plans/H2Recipe666.md)). So the chosen epoch rewards tight boxes on D1-style frames, while the benchmark rewards IoU ≥ 0.5 recall on media apps. The cheapest process fix for every later fit is to save per-epoch weights and select offline on a held-out poster and real calibration split using recall at 0.5. That rule has to be written before scoring, because it is a recipe change against D1.

### Resume, MPS and sampling limits

`resume=True` restores the optimizer, GradScaler, EMA, `best_fitness`, epoch and scheduler position. It **rebuilds the live weights from the fp16 EMA** and saves no RNG state. The shuffle and augmentation stream therefore replays from the seed. `EarlyStopping` also restarts its patience count (`engine/trainer.py:139, 417, 1011-1087`). H2 arm C's option 1 ("exact checkpoint resume") cannot be exact. If Joe picks it, both seeds must be chunked identically, the result must be labelled "resumed", and `time=` must be avoided, because it rebuilds the schedule from measured speed. Even then, arm C against the unchunked arm B would confound model size with chunking. Option 2, dropping arm C, is the cleaner choice unless Joe values the YOLO11s answer above that confound.

Four smaller facts change costs and designs. **On MPS, AMP is off, workers are forced to 0 and AutoBatch is disabled** (`utils/checks.py:998-999`, `engine/trainer.py:164-165`). The levers left are `cache='ram'` (which caches resized images, after a check that 1.5× the estimate fits in RAM) and shorter stage-2 fits. **`fraction` keeps the first `round(N × fraction)` files of the sorted list**, which would bias any replay subset by filename. **No image-level or repeat-factor sampler exists.** Only class-level `cls_pw` loss weighting does, and it cannot up-weight "screens with large posters" because poster cells share the `cell` class with every other grid. Finally, `rect=True` sorts by aspect ratio and turns shuffle off. The project's `none` augmentation, used by D1 and H2 arm A, sets `rect=True, mosaic=0` ([train_detector604.py](../../scripts/train_detector604.py) lines 68–71). Those arms therefore see batches in a fixed order every epoch, which is worth recording when comparing their seed spread with arm B's.

For large-object changes, YOLO11 detection builds its assigner with **topk = 10, alpha = 0.5, beta = 6.0 hardcoded** in `v8DetectionLoss`, overriding the class defaults of 13/1.0/6.0 (`utils/loss.py:338-369`). This resolves the earlier alpha conflict. Changing these values needs a custom trainer. **There is no `yolo11-p6.yaml`.** A custom P6 YAML builds (4.11M parameters at scale n, strides 8–64), but pretrained weights would transfer only to layers 0–6, so most of the head would start from scratch. That untested inference makes P6 a confounded experiment. It stays behind the one-hour anchor-count diagnostic.

## Realistic artwork is new only for the tvOS detector

The overlap review confirms that realistic art has never been tested on the 10-role tvOS detector, and it shows what the nearest precedents found ([artwork overlap note](notes/deep-dives/artwork_overlap.md)). On iOS, ARTWORK204 built a 256-slot generated library and captured 96 MediaCardGrid frames ([ArtworkModelImprovement204](../Plans/ArtworkModelImprovement204.md)). **The REPLAY217 evaluation then rejected both artwork-plus-replay candidates. Run 034 retained full-frame AP50 0.872 against 0.900, with 7,786 false positives against 4,346.** Richer pixels taught the iOS model to fire on more things. On tvOS, ARTPARITY595 used Fixture art editions for FocusRing. It found that flat and brushed artwork score the same, but that concerns focus confusion, not box recall. Its detector arm E1 was deferred because Programme frames had at least 3 unlabelled text items each ([ArtParity595](../Plans/ArtParity595.md)). Artwork realism was deprioritised, never rejected: "not proven to improve model quality yet" ([GeneratedMediaAssets](../Plans/GeneratedMediaAssets.md)).

The current H2 poster rows also have a gap the earlier report missed. `poster_variant` varies only geometry. **It copies one content template into every card on a screen** and re-randomises only its seed, title and background gradient ([fixture_recipes604.py](../../scripts/fixture_recipes604.py) lines 71–139). Real shelves show a different picture in every card. What the seed actually draws lives in TTR's Fixture renderer, outside this repository, so it has to be checked there. Fixture also has no confirmed way to load arbitrary images. A scene binding from recipe fields to asset IDs was designed, but TTR's acknowledgement is pending ([GeneratedMediaAssets](../Plans/GeneratedMediaAssets.md)). The art arm therefore has two routes. Route one waits for TTR to support per-card assets. Route two fills the labelled `picture` and card boxes of already-captured poster frames offline. That keeps the boxes exact, but it can paint over the scrims, titles and focus shadows the renderer produced, so the fill must stay inside the artwork rectangle.

### Licence-safe sources and FLUX.1-schnell keep the art arm cheap

The artwork-source survey sorts sources into three tiers for a public repository ([artwork sources note](notes/deep-dives/artwork_sources.md)).

| Tier | Sources | Use |
|---|---|---|
| Commit with provenance | Library of Congress "free to use" posters ([LOC](https://www.loc.gov/free-to-use/wpa-posters)), PD-US film posters verified on Commons ([Commons US rules](https://commons.wikimedia.org/wiki/Commons:Copyright_rules_by_territory/United_States)), Blender Studio CC BY art ([Blender Studio](https://studio.blender.org/films/)), Open Images CC BY 2.0 with per-image author records ([Open Images](https://www.github.com/openimages/dataset/blob/main/READMEV2.md)), self-generated FLUX.1-schnell outputs | Art fill, procedural and real-patch textures |
| Train only, never commit | COCO images (not relicensed by COCO), real-app captures and crops from them | Local training |
| Avoid | TMDB and TMDB-derived Kaggle sets (ML training explicitly banned: [TMDB terms](https://themoviedb.org:443/api-terms-of-use)), Pexels API bulk collection ([Pexels help](https://help.pexels.com/hc/de-de/articles/27292485713945)), Unsplash+ ([terms](https://unsplash.com/plus/terms)), LAION ([Re-LAION](https://laion.ai/blog/relaion-5b/)), FLUX.1-dev weights | — |

**FLUX.1-schnell is Apache 2.0**, the cleanest model licence for commercial training-data generation ([BFL model card](https://huggingface.co/black-forest-labs/FLUX.1-schnell/blob/1f812dfb732c3e503e7e7b191e43b2a7789a3fda/README.md?code=true)). SD3.5 and SDXL Turbo fall under Stability's Community License, which is free below $1M annual revenue ([Stability](https://stability.ai/license)). The SDXL Turbo model card still says non-commercial, though, so that conflict should be settled first. The only first-party throughput figure is Apple's 2023 Core ML table: **SDXL at 1024² takes 20 s on an M2 Ultra and 37 s on an M2 Max** ([apple/ml-stable-diffusion](https://github.com/apple/ml-stable-diffusion)). Community reports put schnell via mflux at about 15–30 s per 1024² image on recent Max and Ultra chips ([mflux](https://pypi.org/project/mflux/); [rentamac](https://rentamac.io/flux-ai-mac/)). Poster slots on a 1920×1080 screen are about 250–600 px wide. The note's unmeasured estimate is therefore 3–6 s per image at 512². At that rate a 1,000-image library takes 1–2 h; at the measured 1024² rates it takes 4–8 h. Either is small next to a 22 h fit. ARTWORK204's library design (roles × subjects × compositions × dark/bright × sparse/busy, with 64 distractor slots) can be reused directly ([ArtworkModelImprovement204](../Plans/ArtworkModelImprovement204.md)).

How much realism matters is still open. Patch-based domain randomisation with real-image textures beat the best prior randomisation by **4.94 AP** on YCB-M ([CPDR, IROS 2022](https://research.birmingham.ac.uk/files/177697714/IROS_2022_CPDR_Camera_Ready_Submitted_Version.pdf)). Another study found that texture alone cannot explain a sim-to-real gap ([Bielefeld](https://biecoll.ub.uni-bielefeld.de/index.php/dataninja/article/download/1175/1170)). No UI study isolates the fill. The defensible fill is therefore a mix of schnell key art, PD and CC BY photos, and procedural posters, with **contrast variety as the explicit design goal**: dark art on dark tvOS backgrounds is the hard case for a card-border detector. Prompts should name fictional titles and faces, and outputs should be filtered for logos.

On the legal side, US rulings split: transformative generative training was held fair use in Bartz v. Anthropic, but a non-generative competing tool was not in Thomson Reuters v. Ross ([Ropes & Gray](https://www.ropesgray.com/en/insights/alerts/2025/07/a-tale-of-three-cases-how-fair-use-is-playing-out-in-ai-copyright-lawsuits); [ABA](https://www.americanbar.org/groups/business_law/resources/business-law-today/2026-september/thomson-reuters-v-ross-one-year-later/)). In Germany, building a dataset was held to fall under text-and-data mining, subject to machine-readable opt-outs ([Bird & Bird](https://cm.twobirds.com/en/insights/2025/germany/higher-regional-court-hamburg-confirms-ai-training-was-permitted-(kneschke-v,-d-,-laion))). Redistribution is a separate act and the larger exposure. **Real-app captures, and any card crops cut from them, stay out of the public repository**; publish only labels and scripts. `PROVENANCE.md` records no image sources today, and ADR-0019 already says a generated image "is not automatically cleared", so every art pack needs a provenance entry before admission ([ADR-0019](../ADR-0019-Batched-Renderer-and-Asset-Pipeline.md)). One loose end: the sources note assumes an MIT-style repository, but `Licenses/` holds only `AGPL-3.0.txt`. The attribution rules above apply either way, and CC BY-SA material such as PKU PosterLayout ([project page](https://mipl.pku.edu.cn/PosterLayout/PosterLayout.html)) should wait until someone decides whether share-alike reaches derived screenshots.

## Focus can be found from the shelf lattice, without a box

The focus deep dive accepts the earlier diagnosis. In 7 of 10 S0n wrong picks, no detector box covers the focused card, so the useful methods are those that produce a box or a decision *without* the detector's card box ([focus note](notes/deep-dives/focus_strategies.md)). Apple publishes no focus constants. The documented cues are consistent, though: the focused item is larger with a deeper shadow, `.borderless` lockups get lift, a specular highlight and gimbal motion, and **"the button's title and any nearby section titles automatically move out of the way of the button's image as it scales up on focus"** ([Apple media-catalog sample](https://developer.apple.com/documentation/swiftui/creating-a-tvos-media-catalog-app-in-swiftui.md); [HIG](https://developer.apple.com/design/human-interface-guidelines/focus-and-selection.md)). The same sample builds shelves from equal-size lockups at 40 pt spacing with `containerRelativeFrame(count: 6)`. It disables scroll clipping so that the focused item can grow past its row. Only one item has focus at a time ([About focus interactions](https://developer.apple.com/documentation/uikit/about-focus-interactions-for-apple-tv.md)).

That layout regularity supports three single-frame rules that are not in the tried inventory. **Lattice completion** clusters detector boxes into rows and fits pitch and size. A slot that is missing, enlarged or lifted then becomes a candidate box of about 1.05–1.15× the lattice size, which is fed to the existing selector. **Odd-one-out scoring** z-scores each row member on width, height, top-edge lift, the luminance band below the box, and the gap to its neighbours. This works where FocusRing fails: unfocused bright art that scores 1.000 on FocusRing still has the same *size* as its neighbours. **Title-baseline breaks** use the text detector, which already works well, to find the column whose title sits below the row's median baseline. None of these has published TV validation. The scale factor is an inference from Android TV's documented 1.025–1.1× ([Android TV focus](https://developer.android.com/design/ui/tv/guides/styles/focus-system)) and from forum practice. The project should measure per-style ratios on native `.borderless`, `.card`, `TVPosterView` and `adjustsImageWhenAncestorFocused` renders. Three failure cases need a fallback to appearance cues: single-item rows, hero headers, and tvOS 26 `.glass` buttons, which render Liquid Glass "regardless of whether the button has focus" ([PrimitiveButtonStyle.glass](https://developer.apple.com/documentation/swiftui/primitivebuttonstyle/glass.md)).

Two temporal and labelling routes turn this into training data. **Difference-mask proposals** threshold the change between frames taken before and after a D-pad press. A focus move produces two blobs along the press direction, the new focus being the one ahead. The mask is then classified so that FOCUS348's lost movements (444→372) are not repeated: two-blob is a move, a uniform row shift is a scroll (use flow-compensated residuals), a near-total change is a transition such as a tab-bar auto-select, and no change is `movementDidFail`. GUI-video work segments actions with frame similarity ([arXiv 2302.00886](https://arxiv.org/pdf/2302.00886)), but no TV accuracy exists. **An XCUITest focus-walk harness** presses `XCUIRemote` through each screen. After each press it records the screenshot and the frame of the element where `hasFocus == true` ([tvOS automation guide](https://alexilyenko.github.io/apple-tv-automated-tests)). TTR-instrumented apps can log `UIFocusSystem.didUpdateNotification` with timestamps ([UIFocusSystem](https://developer.apple.com/documentation/uikit/uifocussystem.md)). Frames where `hasFocus` returns nothing during fullscreen playback, which per the HIG shows no focus, can fill the `known_no_focus` set, which today has only 2–9 screens.

The reliability warnings are concrete. On Roku, WebDriver's focused element has been reported as the last node flagged focused, and after lazy loading it named the row while the tile was what looked focused ([Roku community](https://community.roku.com/t5/Roku-Developer-Program/Roku-automation-framework-getFocusedElement-does-not-return-correct-focused-element/m-p/731217)). tvOS UI tests have documented quirks: no tap support, missing tab-bar identifiers, and SwiftUI-in-collection-view focus bugs ([forum 741731](https://developer.apple.com/forums/thread/741731); [forum 782094](https://developer.apple.com/forums/thread/782094); [forum 815915](https://developer.apple.com/forums/thread/815915)). It is also unverified whether `XCUIElement.frame` reports the scaled or the layout frame. **Accept a harness label only when the API frame overlaps the difference-mask blob for that press, and queue disagreements for review.** The disagreement rate is itself the reliability measurement. Two scope limits follow from project rules. First, Swiftfin is a benchmark app. The focus note lists it as a harness candidate, but harness output from Swiftfin or any benchmark app can only feed evaluation labels, with Joe's decision, never training. Second, a focus-walk frame labels one box. It cannot train the detector alone, because unlabelled controls train as background, which is exactly why `batch-v1` was rejected ([H2Recipe666](../Plans/H2Recipe666.md)). Harness frames serve focus scoring, selector training and the no-focus set. They enter detector training only after full labelling or gated pseudo-labelling.

## Revised ranking puts the art swap and lattice rules first

Runner hours are my estimates. They come from H2's measured 390 s per epoch for the arm A recipe and 640 s for the arm B recipe on 5,728 rows ([H2Recipe666](../Plans/H2Recipe666.md)), scaled linearly by row count. Adding the ~1,900 remaining `poster-v1b` rows (335 recipes at the pilot's ~5.75 rows per recipe) puts an arm B-recipe fit at about 24 h. **That is at the 86,400 s validator maximum.** Because resume is not exact, the fit cannot be cleanly split either. The follow-up arms should therefore use the arm A recipe unless arm B wins clearly.

| Rank | Candidate | Track | Status | Runner hours (2 seeds) | Main risk |
|---|---|---|---|---|---|
| 1 | Lattice completion + odd-one-out + title baseline on existing boxes | Focus (H3) | New | ~1 h eval | Rules overfit the 31 development layouts; tune on Fixture and training apps only |
| 2 | Equal-row art swap with per-card content variation | Detector (H2) | New for tvOS detector | ~58 h (arm A recipe, ~7,650 rows) + 1–8 h generation | Precision drop, as on iOS REPLAY217 |
| 3 | Offline compositing of real card crops | Detector | New on any model | ~29 h | Only 20 real frames (19 NewsTV): overfits one look |
| 4 | Stage-2 fine-tune, real oversampled + replay | Detector | Variant of tried | ~6 h | Forgetting (R5 kept 5/30) |
| 5 | Difference-mask proposals with change-type gating | Focus | Extends TEMPORAL544 | ~2 h + capture | Settle time unknown; scrolls |
| 6 | XCUITest focus-walk harness, cross-checked labels | Focus labels | New | Capture time | API/visual mismatch; training apps only |
| 7 | Seed soup (fp32 upcast, BN re-estimate) | Detector | New | ~1 h | Seeds do not share a basin |
| 8 | Gated pseudo-labels + active learning | Detector | New, gated | ~6–45 h | Teacher misses the very cards needed |
| 9 | Per-epoch saving + recall-based selection on media calibration | Process | New | 0 (disk) | Changes comparability with D1 |
| 10 | Polygon-label conversion, then built-in `copy_paste` | Detector | New | ~43 h (2 arms) | Changes affine augmentation; mirrors text in `flip` mode |
| 11 | Repeat-factor via path duplication | Detector | New | ~22 h | Dedupe behaviour unverified |
| 12 | Assigner / custom P6 | Detector | New, costly | 1 h diagnostic first | Custom trainer; head from scratch |
| — | TTA as a shipped arm; MPS worker/AMP tuning | — | Withdrawn | — | Not available in Core ML or on MPS |

## Revised first experiments

These run after H2 arms A and B are scored. They are follow-up arms under H2 (detector) and H3 (focus) and add no hypothesis. Each needs Joe's admission, and results stay provisional until he approves them. "Start" means the better H2 arm, seed-matched. Every arm uses seeds 371 and 372, `manifest-31layouts.json`, `tvbench.py eval --roles` and S0n focus. Expected changes are written before admission. Benchmark apps never enter training data, crops, art packs, pseudo-label pools, AL pools or training-side harness captures. Every new fit sets per-epoch saving.

### E1: free checks on H2 weights

**Question:** do averaging, epoch choice, and lattice focus rules help with no training?

| Arm | Model or rule | Question |
|---|---|---|
| S371, S372 | Start, `best.pt` | Baseline |
| LAST | Start, `last.pt` | Did mAP50-95 on D1 calibration pick the wrong epoch? |
| SOUP | Mean of both seeds, fp16→fp32, BN re-estimated on train rows | Do the seeds share a basin? |
| LAT | S0n + lattice completion, odd-one-out, title baseline on Start boxes | Can focus be found where the card has no box? |

- **Cost:** about 2 h. No labels. Freeze the LAT thresholds on Fixture and training-app frames before scoring the 31 layouts.
- **Expected change:** SOUP recall at least the better seed. LAT focus +3 of 58 over S0n on the same boxes, with no extra wrong picks. LAST within ±2 points of `best.pt`.
- **Stop:** SOUP recall below 0.5 means drop soups. If LAT adds wrong picks on known no-focus screens, keep the rule off. With only 2–9 such screens, that check is weak, so say so.

### E2: art swap at equal rows

**Question:** are large-card misses caused by artwork content rather than layout?

| Source | Rows | Content |
|---|---|---|
| D2 | 5,728 | As admitted |
| `poster-v1b` | about 1,900 | Remaining poster recipes 15–349 |
| Art pack | 1,000–2,000 images | FLUX.1-schnell key art + LOC/Commons PD + Blender/Open Images CC BY + procedural; provenance recorded; varied contrast |
| Calibration | about 200 new poster rows | Held out, so selection sees media |

| Arm | Data | Question |
|---|---|---|
| P0 | D2 + `poster-v1b`, current seeded art | Control at equal rows |
| P1 | Same frames, art pack in each card, different per card | Does realistic, varied art matter? |

- **Route:** TTR per-card assets if available, otherwise an offline in-slot fill of the `picture` boxes.
- **Cost:** about 58 h of fits with the arm A recipe, 1–8 h of generation (benchmark it first), and a licence review.
- **Expected change (P1 vs P0):** artwork pictures +8 of 51, poster cells +5 of 68, S0n focus +2 of 58. **Equal-app precision no worse than −0.03, and media-screen false positives no more than +20%** (the iOS lesson). Plozz no worse than P0.
- **Contradicted:** gain under 2 points on both seeds.

### E3: real-crop compositing (offline copy-paste)

**Question:** do real card pixels add to generated art?

| Arm | Data | Question |
|---|---|---|
| C0 | E2 winner | Control |
| C1 | C0 + crops of the 20 real frames pasted into synthetic shelves at real scale, focus shadow kept | Do real crops transfer beyond NewsTV? |

- **Cost:** about 29 h plus a compositing script. Crops stay private.
- **Expected change:** poster cells +3 of 68. No app below −3 points.
- **Optional, only if C1 is supported:** G0 (all labels written as 4-point polygons, `copy_paste=0`) against C0 checks the augmentation side effect (expected ±1 point). G1 (G0 + `copy_paste`, `mixup` mode) checks the built-in route (expected +1 point at most). Do not use `flip` mode, because it mirrors text.

### E4: stage-2 fine-tune with replay

**Question:** do 20 real frames transfer when no longer drowned at 0.35%?

| Arm | Data per epoch | Recipe | Question |
|---|---|---|---|
| R0 | 1,000 replay rows from an explicit list (not `fraction`) | lr0 = Start/10, 30 epochs | Does continued training alone help? |
| R1 | R0 + 20 real frames × 10 (about 5:1) | Same | Does real oversampling help? |
| R2 | R1 + `freeze=N` (freezes modules 0…N−1; check N against `yolo11.yaml`) | Same | Does a frozen backbone limit drift? |

- **Cost:** about 6 h. No new labels.
- **Expected change (R1 vs R0):** equal-app recall +2, poster cells +3 of 68. Fixture buttons at least 90% of Start.

### E5: focus labels from training apps

**Question:** can real focus labels be generated reliably at scale?

| Step | Work |
|---|---|
| Measure | Per-style focus scale and shadow ratios from native Fixture/TTR renders |
| Harness | XCUITest walk of NewsTV, TVCatalog and Photo Guessing Game: screenshot + `hasFocus` frame per press |
| Cross-check | Accept a label only if it overlaps the difference-mask blob for that press; queue the rest |
| Use | Selector and LAT tuning, `known_no_focus` frames; detector training only after full labelling |

- **Cost:** capture time on Maximum-mini-TTR, plus Joe's review of disagreements.
- **Decision rule (pre-stated):** if API and difference agree on under 80% of presses, use the harness only as a review queue.
- **Expected change:** at least 10 `known_no_focus` screens available for scoring.

Gated pseudo-labels and active learning (earlier E4) follow unchanged, with one change: the teacher is the best E2–E4 model with Ultralytics TTA run offline in PyTorch, and none of its output goes to Core ML.

### Numbers to treat as unverified

| Claim | Problem |
|---|---|
| schnell 15–30 s per 1024² image; 3–6 s at 512²; 1–8 h per library | Community reports; the 512² figure is an unmeasured estimate |
| SDXL Turbo licence | Model card (non-commercial) conflicts with the Community License listing |
| Focus scale 1.05–1.15× | Inferred from Android TV docs and forum practice; no Apple value |
| `PrimitiveButtonStyle.card` applies Liquid Glass on focus; XCUIRemote works in the Simulator only | Search extracts, single sources |
| Duplicate paths survive in a txt train list | Not verified in code |
| P6 weight transfer to layers 0–6 only; BN re-estimation needed after averaging | Inferred, not tested |
| Runner hours and the 24 h arm-B-recipe estimate | Linear scaling from H2 timings |
| WORKER-213, Run035, ART599 outcomes | Not in this checkout |
| Earlier literature effect sizes (SWA, Copy-Paste, X-Paste, LVIS RFS, Efficient Teacher) | Still search-extract only |

## Conclusion

The deep dives move the project's uncertainty from "which idea" to "which implementation". The art swap and real-crop compositing were never blocked by evidence. They were blocked by plumbing: a renderer that clones one template per screen, an importer that does not exist yet, and an augmentation that silently does nothing on box labels. Building those pieces is the actual work, and the iOS precedent says to judge the result on false positives as much as on recall. Several "free" checks turned out not to be free. TTA cannot ship, soups average smoothed fp16 weights, and the `best.pt` rule optimises a metric the benchmark does not use. The best zero-training lever is now on the focus side. Treating a shelf as a lattice turns the detector's reliable unfocused-neighbour boxes into evidence about the one box it misses.

Two process consequences reach beyond these experiments. Per-epoch saving and a pre-registered, recall-based selection rule should become the default for every fit, because they make SWA, epoch audits and media-aware selection cost nothing later. And the 24 h validator ceiling combined with inexact resume means that larger data or larger models will soon force a choice: accept "resumed" runs as a labelled recipe change, or keep fits on the cheaper arm A recipe. Joe should make that choice before arm C or E2 is submitted, not after a fit hits the limit.
