# Artwork realism and copy-paste: overlap with earlier NativeUIAuditKit work

Scope: does the report's proposal (E2) overlap earlier work? It proposes (a) filling synthetic poster slots with real or generated artwork and (b) pasting real card crops into synthetic shelves ([report](../../TrainingStrategies.md), table rows 3–4 and section E2). All sources are local repository paths. `reports/work/` holds only `FOCUS-VISUAL-01` in this checkout, so most linked handoffs and result JSONs could not be read.

## What did the earlier artwork, style and augmentation campaigns test, with which data and model, and what did they find?

### Takeaway
Realistic and generated artwork has been tested before, but only in two places: the **iOS 41-class detector** (ARTWORK200/204, WORKER213, REPLAY216/217) and the **tvOS FocusRing classifier** (ARTPARITY595, ART598/599). The tvOS detector arm (ARTPARITY595 E1) was deferred because its labels were incomplete. STYLE210 and AUGMENT47 are not artwork experiments. No copy-paste of real crops was ever trained.

### Cited Findings
- **ARTWORK200 (iOS).** `GeneratorArtworkCampaign` v1 has 96 recipes. Two layouts (grid, detail), two themes, two densities and seeds 200–203 are each rendered under 3 conditions: `procedural`, `low` and `busy`. The low and busy conditions use one low-detail and one busy asset — [NativeUIDatasetGenerator/Sources/GeneratorArtwork.swift](../../../../NativeUIDatasetGenerator/Sources/GeneratorArtwork.swift) lines 27–41.
- **DETECTOR207 card-crop diagnostic (iOS).** Prediction-derived card crops, run back through the detector, recovered 33 imageView matches with no lost matches. They also added 7 false positives, and lower-detail AP fell. This was inference on crops, not training on pasted crops — [Research/BestPractices.md](../../../BestPractices.md) ~line 397.
- **ARTWORK204 (iOS).** This campaign builds a generated asset library with 256 slots: 4 roles (poster, thumbnail, avatar, backdrop) × 8 subjects × 2 compositions × 4 dark/bright × sparse/busy treatments. It allows at most 256 generation calls, and 64 of the slots are "distractor challenges" (border/glow, white panel, text-like pattern) — [Research/Plans/ArtworkModelImprovement204.md](../../../Plans/ArtworkModelImprovement204.md) lines 64–113.
- ARTWORK204 also delivered 96 qualified native frames on October 6. The frames are MediaCardGrid only, made from 8 thumbnail families × 2 themes × 2 densities × 3 conditions (`procedural`, `t1`, `t2`). They split 60 train / 24 validation / 12 abstract diagnostic, by asset family — same file, lines 128–148; split code in `GeneratorArtworkSplitCampaign` (GeneratorArtwork.swift lines 58–79).
- **WORKER-213 (iOS ROI detector).** The control is 512 old ROI examples plus 60 repeats of them. The treatment is the same 512 plus 60 new native artwork frames. Both start from Run022 and train for 10 epochs with no augmentation on CUDA. The hypothesis is that "adding … native artwork examples improves imageView recognition". The doc says this is "NOT an isolated causal clutter experiment" — ArtworkModelImprovement204.md lines 155–172. **I found no numeric 213 outcome in any readable .md.**
- **REPLAY-216/217 (iOS).** The follow-ups used 1,509 ROI rows plus 60 native frames (runs 031–034). The independent 217 evaluation "rejects both candidates". Run 034 scored retained full-frame AP50 0.87236 against 0.89997 for Run022, with 7,786 false positives against 4,346. A REPLAY219 / Run035 intervention followed; its outcome was not found — same file, lines 465–500 and 665–705.
- **STYLE210 (iOS).** STYLE210 adds native **UIPageControl style** coverage: 144 recipes and new layouts `account-summary210` and `document-stack210`. It was compared on ROI crops (Run027 control vs Run028 treatment, 1,509 slots each). It is not artwork. Of 14 persistent misses, the extra windows clipped 13 targets and left out 1, so they were failures of the crop stage, not of learning the style — [Research/Plans/Run013Evaluation.md](../../../Plans/Run013Evaluation.md) lines 1095–1254; [BestPractices.md](../../../BestPractices.md) ~line 4846.
- **AUGMENT47 (full-screen focus detector FSF).** Only translation and scale augmentation were tested. Translation-only FSF003 localized 8/46 real cases with 19 known-unfocused detections, against a baseline of 1/46 with 46. Translation plus scale (FSF004) reached 9/46 but with 68 known-unfocused detections — [Research/Plans/FocusAugmentation47.md](../../../Plans/FocusAugmentation47.md).
- **ARTPARITY595 (tvOS detector and FocusRing).** The data are TTR "real-looking" Fixture scenes: Field Atlas, Cinema Programme and Field School, with art sets A and B for training. Art set C and Matchday Replay are held out by lineage. One pass gives 36 frames. At baseline both v3 and PILLS560 R5 scored 0/8. FocusRing scores unfocused bright artwork at 1.000 and a plain background crop at 0.998. "Flat and brushed artwork give identical scores, so detail alone does not explain the failure." Experiment E3 tests artwork variety by comparing edition A alone with A+B at the same geometry, as a FocusRing experiment — [Research/Plans/ArtParity595.md](../../../Plans/ArtParity595.md).
- The ARTPARITY595 amendment of 2026-11-07 found at least 3 unlabelled text items per Programme frame. Detector arm **E1 therefore "waits for complete labels. No detector training on these frames now"**. Only FocusRing E2 went ahead, as a HARDNEG596 arm — same file, amendment section.
- **ART598/599 (FocusRing and HARDNEG596 fits).** On 9 development frames, the Programme arm scored 7 vs 2 correct at seed 371 and 9 vs 0 at seed 372. Seed 371 lost both earlier shelf successes. The mixed hard-negative arm scored 5 and 8. "Existing Standard raw-proposal comparisons did not show an improvement." All of this is provisional. ART599 then set up a matched bright-vs-dark neighbour intervention (dark artwork pixels +128). I found no outcome for it — [Research/ArtworkComparison599.md](../../../ArtworkComparison599.md), [Research/ArtworkExperiments598.md](../../../ArtworkExperiments598.md).
- **ADR-0034.** This ADR is about how button/cell roles are projected and scored. It is not about artwork realism. Its native cue experiment holds artwork *identical* across a custom Button, a `.card` Button and a collection cell, and it keeps training on hold — [Research/ADR-0034-Artwork-Target-Localization-and-Role.md](../../../ADR-0034-Artwork-Target-Localization-and-Role.md).
- **Earlier FocusRing work with procedural art.** NativeFocusEffectSpike26 used procedural artwork seeds: city, orbit and collage for training and checkerboard for evaluation — [Research/Plans/NativeFocusEffectSpike26.md](../../../Plans/NativeFocusEffectSpike26.md) line 21. FDR-010 scored 0/32 on artwork — [tried_inventory](../training/tried_inventory.md) line 142.
- **No copy-paste anywhere.** Both detector trainers hard-code `copy_paste=0`: [scripts/train_detector604.py](../../../../scripts/train_detector604.py) line 123 and [scripts/train_yolo.py](../../../../scripts/train_yolo.py) lines 154 and 258. No crop-paste or compositing script turned up among the scripts with copy/paste/crop names (generate_crop_triplets, proposal_crop_training421 and similar are crop *classifiers* or diagnostics).

### Inferences
- The claim "Real/generated artwork in poster slots: New" holds **for the tvOS 10-role detector only**. The iOS detector has already run a procedural-vs-asset native artwork comparison, and its replay follow-up regressed on retention. FocusRing has already trained on Fixture-native artwork editions.
- The ARTPARITY595 finding that flat and brushed artwork score the same concerns FocusRing's focus confusion. It does not test detector box recall on large cards, so it does not contradict E2.

### Gaps
- WORKER-213, REPLAY216, Run035 and ART599 numeric outcomes: their reports sit in `reports/work/…`, which is missing from this checkout.
- I could not confirm whether HARDNEG596's `hardneg-programme` arm included edition A+B variety (E3).

## What artwork do the generator and the Fixture poster recipes render, and where are the asset pipeline and licences?

### Takeaway
By default the iOS generator fills cards with a **flat, seeded-hue colour plus an SF Symbol**. Hash-verified PNGs are an opt-in. The tvOS Fixture poster recipes copy a single content template into every card and only re-randomise its `seed`, its `title` and the background gradient colours. What that seed actually draws is defined in TTR's Fixture code, which is not in this repository. No image-asset licences are recorded.

### Cited Findings
- `MediaCardGridTemplate` fills each card with `Color(hue: card.hue, saturation: 0.55, brightness: 0.75)`, where hue is `rng.next() % 1000 / 1000`, and draws `Image(systemName: card.symbolName)` when `card.artwork == nil`. Otherwise it draws the decoded `CGImage` with fit or fill — [NativeUIDatasetGenerator/Templates/MediaCardGridTemplate.swift](../../../../NativeUIDatasetGenerator/Templates/MediaCardGridTemplate.swift) lines 26–30, 102 and 151–164.
- `GeneratorArtworkCatalog` accepts at most 64 assets. Each must be a single-frame PNG with relative paths, a SHA256 match, the expected dimensions and no symlinks. `Placement` is `fit` or `fill` — GeneratorArtwork.swift lines 105–228.
- `poster_variant` varies only geometry. It picks a 2:3, 16:9 or square card shape, 2–7 columns, 1–3 rows, gap and position, then copies `comp['contents'][item['content']]` to every card. `mutate_composition` gives each copy a new `seed` (1–99999) and `title` and randomises the background gradient `colors` — [scripts/fixture_recipes604.py](../../../../scripts/fixture_recipes604.py) lines 71–139.
- H2's D2 describes the poster capture as "`grid-uniform-poster` (qualified 16 / 16) … seeded artwork and focus position" — [Research/Plans/H2Recipe666.md](../../../Plans/H2Recipe666.md) line 25.
- Fixture appearance presets include `artwork`, `photos_like`, `blank_placeholder`, `high_contrast`, `bright_unfocused` and `gray_placeholder` — fixture_recipes604.py line 41; [Research/Plans/LocalSimulatorFocusDevelopment.md](../../../Plans/LocalSimulatorFocusDevelopment.md) lines 55–57. TTR also ships built-in art editions selected with `--fixture-art-set-b/-c` and `--fixture-art-series`, with lineage kept in TTR `Docs/Research/ProgrammeEditions-v1/` — ArtParity595.md.
- The ADR-0019 pipeline runs "Big Dog artwork → reviewed hash-addressed asset pack → frozen scene campaign → native or explicitly procedural renderer → validated shards → NUIAK admission/export". It requires licences and provenance to be recorded, because "a generated or screened image is not automatically cleared" — [Research/ADR-0019-Batched-Renderer-and-Asset-Pipeline.md](../../../ADR-0019-Batched-Renderer-and-Asset-Pipeline.md) lines 65–82.
- **Generated assets that exist.** RENDER-202 accounts for 24 generated images. The reported 2,000-image library "is metadata-only here, not admitted data" — ArtworkModelImprovement204.md lines 18–23. The poster-sheet pilot (UI-SOURCE-177) produced 12 panels at 1672×941 instead of the requested 1920×1080 and is "not crop-qualified" — [Research/Plans/UIComponentIntake.md](../../../Plans/UIComponentIntake.md) lines 232–240; [Research/Plans/GeneratedMediaAssets.md](../../../Plans/GeneratedMediaAssets.md) lines 9–12. Local generation candidates include Apple CoreML Stable Diffusion — [Research/Plans/LocalImageGeneration201.md](../../../Plans/LocalImageGeneration201.md) line 70.
- **Licences.** `Licenses/` contains only `AGPL-3.0.txt`. PROVENANCE.md lists generator text from `ContentCorpus.swift` and records no image-asset sources. THIRD_PARTY_NOTICES.md has no image, photo or font entries — [PROVENANCE.md](../../../../PROVENANCE.md) §3.

### Inferences
- In the H2 poster rows, every card on a screen probably shares one content template that differs only by seed. Whether that seed produces procedural shapes, gradients or a bundled TTR art edition cannot be decided from this repository. This needs checking in TTR's `FixtureComposition` content renderer.

### Gaps
- The source recipe `grid-uniform-poster.json` is not in this checkout, so I could not read its content `kind`.
- I did not check `scripts/generate_tvos_dataset.swift` (the legacy 25-family tvOS generator) for card fills.

## Is there existing infrastructure to inject external images into Fixture or TTR compositions?

### Takeaway
On iOS, yes: a hash-bound asset-ID catalog is implemented. For Fixture, a scene binding from recipe fields to asset IDs was **designed but not confirmed as implemented**. Only TTR's built-in art editions are known to exist.

### Cited Findings
- iOS: `Recipe.assetID` resolves against the catalog and checks the asset's data role and ancestry group (GeneratorArtwork.swift lines 15–25 and 84–101). The `artwork204_campaign.py prepare|execute|qualify|review` flow captured the 96 frames.
- Fixture: ART-C proposes "a source-versioned scene binding mapping supported recipe fields to asset IDs, fit modes and metadata IDs", with Fixture resolving the IDs to files under one approved root. The plan adds: "verify TTR's real supported fields before calling it an implemented importer". Producer work was handed to TTR, and "acknowledgment [is] pending" — GeneratedMediaAssets.md lines 4–8 and 257–289.
- ARTPARITY595 asked TTR for "seeded variation: artwork family, detail level, palette" and for asset lineage per tile, which suggests no arbitrary-image field existed as of 2026-11-07 — ArtParity595.md, capability requests 3 and 5.

### Gaps
- Whether TTR has since added an asset-ID content field for Fixture compositions is unknown from this repository.

## Are there recorded reasons artwork realism was rejected or deprioritised?

### Takeaway
It was never rejected outright. It was deprioritised as low-priority and unproven, blocked on labels and licences, and kept behind the proposal and retention problems.

### Cited Findings
- "Low-priority, opportunistic work … it is not proven to improve model quality yet." Further spending is gated "on a useful matched result" — GeneratedMediaAssets.md lines 3 and 20–22 and the end of ART-D.
- "richer art cannot repair a proposal ceiling" — ArtworkModelImprovement204.md line 16.
- Detector training on artwork Fixture scenes was blocked by incomplete full-screen labels — ArtParity595.md amendment.
- On iOS, the artwork-plus-replay candidates were rejected for retention regressions (AP50 0.872 vs 0.900; false positives 7,786 vs 4,346) — ArtworkModelImprovement204.md line 681.
- On FocusRing, artwork detail alone does not explain the errors (flat = brushed) — ArtParity595.md.

### Inferences: what would be genuinely new
1. A matched, equal-row **tvOS detector** arm that changes only the art. The control keeps the H2 poster rows with their current seeded content. The treatment uses the same geometry with licence-recorded generated or bundled art, scored on large-card and picture recall. The nearest precedent is iOS WORKER-213.
2. **Offline copy-paste of real training-app card crops** into synthetic shelves. It is untried on any model, and `copy_paste=0` everywhere.
3. **Varying content per card** within one screen, since `poster_variant` currently clones a single template.

Reusable pieces: the ARTWORK204 library design and prompts, the ADR-0019 provenance rules, the iOS catalog loader as a reference design, and TTR's art editions A/B/C. The C editions and Matchday are held out and must stay out of training.
