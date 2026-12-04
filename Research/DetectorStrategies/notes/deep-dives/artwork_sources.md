# Artwork sources for synthetic tvOS poster/card slots: licences, procedural options, local generation cost, and legal caveats

Research date: 2026-11-27. Method: web search plus a few page fetches. Limits on access:
- huggingface.co and arxiv.org were not fetched directly. Claims sourced there come from search-result extracts and are labelled that way.
- unsplash.com did not resolve from this session (DNS blocked by the network policy). The Unsplash terms were therefore not read first-hand; to read them, unsplash.com has to be allowed in the session's network settings.
- Most licence facts below come from search extracts, not complete licence texts. Check each live page before relying on it.

## Q1. Openly licensed image collections for poster-like or thumbnail art

### Takeaway
The cleanest sources for a public MIT-style repo that may redistribute images are public-domain or CC0 material and CC BY material with per-image attribution:
- Library of Congress WPA posters and similar "no known restrictions" collections
- Wikimedia Commons PD-US film posters
- Blender Studio open-movie art (CC BY)
- Open Images, CC BY 2.0 per image, with no licence warranty from Google

Avoid these:
- TMDB-derived sets, including most Kaggle movie-poster datasets, because TMDB's API terms explicitly forbid ML training.
- Pexels bulk collection, which its API terms restrict for ML.
- Unsplash+.
- LAION.

COCO's images are not relicensed by COCO, so they work for training but are poor for redistribution.

### Cited Findings
**Library of Congress (WPA posters and other "Free to Use and Reuse" sets)**
- LOC has a current "Free to Use and Reuse: WPA Posters" page. The WPA made the posters from 1936 to 1943 for exhibits, community activities, theatre, and health and education programmes in 17 states plus DC — [LOC Free to Use: WPA Posters](https://www.loc.gov/free-to-use/wpa-posters)
- The archived LOC rights page (rev. 2000) says there are "no known restrictions" on WPA-made posters. It suggests the credit line "Library of Congress, Prints & Photographs Division, WPA Poster Collection, [reproduction number]" — [LOC archived rights page via UNT web archive](https://webarchive.library.unt.edu/eot2008/20080924083732/http:/www.loc.gov/rr/print/res/217_wpa.html)
- Item records carry "No known restrictions on publication". LOC still says it is the researcher's job to assess rights, and some items are thumbnail-only outside LOC because they are rights-restricted or unevaluated — [LOC item example](https://www.loc.gov/item/98516606); [LOC blog, free-to-use travel posters, 2017](https://blogs.loc.gov/loc/2017/04/free-to-use-and-reuse-travel-posters/)
- A secondary source says the collection has about 926 WPA posters, with high-resolution TIFFs downloadable — [My Modern Met](https://mymodernmet.com/library-of-congress-public-domain-material) (secondary, not verified against LOC)

**Wikimedia Commons public-domain film posters**
- Commons US rules: a work published before 1 Jan 1978 without a proper copyright notice (©/"Copyright"/"Copr." + year + owner) is public domain. A work published from 1978 to 1 Mar 1989 without notice is PD unless registered within 5 years — [Commons: Copyright rules by territory/United States](https://commons.wikimedia.org/wiki/Commons:Copyright_rules_by_territory/United_States)
- Example: the 1970 US poster for *Wanda* is tagged PD because it omitted a notice and was published in the US before 1978 — [File:Wanda (1970 US poster) (mirror domain)](https://en.wikipedia.com/wiki/File:Barbara_Loden%27s_Wanda_(1970_US_poster).jpeg)
- A template note says US posters copyrighted before 1964 are mostly PD because the copyright was not renewed — [Template:Non-free poster (mirror)](https://www.wikipedia.com/wiki/Template:Movieposter)
- Caveat: many poster files on English Wikipedia are tagged non-free or fair use, not PD. Only PD-tagged Commons files are safe. The search results came from mirror domains, so verify each file on commons.wikimedia.org.

**Blender Studio open movies (Big Buck Bunny, Sintel, Spring, etc.)**
- Blender Studio content is generally CC BY, © Blender Foundation. Each asset page states its own licence — [Blender Studio films](https://studio.blender.org/films/)
- Spring is explicitly CC BY 4.0 — [Spring about page](https://studio.blender.org/films/spring/pages/about/)
- Big Buck Bunny and Sintel are listed as CC BY 3.0 on Wikipedia's list of open-source films. The version differs by film — [List of open-source films](https://en.wikipedia.com/wiki/List_of_open-source_films)
- Suggested attribution: "(CC) Blender Foundation | studio.blender.org" — [Blender Studio Singularity licensing](https://studio.blender.org/projects/singularity/pages/licensing/)

**Open Images (Google)**
- Annotations are CC BY 4.0 (Google). Images are listed as CC BY 2.0, sourced from Flickr CC-BY images found in Nov 2015 — [Open Images README V2 (GitHub)](https://www.github.com/openimages/dataset/blob/main/READMEV2.md); [Open Images V4 paper, via search extract](https://arxiv.org/pdf/1811.00982v2.pdf)
- Per-image licence and author metadata are provided, which allows attribution — same sources
- Google: "we make no representations or warranties regarding the license status of each image and you should verify the license for each image yourself" — [Google Open Source Blog, 2016](https://opensource.googleblog.com/2016/10/introducing-open-images-dataset.html?m=0)

**COCO**
- Annotations are © COCO Consortium, CC BY 4.0. "The COCO Consortium does not own the copyright of the images. Use of the images must abide by the Flickr Terms of Use." Users "accept full responsibility" for copies of copyrighted images — [HF MSCOCO dataset card quoting COCO terms (search extract)](https://huggingface.co/datasets/shunk031/MSCOCO/raw/main/README.md)

**Unsplash**
- Unsplash+ terms bar using Unsplash+ content, including metadata, for any ML/AI purpose — [Unsplash+ Terms](https://unsplash.com/plus/terms); [Unsplash+ License](https://unsplash.com/plus/license)
- The free Unsplash License does not allow compiling images "to replicate a similar or competing service". An Unsplash help article says use "in connection with machine learning and/or artificial intelligence purposes" is restricted, but the search extract did not make clear whether this applies to the free licence — [Unsplash help article 2612332](https://help.unsplash.com/en/articles/2612332-what-do-you-mean-by-compiling-images-to-replicate-a-similar-or-competing-service); [Unsplash License](https://unsplash.com/license)
- Unsplash publishes a Lite dataset whose terms reportedly allow commercial ML training. The full dataset is non-commercial — [HF Unsplash Lite dataset commit (search extract)](https://huggingface.co/datasets/image-search-2/unsplash_lite_image_dataset/commit/c9ab866576b08dd92819e413fc0b3853757da304)

**Pexels**
- The Pexels License grants a non-exclusive, royalty-free right to use, copy and modify content for commercial or non-commercial purposes — [Pexels license (Greek locale)](https://pexels.com/el-gr/license)
- The Pexels help centre says the API may not be used to collect photos, videos or metadata at scale to train, fine-tune, evaluate or develop ML/AI models or datasets without explicit permission. Contributors can opt out of training — [Pexels help centre](https://help.pexels.com/hc/de-de/articles/27292485713945); [Pexels Terms of Service (updated 15 Nov 2024 per extract)](https://pexels.com/terms-of-service)

**TMDB and Kaggle movie-poster datasets**
- TMDB API Terms prohibit "Training or validating a machine learning or artificial intelligence system … using TMDB content, collecting data sets containing TMDB Content for such training or validation, or providing archived or cached data sets containing TMDB Content to another person". Commercial use requires a commercial API key — [TMDB API Terms of Use](https://themoviedb.org:443/api-terms-of-use); [TMDB developer FAQ](https://developer.themoviedb.org/docs/faq)

**Openverse**
- Openverse aggregates CC and PD media, including from Flickr. Each record carries licence, licence_url and attribution fields. The API reportedly filters by `license` (cc0, by, by-sa…) and `license_type` (commercial, modification) — [Openverse Catalog handbook](https://make.wordpress.org/openverse/handbook/openverse-catalog/); [Jentic Openverse API summary (third party)](https://jentic.com/apis/openverse.org/openverse.md)

**LAION**
- LAION-5B was taken offline after Stanford's Dec 2023 CSAM report. Re-LAION-5B (Aug 2024) removed 2,236 links to suspected CSAM and comes in "Research" and "Research-Safe" variants. LAION says it is meant for research — [LAION blog: Re-LAION-5B](https://laion.ai/blog/relaion-5b/); [TechCrunch 2024-08-30](https://techcrunch.com/2024/08/30/the-org-behind-the-data-set-used-to-train-stable-diffusion-claims-it-has-removed-csam)
- Reported counts of the original problem conflict: 1,008 links (LAION), 1,679 (TechCrunch), 3,226 suspected instances (404 Media) — [404 Media](https://www.404media.co/laion-datasets-removed-stanford-csam-child-abuse/)
- LAION is a link list only. The images keep their original, unknown copyright.

### Inferences
- Recommended tiers for a public repo:
  - **Redistributable:** LOC PD/no-known-restrictions, Commons PD-US, Blender CC BY (with an ATTRIBUTION file), Open Images CC BY 2.0 subset (keep the per-image author/licence CSV).
  - **Train-only, not committed:** COCO images.
  - **Avoid:** TMDB/Kaggle-TMDB, Pexels/Unsplash bulk scraping, Unsplash+, LAION.
- PD posters are mostly pre-1978 illustrated art. They look different from modern streaming key art (photo-composited faces, big title typography, 16:9 landscape tiles). Mixing in Open Images photos, as "photo thumbnails", and generated key art covers more of the look.
- For a detector of card bounding boxes, image content matters less than edges, aspect ratio and contrast at the card border. Licence-clean sources are probably enough (see Q2).

### Gaps
- Exact sizes: Open Images (about 9M images is the usual figure from memory, not confirmed here), the Commons PD film-poster category count, and the LOC poster collection total. None of these were confirmed from primary pages.
- The current wording of the free Unsplash License on ML use could not be read (unsplash.com blocked).
- Kaggle movie-poster datasets were not checked one by one. Most are believed to be TMDB or IMDb scrapes, but this is not verified.
- No specific "OpenMovie"-style dataset of openly licensed modern key art was found.
- Album art and app icons: no openly licensed bulk source was researched. Likely options are Commons PD album covers, Openverse, and procedural or generated icons.

## Q2. Procedural alternatives, and does realism matter for detection transfer?

### Takeaway
Poster-layout datasets exist, but their licences are restrictive or unclear:
- PKU PosterLayout: images CC BY-SA 4.0, annotations behind a release agreement.
- CGL-Dataset: no licence found.

The sim-to-real detection literature suggests randomised, non-photoreal textures work well, and that real-derived patch textures beat flat colours by about 5 AP. Fully procedural posters (gradients, typography, shapes) plus some real-patch texture are therefore a defensible baseline. No UI-specific study isolating texture realism was found.

### Cited Findings
- PKU PosterLayout (CVPR 2023):
  - 9,974 poster-layout pairs and 905 canvases; 42,611 images in total (7.37 GB, including inpainted versions and saliency maps).
  - Images are CC BY-SA 4.0. Layout annotations need a signed release agreement.
  - Sourced from e-commerce posters and image banks.
  - [PKU PosterLayout project page](https://mipl.pku.edu.cn/PosterLayout/PosterLayout.html)
- CGL-Dataset: 60,548 inpainted posters with layouts (54,546 train / 6,002 test) and 121,000 clean canvases. Collected "with formal authorization" from e-commerce platforms. No licence statement was found — [search extracts of CGL papers, e.g. arXiv 2303.15937](https://arxiv.org/pdf/2303.15937)
- DreamStruct generated synthetic slides and UIs and trained element recognisers on them. Synthetic data beat human-annotated data on mAP. Pretraining on synthetic data then fine-tuning on 50 real samples raised mAP from about 47.2% to 52.4%. The gain is credited to code variation plus image retrieval and generation, not diffusion alone — [DreamStruct, arXiv 2410.00201 (search extract)](https://arxiv.org/pdf/2410.00201)
- Tremblay et al. (NVIDIA): domain randomisation with non-realistic textures, random lighting and pose transferred to real-world detection — [arXiv 1804.06516 (search extract)](https://arxiv.org/pdf/1804.06516v2)
- Conditional Patch-Based Domain Randomization (IROS 2022) uses random real-image patches as textures. It beats the best prior DR technique by 4.94 AP (detection) and 6.71 AP (segmentation) on YCB-M — [Birmingham repository](https://research.birmingham.ac.uk/files/177697714/IROS_2022_CPDR_Camera_Ready_Submitted_Version.pdf)
- An industrial detection study found that domain randomisation is viable versus photorealistic PBR, and that domain knowledge about object-related aspects helps — [Eversberg & Lambrecht, Sensors 2021 (PMC)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8659618/)
- Another study found that "the sole influence of textures is insufficient to cause the observable performance gap alone" — [Bielefeld DataNinja paper](https://biecoll.ub.uni-bielefeld.de/index.php/dataninja/article/download/1175/1170)

### Inferences
- Practical recipe: in each card slot, render a mix of procedural posters (gradient or noise backgrounds, random title typography, silhouettes, vignette) and real-patch textures (crops of CC BY or PD photos). The patch-DR result suggests real patches add a few AP over flat or procedural fills.
- The real risk is false positives and negatives on cards whose art looks like the background or UI chrome, such as dark key art on dark tvOS backgrounds. Contrast variety matters more than semantic realism.
- PosterLayout canvases (CC BY-SA) can be redistributed with share-alike. Whether including them obliges share-alike on derived synthetic screenshots is a question to settle before committing them.

### Gaps
- No study was found that compares realistic versus procedural fills for UI or screen-element detection specifically.
- CGL-Dataset licence unknown.

## Q3. Local image generation on Apple silicon: throughput and weight licences

### Takeaway
Measured numbers are sparse and come mostly from community reports:
- SDXL on Core ML: about 20 s per 1024² image on an M2 Ultra.
- FLUX.1-schnell via mflux: about 15–30 s per 1024² image on M2 Ultra or M3/M4-class chips.

That is about 2–4 images per minute per Mac at 1024², and much more at the 300–600 px sizes poster slots need. FLUX.1-schnell (Apache 2.0) is the cleanest licence for commercial training-data generation. SDXL Turbo and SD3.5 are under the Stability Community License, which is free for organisations under $1M revenue. FLUX.1-dev weights are non-commercial, and its terms on outputs have been revised and are disputed.

### Cited Findings
**Throughput**
- Apple ml-stable-diffusion SDXL base at 1024×1024, Core ML (July 2023 benchmarks, macOS 14 beta, median of 5 runs) — [HF blog: SDXL Core ML (search extract)](https://huggingface.co/blog/stable-diffusion-xl-coreml); [apple/ml-stable-diffusion](https://github.com/apple/ml-stable-diffusion):

  | Mac | Time per image | it/s |
  |---|---|---|
  | M2 Ultra | 20 s | 1.11 |
  | M1 Ultra | 25 s | 0.89 |
  | M2 Max | 37 s | 0.57 |

- Apple's first-party table stops at the M2 generation — [modelfit.io guide](https://modelfit.io/guides/local-image-generation-mac/) (secondary)
- The mflux README reportedly listed about 20 s for an M3 Max (@karpathy), about 25 s for an M2 Max 96 GB, and about 19 s for an M4 Max, with the model and settings unspecified — [mflux PyPI/GitHub (search extract)](https://pypi.org/project/mflux/)
- Another extract reports FLUX.1-schnell 4-bit at 1024² taking under 15 s on an M2 Ultra and about 30 s on an M3 Pro — [rentamac.io](https://rentamac.io/flux-ai-mac/) (secondary)
- An M4 Max user reports about 30 s for schnell at 2 steps via mflux — [r/FluxAI via redlib](https://redlib.ssps.io/r/FluxAI/comments/1kyv79p/can_anyone_verify_what_is_the_expected_speed_for)
- Draw Things, FLUX.1-dev, same configuration: M4 Max about 170 s versus M3 Ultra about 87 s — [MacRumors thread](https://forums.macrumors.com/threads/m4m-and-m3u-for-image-generation-speed-sd-flux-etc.2454524/)
- Draw Things, SDXL at 1024² on a 16 GB M2 Pro: about 25–40 s — [insiderllm guide](https://insiderllm.com/guides/stable-diffusion-mac-mlx/)
- Schnell works well at 2–4 steps, dev at 20–25 — [mflux (search extract)](https://github.com/filipstrand/mflux)
- mflux today: the live README fetched on 2026-11-27 has no timing table. It lists many newer models alongside FLUX.1 (FLUX.2 4B/9B, "FLUX 3 Image Klein", Qwen Image 2.1, Z-Image, Iris-3B, etc.). Several have 4–8-step turbo variants. mflux itself is MIT. At least one listed model (DreamLite) has non-commercial weights — [filipstrand/mflux](https://github.com/filipstrand/mflux). Model names are reported as fetched; their licences were not checked.
- FLUX.2 Klein 4B: about 105 s per 1024² image on an M3 Max, per several pages — [lilting.ch](https://lilting.ch/en/articles/flux2-klein-apple-silicon)
- Draw Things announced "Lightning Draft" interactive generation on the M5 Max. No figures were captured — [Draw Things releases](https://releases.drawthings.ai/p/introducing-lightning-draft-interactive)

**Licences**
- FLUX.1 [schnell]: Apache 2.0, usable for personal, scientific and commercial purposes — [BFL FLUX.1-schnell model card (search extract)](https://huggingface.co/black-forest-labs/FLUX.1-schnell/blob/1f812dfb732c3e503e7e7b191e43b2a7789a3fda/README.md?code=true)
- FLUX [dev] Non-Commercial License:
  - The original version allowed outputs to be used for any purpose, including commercial. The weights are non-commercial — [FLUX.1-dev NC licence mirror](https://open.windriver.com/info/uni-license-list/licenses/flux-1-nc.html)
  - v2.0 was "last updated November 25, 2025" per the extract — [BFL FLUX [dev] Non-Commercial License v2.0](https://bfl.ai/legal/non-commercial-license-terms)
  - A Kontext-dev discussion quotes a version that excludes payment arising from outputs, then says it was reverted — [HF discussion (search extract)](https://huggingface.co/black-forest-labs/FLUX.1-Kontext-dev/discussions/6)
- Stability AI Community License: research, non-commercial and commercial use of Core Models is free for individuals and organisations under $1M annual revenue. An Enterprise licence is needed above that. SD3.5 and SDXL Turbo are both listed under it — [Stability license page](https://stability.ai/license); [Stability license update](https://stability.ai/news/license-update)
- The SDXL Turbo model card still says "non-commercial or research purposes under this license" and points commercial users to Stability. This conflicts with the Community License listing — [SDXL Turbo model card (search extract)](https://huggingface.co/stabilityai/sdxl-turbo)

### Inferences
- Rough throughput estimate (assumption, not measured): poster slots on a 1920×1080 tvOS screenshot are about 250–600 px wide, so generating at 512² or 768×432 is enough. Diffusion cost scales roughly with pixel count, so schnell at 512² with 2–4 steps should be about 4× faster than at 1024². On an M2/M3/M4 Max that is plausibly 3–6 s per image, or about 10–20 images per minute, and about 5–10k images per overnight run. Benchmark on the target Mac before planning around this.
- Licensing preference for a public repo that ships generated images: FLUX.1-schnell (Apache 2.0) first. SD-family Community License models are acceptable for organisations under $1M revenue, but their redistribution terms need checking. Avoid FLUX.1-dev and non-commercial models such as DreamLite.
- Generated "movie posters" may by chance contain trademarks or celebrity likeness (Getty v Stability found SD sometimes output Getty watermarks; see Q5). Prompt for generic, fictional titles and faces, and filter outputs.

### Gaps
- No controlled images-per-minute benchmark was found for schnell, SDXL Turbo or SD3.5 on Apple silicon. Most numbers are anecdotal, with unclear quantisation, step counts and resolution.
- No DiffusionKit (Argmax) benchmark was retrieved.
- The SDXL base 1.0 licence (CreativeML OpenRAIL++-M) was not re-checked in this session.
- The licences of the newer mflux-supported models (FLUX.2 Klein, Qwen Image, Z-Image, etc.) were not verified.

## Q4. Evidence that diffusion-generated training images help or hurt detection (UI, screenshot, document domains)

### Takeaway
Direct evidence is thin. Synthetic UI and slide data clearly helps element detection, as in DreamStruct, but the gains come mostly from code-rendered or composited layouts with retrieved or generated imagery. No study was found that isolates diffusion-generated artwork as filler content for UI detection.

### Cited Findings
- DreamStruct (2024): see Q2. Synthetic slides and UIs beat human-annotated data on element-recognition mAP, and synthetic pretraining plus 50 real samples gave 47.2% to 52.4% mAP. The data mixes code variation with image retrieval and generation — [arXiv 2410.00201 (search extract)](https://arxiv.org/pdf/2410.00201)
- MetaMorph/Syn (Fraunhofer): 125k synthetic lo-fi UI sketches made by compositing human-drawn elements. Detection reached 63.5% mAP on real sketches, and 84.9% in a later version. This is compositing, not diffusion — [Fraunhofer publica](https://publica.fraunhofer.de/signposting/describedby/3e5f11aa-542c-4719-943c-a758b2c0975e)
- ControlGUI (2025): Stable Diffusion with dual adapters generates GUIs, released as a 72.5k-GUI dataset. No detection mAP is reported — [arXiv 2502.03330 (search extract)](https://arxiv.org/html/2502.03330v2)
- AutoGUIWorld (2026) uses image generators as visual world models for GUI agents. It is not a detection study — [arXiv 2610.01215 (search extract)](https://arxiv.org/pdf/2610.01215)

### Inferences
- In this pipeline the detector's target (the card box) comes from the compositor, not the generator. Diffusion only supplies interior texture, so the usual risk of generated training data, wrong labels, does not apply. The main risk is a distribution gap, for example generated art being too clean, saturated or centred. Mixing generated, real CC/PD and procedural fills hedges against that.
- Run a quick ablation: train on procedural-only, real-patch, and generated fills, then evaluate on real media-app screenshots. That will settle the question for this domain faster than more literature search.

### Gaps
- No paper found that measures diffusion-generated content inside synthetic UI or screenshot compositions for detection. No document-domain study (e.g. diffusion-filled figures in DocLayNet-style synthesis) was retrieved.

## Q5. Legal and ethical caveats of training on copyrighted posters captured from real apps (summary, not legal advice)

### Takeaway
US case law in 2025–26 splits:
- Training on lawfully acquired works for a transformative generative model was held fair use (Bartz v. Anthropic).
- Training a non-generative competing tool was not (Thomson Reuters v. Ross).

In the EU and Germany, the TDM exception covered building a training dataset (Kneschke v. LAION, upheld on appeal Dec 2025), subject to machine-readable opt-outs whose standard is unsettled. Redistributing captured posters in a public repo is a separate act, not covered by any of these rulings, and it is the main exposure for this project.

### Cited Findings
- Bartz v. Anthropic (N.D. Cal., 23 Jun 2025, Judge Alsup): training on lawfully acquired books was transformative fair use. Pirated-library acquisition went to trial. Practitioner takeaway: ensure training data is lawfully acquired — [Bloomberg Law](https://news.bloomberglaw.com/litigation/mixed-anthropic-ruling-builds-roadmap-for-generative-ai-fair-use); [Ropes & Gray, Jul 2025](https://www.ropesgray.com/en/insights/alerts/2025/07/a-tale-of-three-cases-how-fair-use-is-playing-out-in-ai-copyright-lawsuits)
- Thomson Reuters v. Ross:
  - D. Del., Feb 2025: no fair use for a non-generative competing legal search tool; commercial and not transformative.
  - A Third Circuit affirmance is reported. The ABA (Sep 2026) reads the case as narrower than headlines and distinguishes generative training.
  - [ABA Business Law Today, Sep 2026](https://www.americanbar.org/groups/business_law/resources/business-law-today/2026-september/thomson-reuters-v-ross-one-year-later/)
  - Note: the extracts disagree on procedural status. Verify on the docket.
- Getty v. Stability AI (UK High Court, Nov 2025):
  - Largely against Getty, which dropped its primary training claim for lack of evidence that training happened in the UK.
  - Some outputs bore Getty trademarks.
  - Permission to appeal on the meaning of "infringing copy" was granted Dec 2025.
  - [Press Gazette AI rulings tracker](https://pressgazette.co.uk/media_law/ai-legal-rulings/)
- Kneschke v. LAION:
  - LG Hamburg (27 Sep 2024, 310 O 227/23) held that dataset creation was covered by the TDM exceptions.
  - OLG Hamburg rejected the appeal on 10 Dec 2025. The photographer's natural-language opt-out was not shown to be machine-readable at the time of the 2021 download.
  - The court read the AI Act's reference as confirming that TDM covers AI-training dataset creation.
  - Commentators disagree on whether the ruling reaches training itself or only the preparatory steps.
  - A Danish court (Oct 2025) treated an HTML policy as a possibly valid reservation.
  - [Bird & Bird, 2025](https://cm.twobirds.com/en/insights/2025/germany/higher-regional-court-hamburg-confirms-ai-training-was-permitted-(kneschke-v,-d-,-laion)); [Kluwer Copyright Blog, LAION Round 2](https://legalblogs.wolterskluwer.com/copyright-blog/laion-round-2-machine-readable-but-still-not-actionable-the-lack-of-progress-on-tdm-opt-outs-part-1/); [EU IP Helpdesk, 2024-10-15](https://intellectual-property-helpdesk.ec.europa.eu/news-events/news/data-mining-and-eu-copyright-legal-framework-laion-decision-2024-10-15_en)
- Platform terms add a separate contractual layer, for example TMDB's explicit ML ban (Q1) and Pexels' API restriction. They can bind users even where copyright law might permit TDM — [TMDB API Terms](https://themoviedb.org:443/api-terms-of-use)

### Inferences
- Lowest-risk posture for a public MIT repo:
  - (a) Commit only PD, CC0 or CC BY artwork (with attribution) and self-generated schnell outputs.
  - (b) If real-app screenshots with studio key art are used for evaluation or training, keep them out of the repo. Store them privately and publish only boxes or labels and scripts.
  - (c) Respect platform ToS for anything scraped.
- A UI detector does not reproduce poster expression, which helps the transformative-use argument in the US. But Ross shows that non-generative commercial tools are not automatically safe, and the facts differed there (direct competitor, copying of headnotes).
- EU TDM Article 4 (commercial) depends on lawful access and no opt-out. Screenshots of subscription apps raise lawful-access and ToS questions beyond copyright.

### Gaps
- The full text of the EU AI Act and DSM Directive Art. 4 was not retrieved, and the opt-out standard remains unsettled.
- No source found that addresses screenshots of streaming apps as training data specifically, or the Apple/tvOS developer terms on screenshot use.
- The current status of Thomson Reuters v. Ross on appeal and of the Getty appeal is unconfirmed.
