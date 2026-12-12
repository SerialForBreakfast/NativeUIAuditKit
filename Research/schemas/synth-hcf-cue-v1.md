# Synthetic HCF cue contract v1

`synth-hcf-cue-v1` describes authored tvOS frames with High Contrast Focus (HCF) and
Standard focus cues, matched unfocused hard negatives, and the per-frame sidecar that
carries cue geometry beside an annotation schema v1.3 file. The generator lives in
`scripts/synth_hcf/`; the command is `scripts/synth_hcf_generate.py`.

## Status and eligibility

Every frame is authored. Per [HCF337TTRRequirements](../HCF337TTRRequirements.md)
section 3, drawn rings that imitate focus are not truth, so every sidecar records
`eligibility.training: false` and `eligibility.evaluation: false`, and every
`profile` records `source: "authored"`, `verified: false` and
`profileEvidenceSHA256: null`. Output never satisfies the
[tvbench-hcf-protocol-v1](../Contracts/tvbench-hcf-protocol-v1.md) profile gate.
Use it to develop and stress templates, proposers and scorers, and to check pipeline
plumbing before real TTR captures exist. Admission of any synthetic frame is a separate
NUIAK decision.

Schema v1.3 forbids extra fields, so the annotation file cannot carry that flag itself.
Instead `generatorProfile.templateFamily` always starts with the reserved prefix
`synth-hcf.` and `generatorVersion` with `synth-hcf-generator-`.
`scripts/authored_synthetic_guard.py` recognises both, and `export_tvos_coco.py`,
`export_coco.py` and `augment_createml_export.py` refuse such annotations. A new
training exporter or crop builder must call `is_never_trainable` too.

In TTR, `SYNTH-HCF-01` to `SYNTH-HCF-06` are pipeline stages (contract, native
qualification, capture, collection, handoff, experiment). This generator stands in for
capture and collection only, with the same pair structure as the TTR pilot (transitions
by seed by profile). It does not perform native qualification.

## Run layout

```
<run>/manifest.json
<run>/images/<frameId>.png        RGB, 8-bit sRGB, no alpha
<run>/annotations/<frameId>.json  annotation schema v1.3, taxonomy 1.1
<run>/cues/<frameId>.cue.json     synth-hcf-cue-v1 sidecar
```

`frameId` is `<sceneId>.<variant>`. `sceneId` is
`<family>.<position>.s<scale>.<theme>.<height>p.seed<seed>`. Write runs under
`dataset/synth-hcf/<name>` (ignored by git). Only `scripts/synth_hcf/fixtures/v1`
is committed.

PNGs and annotations sit in separate folders on purpose: exporters that pair `x.json`
with a sibling `x.png` then never find these frames. A consumer resolves each frame's
files through the manifest rows (`image`, `annotation`, `cue`, all relative to the run
directory), not by looking next to the annotation.

The manifest (`synth-hcf-run-v1`) records the generator version, preset, full
config, environment (Python, Pillow, NumPy, zlib, FreeType), counts, one row per frame
with the SHA-256 of its image, annotation and sidecar, and the pair list.

## Annotation file

A plain schema v1.3 annotation. Cue geometry is not added to it, because the schema
forbids additional properties.

- `boundsPixels` is the visible part of the element. Edge-clipped elements carry
  `occluded: true` and `occlusionType: "imageBoundary"`; elements under 20% visible
  are excluded with `visibleFractionBelow20Percent`.
- For the focused element, `boundsPixels` is the body: it excludes the white ring and
  the dark moat, and for a filled row or platter it is the filled rect.
- `isFocused` is present on focusable controls only. A no-focus frame has none true.
- Placeholders: `osVersion` is `26.0`, `deviceName` is `SynthHCF Authored Renderer`,
  `simulatorState` is a fixed tvOS-neutral value, and `increaseContrast` is true for
  the HCF profile. None of these are measurements.

## Cue sidecar

| Field | Meaning |
| --- | --- |
| `image`, `annotation` | File names and SHA-256 of the paired files |
| `profile.focusStyle` | `high_contrast` or `standard` |
| `focus.state` | `focused` or `no_focus_authored` |
| `focus.elementId`, `focus.role` | Focused element and its role (`A` or `B`) |
| `focus.cue.style` | `ring`, `moat`, `filled_row`, `platter`, `standard_lift`, `standard_fill` |
| `focus.cue.protocolCategory` | `ring`, `filled_row` or `standard` |
| `focus.cue.bodyPixels` | Unclipped body rect; `visibleBodyPixels` equals the annotated bounds |
| `focus.cue.cueOuterPixels` | Outer edge of everything the cue draws, ring and moat included |
| `focus.cue.strokePx` | White ring stroke |
| `focus.cue.moatPx` | Dark moat width (`moat` style; the moat touches the body) |
| `focus.cue.gapPx` | Gap between the white ring and the body (`ring` style) |
| `focus.encodedShortSide` | Focused body short side after letterboxing to 640 by 640 |
| `distractor` | Unfocused element styled to look focus-like, or null |
| `splitGroup` | `synth-hcf/<family>/seed<seed>`; all frames of a scene share it |

Rects are top-left pixel origin; `visionNormalized` copies use bottom-left origin.

## Cue styles

| Style | Protocol category | Drawn as |
| --- | --- | --- |
| `moat` | ring | White outer ring over a dark moat around a poster card |
| `ring` | ring | White ring with a gap around a button |
| `filled_row` | filled_row | White row fill with dark text |
| `platter` | filled_row | Light grey platter, slight growth, for plain buttons |
| `standard_lift` | standard | Growth and drop shadow, no outline |
| `standard_fill` | standard | White fill, growth and drop shadow |

The `moat` stroke and outer inset follow the HCF670 proposer test (stroke
`max(4, round(8h/2160))`, outer inset `0.0135h`). All other values, including the
`ring` gap, are authored approximations.

Ring and moat sizes stay at display size while `control_scale` shrinks controls, as on
a real screen. Each layout therefore keeps gaps and caption offsets at least as wide as
its widest cue reaches, so a cue never paints over an annotated neighbour; the validator
rejects any annotated element under the cue outer box other than a background that
contains the whole focused body.

`plain_buttons` tab widths are drawn per seed so platter aspect spans 1.5 to 4. The
HCF670 filled-pill rule accepts aspect 2.5 and above, so runs straddle that floor.

Distractors: `authored_border` (an unfocused card or button with a white border),
`bright_artwork` (near-white low-saturation artwork) and `selected_fill` (a grey
selected row or tab, `isSelected: true`).

## Variants and pairs

| Variant | Profile | Focus | Distractor |
| --- | --- | --- | --- |
| `hcf_focus_a`, `hcf_focus_b` | high_contrast | A, B | no |
| `std_focus_a`, `std_focus_b` | standard | A, B | no |
| `hcf_no_focus` | high_contrast | none | no |
| `hcf_no_focus_distractor` | high_contrast | none | yes |
| `hcf_focus_a_distractor` | high_contrast | A | yes |

| Pair kind | First and second | Guarantee |
| --- | --- | --- |
| `profile_counterpart` | `hcf_focus_x` / `std_focus_x` | Same element focused under both profiles |
| `focus_transition` | `*_focus_a` / `*_focus_b` | Focus moves A to B within one profile |
| `matched_negative` | `hcf_focus_a` / `hcf_no_focus` | Pixels differ only inside the cue outer box |
| `distractor_negative` | without / with distractor | Pixels differ only inside the distractor body |

## Determinism

Randomness comes only from `random.Random(seed).random()`, with per-scene seeds derived
from SHA-256. The same config, generator version and environment produce identical
bytes. PNG bytes and text bounds can change with a different Pillow, zlib or FreeType.

## Commands

```
PYTHONPATH=scripts python3 scripts/synth_hcf_generate.py generate --preset pilot --out dataset/synth-hcf/pilot
PYTHONPATH=scripts python3 scripts/synth_hcf_generate.py generate --preset small_targets --out dataset/synth-hcf/small
PYTHONPATH=scripts python3 scripts/synth_hcf_generate.py validate dataset/synth-hcf/pilot
PYTHONPATH=scripts python3 -m pytest scripts/test_synth_hcf.py
```

`pilot` is 4 families by 3 positions by 2 seeds with all 7 variants (168 frames).
`small_targets` sizes the resting focused body to 24, 12, 6 and 3 encoded pixels.
HCF frames hit those sizes exactly; Standard frames grow the body (1.06 to 1.10), so
their `encodedShortSide` lands slightly above the target, about 25.3 to 26.3 at 24.
`fixture` regenerates the committed set. `generate` validates the run unless
`--no-validate` is passed. Validation needs `jsonschema`; without it the run fails
unless `--structural-only` is passed, which skips the full v1.3 check.

Install the pinned versions with `pip install -r scripts/requirements-synth-hcf.txt`.
The fixture golden test compares every field when Pillow, NumPy, zlib and FreeType
match the fixture's recorded environment, and skips otherwise.

## To check against real HCF frames

- Ring stroke width, ring-to-body gap, and moat width and color on poster cards.
- Whether HCF on a primary button is an outline ring or a fill.
- Platter color, corner radius and growth on plain buttons and tabs.
- Whether HCF keeps the Standard growth and shadow.
- Standard shadow blur and offset.
- Text: the renderer uses Pillow's default font, not SF Pro.
- Whether `increaseContrast` is the right field to mark the HCF profile.
