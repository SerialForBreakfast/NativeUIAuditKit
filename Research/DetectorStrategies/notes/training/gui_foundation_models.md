# GUI Foundation Models, Public UI Datasets and Teacher-Student Labeling for a Small On-Device UI Detector

Research note (2026-11-27). Method caveat: arxiv.org and huggingface.co were blocked by this session's network policy, so I could not open full papers or model cards. The findings below come from search-engine summaries of those primary pages (arXiv abstracts and HTML, ICLR pages, Microsoft and Apple research pages) and from the OmniParser GitHub README, which I did fetch. I did not see the specific per-table numbers myself. Where I could not confirm a number, I moved it to Gaps.

## (a) Large public UI datasets usable for pretraining: sizes, licenses, and evidence of transfer

### Takeaway
Web-derived corpora are the largest and cheapest source of free box labels: WebUI has about 400k pages, OmniParser's set has 67k pages, and UGround has 10M elements. WebUI showed that pretraining on web pages measurably improves mobile element detection (VINS), and UGround showed that a grounding model trained only on web data generalizes to desktop and mobile. Apple TV data exists only inside Apple's Ferret-UI 2 corpus, which was human-annotated and not released as a detection dataset. No public tvOS detection dataset was found.

### Cited Findings
- **WebUI** (Wu et al., CHI 2023). 400k rendered web pages with automatically extracted metadata (accessibility tree), crawled over 3 months for about $500 — [arXiv 2301.13280](https://arxiv.org/abs/2301.13280); [project page](https://uimodeling.github.io). A third-party paper describes it as about 350k screenshots with HTML — [ControlGUI](https://arxiv.org/pdf/2502.03330).
- WebUI transfer result: an FCOS detector was pretrained on WebUI to predict element boxes and multi-hot labels from accessibility trees, then fine-tuned on VINS (mobile). The pretraining "significantly improved" mobile element detection. Unlabeled Rico screens were used for domain-adversarial feature transfer in the screen-similarity task — [arXiv 2301.13280](https://arxiv.org/abs/2301.13280); [HF paper page](https://huggingface.co/papers/2301.13280).
- **VINS** (Bunian et al., CHI 2021). Android and iOS screenshots, partly sourced from Rico, manually annotated. Reported mAP is 76.39% (AUC 79.02%) on a 450-image test set. On shared classes, VINS annotations gave 74.15 mAP@0.5 versus 48.08 for Rico view-hierarchy labels, a gain of more than 26 points. This shows that Rico's automatic hierarchy boxes are noisy — [arXiv 2102.05216](https://arxiv.org/pdf/2102.05216).
- VINS has 4,543 images and is the benchmark used in "GUI Element Detection Using SOTA YOLO Deep Learning Models" (Daneshvar & Wang, arXiv Aug 2024). That paper compares YOLOv5R7, v6R3, v7 and v8, and a review reports YOLOv5R7 as the best of these on VINS — [arXiv 2408.03507](https://arxiv.org/abs/2408.03507); [review](https://www.themoonlight.io/review/gui-element-detection-using-sota-yolo-deep-learning-models).
- A Roboflow Universe re-upload of VINS (13 classes) is labeled CC BY 4.0. This is the re-upload's license, not a confirmed license for the original release — [Roboflow](https://universe.roboflow.com/products-detection-xuygq/mobileapps-ui-elements-detection-vins/dataset).
- **CLAY** (Li et al., Google, CHI 2022). 59,555 human-annotated denoised layouts built on Rico screenshots, with object types such as BUTTON, IMAGE and CHECKBOX. It is hosted by Google Research. Its main purpose is to remove invalid and noisy Rico boxes — [arXiv 2201.04100](https://arxiv.org/abs/2201.04100); [GitHub](https://github.com/google-research-datasets/clay).
- **MUD** (Feng et al., CHI 2024). 18,132 UIs from 3.3k modern Android apps across 33 categories, gathered by LLM-guided app exploration. Noise was filtered automatically and then audited by humans. It is motivated by Rico's age (collected in 2017) and is evaluated on element detection and retrieval — [arXiv 2405.07090](https://arxiv.org/abs/2405.07090).
- **OS-Atlas** (ICLR 2025). The largest open cross-platform grounding corpus at release: more than 13M GUI elements over about 2.3M screenshots, covering Windows, macOS, Linux, Android and web. The web portion was filtered from 37M to 7.7M elements — [ICLR poster](https://iclr.cc/virtual/2025/poster/28423); [arXiv 2410.23218](https://arxiv.org/abs/2410.23218). A later paper (GroundCUA) marks OS-Atlas as not under a permissive OSI-style license — [arXiv 2511.07332](https://arxiv.org/abs/2511.07332).
- **UGround** (ICLR 2025 oral). 10M elements with referring expressions over 1.3M screenshots. About 95% is web (Common Crawl rendered pages, "Web-Hybrid"), about 5% Android (UIBert, AITZ), and 0% desktop. It still leads on desktop benchmarks, so training only on the web transferred. It reports up to a 20% absolute gain across six benchmarks — [arXiv 2410.05243](https://arxiv.org/abs/2410.05243); [ICLR slides](https://iclr.cc/media/iclr-2025/Slides/32062.pdf).
- **GroundCUA** (ServiceNow, ICLR 2026). 56K desktop screenshots from 87 apps in 12 categories, with every element annotated: more than 3.56M human-verified boxes. The HF card says MIT, but the package docs say "research and educational purposes only", so the license is ambiguous — [arXiv 2511.07332](https://arxiv.org/abs/2511.07332); [ICLR 2026](https://iclr.cc/virtual/2026/poster/10011105); [GitHub](https://github.com/xhluca/GroundCUA); [PyPI](https://pypi.org/project/groundcua/).
- **Ferret-UI 2** (Apple, ICLR 2025). The core set covers iPhone, Android, iPad, web and **Apple TV**. For iPhone, iPad and Apple TV, human annotators drew widget boxes and labels, and text came from OCR at confidence 0.5. Training data was then expanded with GPT-4o-generated tasks — [arXiv 2410.18967](https://arxiv.org/abs/2410.18967); [Apple ML](https://machinelearning.apple.com/research/ferret-ui-2). Coverage notes that transfer between mobile and TV/web was harder because of layout differences — [The Decoder](https://the-decoder.com/apples-new-ferret-ui-2-ai-system-can-control-apps-across-iphones-ipads-android-and-apple-tv/).
- **OmniParser interactable-region set**: 67k unique screenshots of popular webpages, with boxes taken from DOM trees of clickable elements — [Microsoft Research](https://www.microsoft.com/en-us/research/articles/omniparser-for-pure-vision-based-gui-agent); [arXiv 2408.00203](https://arxiv.org/abs/2408.00203).

### Inferences
- For this project, the most useful pretraining source is probably a web corpus (WebUI-style, or our own Playwright crawl of media and streaming sites with poster grids), with labels taken from the DOM. That gives large numbers of `img`/card boxes, which is exactly the failure mode (big poster/artwork cards). Fine-tune afterwards on the synthetic tvOS/iOS frames and the real frames.
- Rico-derived labels should be the CLAY-cleaned versions. The VINS-vs-Rico gap (74 vs 48 mAP) suggests raw hierarchy boxes add noise.
- Class taxonomies differ between datasets: WebUI uses accessibility roles, VINS has 13 classes, CLAY has about 25 types. The pretraining head will need mapping to the kit's classes, or a class-agnostic "element" plus "card/image" head.
- OS-Atlas, UGround and ScreenSpot are grounding datasets (instruction to point). They can still supply element boxes, but they are not exhaustively labeled, so missing boxes would act as false negatives in detection training. GroundCUA's annotate-every-element design is the exception.

### Gaps
- Licenses for Rico, the original VINS, ReDraw, WebUI, MUD, UGround and Android in the Wild were not confirmed (arxiv and HF were blocked). Check each repo's LICENSE before commercial use.
- Exact WebUI VINS mAP deltas and few-shot numbers were not retrieved.
- MUD's element-detection improvement numbers were not retrieved.
- Apple TV screenshot and box counts in Ferret-UI 2 were not retrieved. The Apple TV core set does not appear to be released as a standalone detection dataset.
- No public tvOS or Android TV detection dataset was found. Screen2Words, GUI-World, ScreenSpot and ReDraw were not covered in detail.

## (b) Big models as teachers or auto-labelers for unlabeled real screenshots

### Takeaway
The best ready-made UI box teacher is OmniParser's YOLO icon detector. Its newest version, icon_detect_v3 (YOLOv9-E, July 2026 retrain), is MIT-licensed; earlier Ultralytics-based versions are AGPL. VLMs (Ferret-UI 2, ScreenAI, UGround, OS-Atlas) mainly ground or describe one target at a time rather than exhaustively list boxes. General open-vocabulary detectors such as Grounding DINO and OWLv2 have no published GUI evaluations I could find. The standard pipeline is Autodistill/DART-style: teacher boxes, then VLM review, then train YOLO. GUI-specific accuracy numbers for that pipeline were not found.

### Cited Findings
- **OmniParser v1** (Lu et al., Microsoft, arXiv Aug 2024). A YOLO detector fine-tuned on 67k DOM-labeled webpages, a Florence-based icon captioner, and OCR. It improved GPT-4V on ScreenSpot, Mind2Web and AITW — [Microsoft Research](https://www.microsoft.com/en-us/research/articles/omniparser-for-pure-vision-based-gui-agent).
- OmniParser timeline from the README: V1.5 (Nov 2024) added finer small-icon detection and interactability prediction. V2 (Feb 2025) was trained on "a larger set of interactive element detection data" and reaches 39.5–39.6% on ScreenSpot Pro with GPT-4o. In July 2026, a YOLOv9-E region detector (`icon_detect_v3`) was retrained, and the detection and caption models are now MIT. Earlier Ultralytics-based icon detectors keep their AGPL license — [OmniParser README](https://raw.githubusercontent.com/microsoft/OmniParser/HEAD/README.md); [MSR V2 blog](https://www.microsoft.com/en-us/research/articles/omniparser-v2-turning-any-llm-into-a-computer-use-agent/).
- OmniParser V2 latency is about 0.6 s/frame on an A100 and 0.8 s on an RTX 4090, 60% faster than V1. This is acceptable for offline labeling — [MSR V2 blog](https://www.microsoft.com/en-us/research/articles/omniparser-v2-turning-any-llm-into-a-computer-use-agent/).
- **ScreenAI** (Google, IJCAI 2024, 5B). Its pretraining labels came from a self-labeling pipeline: a DETR-based layout annotator detecting IMAGE, PICTOGRAM, BUTTON, TEXT and other types, plus OCR and captioning. Human raters labeled only the fine-tuning data. Google released Screen Annotation, ScreenQA Short and Complex ScreenQA eval sets — [Google Research blog](https://research.google/blog/screenai-a-visual-language-model-for-ui-and-visually-situated-language-understanding/); [arXiv 2402.04615](https://arxiv.org/abs/2402.04615).
- **Ferret-UI 2**. CLIP ViT-L/14 with Gemma-2B, Llama3-8B or Vicuna-13B backbones, and adaptive N-gridding for high resolution. Its referring and grounding are competitive with GPT-4o, and it handles Apple TV. Gemma and Llama variants are reportedly on HF — [arXiv 2410.18967](https://arxiv.org/abs/2410.18967); [The Decoder](https://the-decoder.com/apples-new-ferret-ui-2-ai-system-can-control-apps-across-iphones-ipads-android-and-apple-tv/).
- **Autodistill** (Roboflow, open source). A base model (for example Grounding DINO) labels unlabeled images through an ontology, and a target model (for example YOLOv8) is trained on those labels. The guides give no accuracy numbers — [GitHub](https://github.com/autodistill/autodistill); [Roboflow guide](https://roboflow.com/train/grounding-dino-and-yolov8).
- **DART** (arXiv Jul 2024). Grounding DINO open-vocabulary boxes are reviewed by GPT-4o and then used to train YOLO. Synonym expansion of prompts more than doubled annotations with only a marginal change in confidence — [arXiv 2407.09174](https://arxiv.org/abs/2407.09174).
- A 2024 MDPI study using a Grounding DINO teacher and a YOLO student reports that auto-generated labels did not degrade performance (natural images, not GUI) — [MDPI Appl. Sci. 14(6):2232](https://www.mdpi.com/2076-3417/14/6/2232).
- Grounding DINO's headline is 52.5 AP zero-shot on COCO (natural images). GUI detection differs because elements are dense, overlapping and close together, so natural-image comparisons "might not apply" — [Grounding DINO GitHub](https://github.com/idea-research/groundingdino); [arXiv 2408.03507](https://arxiv.org/abs/2408.03507).

### Inferences
- Recommended teacher ensemble for the ~unlabeled real tvOS/iOS screenshots:
  1. OmniParser `icon_detect_v3` (MIT) for icons and controls.
  2. Grounding DINO or OWLv2 prompted with "poster", "movie artwork", "thumbnail card", "tile" for the large-card class OmniParser tends to ignore, since it was trained on clickable DOM elements.
  3. SAM 2 to tighten boxes.
  4. A VLM (Ferret-UI 2 Gemma-2B, or GPT-4o/Claude) to accept or reject each box and assign kit classes, DART-style.
  5. A quick human pass on disagreements.
- Weighted box fusion or consensus across teachers plus a confidence threshold, followed by self-training rounds with YOLO11n itself, is the common pattern. Exact gains for GUIs are unpublished.
- Licensing matters. AGPL weights (OmniParser v1/v2 Ultralytics, and Ultralytics YOLO11 itself) used only offline to label data probably do not contaminate shipped Core ML weights. The student, however, is YOLO11 (Ultralytics AGPL or enterprise license) regardless. Get legal review.

### Gaps
- No published accuracy (mAP or recall) for OmniParser, Grounding DINO, OWLv2, YOLO-World or Florence-2 as exhaustive GUI box labelers on mobile or TV screenshots was found.
- No published comparison of UI-TARS or OS-Atlas as box labelers was found. They are point and grounding models.
- No GUI-specific result for open-vocabulary-to-closed-set distillation into a small YOLO was found.

## (c) Focus and selection-state detection on TV and 10-foot UIs

### Takeaway
No academic paper on vision-based detection of the focused element in TV UIs was found. Industry design guidance confirms that focus is shown with stacked cues (scale-up, ring, shadow, color shift) and stays in the central 90% of the screen. Those cues suggest practical heuristics. Apple's own Ferret-UI 2 includes Apple TV screens, but transfer to TV was reported as harder.

### Cited Findings
- Fire TV guidelines: focus moves item by item with the D-pad, and the focused item should stay within the inner 90% of the screen (overscan) — [Amazon Fire TV design guidelines](https://developer.amazon.com/docs/fire-tv/design-and-user-experience-guidelines.html).
- TV UI guidance recommends stacking focus cues (thick ring, scale change, color shift) because there is no hover state and focus must be visible from 10 ft — [UI/UX Atlas](https://uiuxatlas.com/lessons/responsive/tv-and-10-foot-ui-design/); [Wikipedia: 10-foot UI](https://en.wikipedia.org/wiki/10-foot_user_interface).
- Some TV UIs hide the focus ring in certain states, such as a full-size video player (example in an open-source TV app PR) — [GitHub pharos PR #959](https://github.com/alisonjenkins/pharos/pull/959).
- Ferret-UI 2 covered Apple TV with human-annotated widgets, but cross-platform transfer between mobile and TV was weaker — [The Decoder](https://the-decoder.com/apples-new-ferret-ui-2-ai-system-can-control-apps-across-iphones-ipads-android-and-apple-tv/); [arXiv 2410.18967](https://arxiv.org/abs/2410.18967).

### Inferences
- Because the focus-picking failure happens when no box covers the focused card, the fix is mostly recall on large cards (section b). One option is a dedicated "focused-card" class trained directly. tvOS focus produces a distinctive appearance (scale of about 1.1x, parallax tilt, drop shadow, specular highlight), which is learnable as its own class from synthetic frames.
- Temporal cue: when consecutive frames are captured around a D-pad press, the frame difference concentrates on the old and new focused items, because they scale and change shadow. A difference mask can propose a focus box even when the detector misses it. This is a project-specific idea; I found no published evaluation of it.
- Fallback heuristic: among sibling cards in a row (same size and y-band), the focused one is larger and offset, so an outlier test on box size within a grid row can identify it.
- A VLM (Ferret-UI 2, or a cloud VLM) can be asked "which item is focused" offline to label focus on real frames, serving as a teacher for a focus head.

### Gaps
- No published dataset or benchmark of TV/10-foot UI focus or selected-state detection was found.
- No published work on frame differencing for GUI focus tracking was found in this search budget.
- Apple Screen Recognition (CHI 2021) was not re-examined (the team already knows it).

## (d) Web-rendered synthetic UI generation at scale and transfer to native apps

### Takeaway
Two results support web-to-native transfer. WebUI's web pretraining improved mobile (VINS) detection, and UGround's 95%-web training generalized to desktop and mobile grounding. Crawling cost was low (WebUI: about $500 for 400k pages), and DOM and accessibility trees supply boxes for free but noisily. Filtering matters: OS-Atlas kept only 7.7M of 37M web elements.

### Cited Findings
- WebUI: 400k pages for about $500 over 3 months, with automatic accessibility-tree labels. Pretraining then fine-tuning improved VINS detection, and unlabeled Rico data was used for domain-adversarial adaptation — [project page](https://uimodeling.github.io); [arXiv 2301.13280](https://arxiv.org/abs/2301.13280).
- UGround: Common Crawl pages rendered with HTML attributes and boxes. 95% web, no desktop data, yet it leads on desktop benchmarks — [ICLR 2025 slides](https://iclr.cc/media/iclr-2025/Slides/32062.pdf).
- OS-Atlas: web elements filtered from 37M to 7.7M, showing heavy cleaning of DOM-derived boxes is needed — [arXiv 2410.23218](https://arxiv.org/abs/2410.23218).
- OmniParser trained its detector only on DOM-labeled web pages (67k), and it is widely used on Windows and mobile screenshots — [Microsoft Research](https://www.microsoft.com/en-us/research/articles/omniparser-for-pure-vision-based-gui-agent).

### Inferences
- An HTML/CSS template generator that imitates tvOS (poster shelves, focus scale and shadow, top tab bar) and iOS, rendered with a headless browser at many resolutions, could cheaply add thousands of varied poster-card frames with exact boxes. It would complement the current ~6k synthetic frames. Crawling real streaming-service web UIs with DOM `img`/card boxes is a second source.
- Expect a domain gap (fonts, vibrancy, materials). Mitigations are fine-tuning on native synthetic frames and the auto-labeled real frames, plus domain-adversarial alignment as in WebUI.

### Gaps
- No quantitative study of web-to-tvOS (or web-to-iOS native) detection transfer was found.
- Effect sizes for WebUI's VINS improvement were not retrieved (arxiv blocked).
