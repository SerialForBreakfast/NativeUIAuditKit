# FOCUSHCF: queue templates for Focus and HCF detection

Date: 2026-12-12. Owner: Maximum-mini-NUIAK. Parents: tvbench-hcf-protocol-v1, H3FOCUS666, HARDNEG596, ADR-0026, ADR-0028.
Status: software qualification only. Every result is development evidence. No model acceptance or promotion.

## What this adds

Five research-spec-v2 templates that run on the existing research queue and end in one scorecard format, so the arms
can be compared on the same frames and gates.

| Arm | Jobs | What changes against the others |
|---|---|---|
| `hcf-rules` | rules, score | HCF ring and filled-row proposer (`hcf_outer_ring670`); unique or margin winner |
| `hcf-rules-model` | rules, rescore, score | FocusRing probabilities over the same rule proposals (or annotated controls) |
| `h3-arm-s` | selector-fit, selector-predict, score | Comparative selector (`comparative_focus604`) refit on detector boxes, nested filter optional |
| `h3-arm-f` | focused-decode, score | Detector `focused` class read from its own score |
| `hardneg` | rules, train, rescore, score | CPU FocusRing retrain on `hard` negatives (unfocused controls plus background) or the `plain` control (background only) |

Arm F does not train the detector. Detector training stays in T107 (`h3_queue_plan666.py`, about 8 hours on the Mac);
its detections enter this template as an `hcf-detections-v1` file with the detector weights pinned.

## Contracts

- `hcf-frames-v1` (`scripts/hcf_frames.py`): one record per frame with one of the four protocol states, the target box,
  layout, family and seed, role, resolution, focus style, profile evidence, `profileSource` (`capture`, `declaration`
  or `authored`) and `authored`. Built from annotation schema v1.3 sidecars, in a flat directory or a synthetic run
  (`annotations/`, `images/`, `cues/`). `layoutId` never includes the seed: the layout family, or family and position
  for a synthetic run. A focused control clipped only by the image edge stays `focused` with visibility `clipped`.
- `hcf-profile-declaration-v1`: schema v1.3 has no HCF focus style and no frame-level "no focus is verified" field.
  A small declaration file supplies the "no focus" meaning, whether the frames are authored, and the focus style when
  no `synth-hcf-cue-v1` sidecar gives one per frame (then annotation `increaseContrast` must agree with it). Its
  SHA-256 becomes `profileEvidenceSHA256` so the HCF proposer can run. Declared and authored profiles are never
  decision evidence: only `profileSource` `capture` on unauthored frames can make a scorecard decision eligible.
- Roles come from a hash of the layout family (60/10/30 train, calibration, development), so one layout family never
  crosses roles. Sealed test is never assigned automatically, and templates never score it (protocol section 6.6).
- Training steps (hardneg retrain, H3 arm S selector refit) refuse authored frames unless the description sets
  `allowAuthoredTraining`; the receipt then says `developmentOnly`. Every crop row's role must match its frame's role.
- `hcf-predictions-v1`: one row per evaluation frame with a band (`high_confidence_focused`, `low_confidence`,
  `no_pick`, `profile_unverified`). Only the first band is a pick.
- `hcf-state-scorecard-v1` (`scripts/hcf_state_scorer.py`): protocol metrics, Clopper-Pearson intervals from
  `hcf_metrics670`, a clustered bootstrap by `layoutId`, per-resolution and per-app slices, the obscured and unknown
  slices, a per-seed table, and a profile gate. Any pick on an unverified frame fails the arm. The gates file's
  `status` is copied into every scorecard.
- Gates live in `Research/Contracts/tvbench-hcf-gates-v1.json`:
  - `ttr-correct-picks`: HC correct coverage at least 0.95. Reading TTR's "95% picks" this way needs Joe's confirmation.
  - `hcf-precision`: HC precision at least 0.98.
  - `no-focus-false-picks`: at most 0.02 of verified no-focus frames get a pick.
  - A gate's bound is the worse of the one-sided 95% clustered bootstrap bound and the exact one-sided
    Clopper-Pearson bound, because the bootstrap collapses to 0 or 1 when nothing fails. So a 2% no-focus claim
    needs at least 149 error-free no-focus frames, and a 98% precision claim at least 149 correct picks.
  - A gate passes only when the point value and that bound both pass, at least 30 independent layouts were scored,
    and every scored frame is decision evidence; otherwise a passing gate reads `provisional_pass`.

## Running it

```
python3 scripts/hcf_frames.py build SIDECARS/*.json --declaration declaration.json --out frames.json
python3 scripts/focus_ring_cpu.py crops frames.json --out crops-hard --negatives hard     # hardneg arm only
python3 scripts/focus_ring_cpu.py init --seed 371 --out init.pt                          # or pin an existing checkpoint
python3 scripts/focus_hcf_templates.py catalog
python3 scripts/focus_hcf_templates.py preview description.json
python3 scripts/focus_hcf_templates.py register description.json
```

Registration never approves or starts a job. The `hardneg` training job also needs its run id in
`Research/ExperimentLog.md`, as every training job does. `focus_hcf_templates.catalog()` lists each arm's fields
and default parameters.

## The CPU retrain

`scripts/focus_ring_cpu.py` follows `train_native_hcf` (MobileNetV4-Conv-Small, 256 x 256 crops, AdamW 3e-4,
StepLR 10 / 0.5, BCE with positive weight, batch 16, fixed-last, at most 30 epochs) on CPU with fixed seeds, then
exports through `export_focus_ring_coreml.convert_traced`, so the package has the shipped inputs, outputs and metadata.
Crops use the FocusRingClassifier geometry (16% expansion) with PIL resampling, which is not pixel parity with Swift.
On Linux Core ML cannot predict, so the report stores PyTorch reference probabilities for a later check on macOS.

## Verified here, and not

Verified on Linux (4 CPU): pytest for every module, and real queue runs of all five arms plus the `plain` control on
drawn fixtures (`scripts/hcf_fixture_frames.py`, 40 layouts). The packed selector reproduces
`predict_comparative_on_detections`. The Core ML package converts and passes the size gate.

The frame adapter also maps the synthetic generator's committed fixtures (PR 5, `synth-hcf-cue-v1`) through the
annotation 1.3 and cue sidecar contracts; that test skips when those fixtures are not in the checkout. Drawn fixture
sidecars pass the full Draft 7 annotation 1.3 schema when `jsonschema` is installed.

Not verified: any accuracy (fixtures are drawn with the exact cue the rules look for), Core ML prediction parity,
Swift crop parity, and real labeled frames. Nothing here imports the generator's scripts.

## Decision rule for real runs (to fix before registration)

- Supported: an arm passes all three gates with at least 30 independent development layouts and no profile violation.
- Contradicted: any gate fails on the point value.
- Otherwise inconclusive. Record it and do not repeat the same run.
