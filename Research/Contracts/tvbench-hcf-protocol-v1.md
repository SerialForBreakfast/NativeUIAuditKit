# TVBench HCF Protocol v1 (`tvbench-hcf-protocol-v1`)

Owner: `Maximum-mini-NUIAK`
Date: `2026-12-02`
Status: Frozen before `tvbench-hcf-v1` capture

## 1. Core Question

Can `TVTestRig` (`TTR`) identify the focused control on a previously unseen real-app screen under `High Contrast Focus` (`HCF`), and reliably abstain when evidence is weak?

## 2. Target Rectangle Definitions

Every annotated control uses top-left pixel coordinates `[x, y, width, height]`:

1. **HCF outer ring (`ring`):** Label the exact inner interactive control body (`NativeUIElementDetection.md` §5.2.1). Exclude the white outer HCF focus ring stroke and dark inner moat.
2. **HCF filled row or platter (`filled_row`):** Label the exact visible filled white row (`TVSettings` row) or `.plain` focus platter rectangle.
3. **Clipped edge control (`clipped`):** Label the exact visible on-screen rectangle clipped to `[0, W] x [0, H]`, and set `visibility = "clipped"`. Before computing `IoU >= 0.50`, the scorer clips every predicted box to `[0, W] x [0, H]` so off-screen extensions do not distort IoU.

## 3. Focus State Taxonomy

Never merge these 4 mutually exclusive frame focus states:

| State | Meaning | Denominator Role |
|---|---|---|
| `focused` | Single identifiable visible control has the native focus cue | Included in `HC Coverage`, `HC Correct Coverage`, and `HC Precision` |
| `verified_no_focus` | Native focus is verified absent (for example passive video playback, loading, or empty screen with confirmed `nil` focus item) | Included in `No-Focus False-Selection Rate` and `HC Precision` denominator when a pick occurs |
| `focused_cue_obscured` | Native focus exists, but the visual focus cue is covered, off-screen, or obscured | Scored in a separate slice; never merged into `verified_no_focus` |
| `unknown` | Native focus state is unverified or interrupted | Excluded from focus training and precision/coverage denominators; reported in counts |

## 4. Profile Gate and Receipt States

Every HCF proposal path (deterministic ring/filled-row proposer, conditional detector, and optional generic UI detector) must run **only** when the frame carries verified `focus_style == "high_contrast"` with a valid 64-character hex `profileEvidenceSHA256`.

- If the profile is `standard`, `unknown`, or lacks `profileEvidenceSHA256`, skip all HCF proposal paths and emit `profile_unverified`.
- Emit `verified_no_focus` separately from `insufficient_evidence` in receipts, even though both trigger a safe stop in `TTR`.

## 5. Acceptance Math and Sample-Size Bounds

Report raw numerators and denominators per app, per resolution (`1080p` vs `4K`), and per seed, plus equal-app means:

$$\text{HC Precision} = \frac{\text{correct high-confidence picks}}{\text{all high-confidence picks (including picks on verified\_no\_focus screens)}}$$

$$\text{HC Coverage} = \frac{\text{verified focused screens receiving any high-confidence pick}}{\text{all verified focused screens}}$$

$$\text{HC Correct Coverage} = \frac{\text{verified focused screens receiving a correct high-confidence pick}}{\text{all verified focused screens}}$$

$$\text{No-Focus False-Selection Rate} = \frac{\text{verified\_no\_focus screens receiving a high-confidence pick}}{\text{all verified\_no\_focus screens}}$$

- **Layout thresholds:** A benchmark verdict requires at least `30` independent real-app layouts. Capture targets `35` independent layouts as a buffer above `30`.
- **Coverage gate rule:** Product targets are `HC Precision >= 98%`, `HC Coverage >= 90%`, `No-Focus False-Selection Rate <= 2%`, and a provisional `20 ms` end-to-end budget. Any coverage in `85.0%–89.9%` misses the `90%` product gate.
- **Clopper-Pearson upper bound on `verified_no_focus`:** With `0` false selections across `10` independent `no_focus` frames, the exact one-sided `95%` upper bound is `25.9%` (`1 - 0.05**(1/10)`). Proving an exact `95%` upper bound below `2%` requires `149` independent `no_focus` frames with `0` errors (`1 - 0.05**(1/149) = 1.99%`). Ten `no_focus` cases serve as an exploratory failure-finding slice (`0/10` reported, with the `<= 2%` navigation target marked unverified). Evaluating `2` seeds on identical screens does not double sample size.

## 6. Split Rules, Blinded Review, and Restoration

1. Assign splits (`train`, `calibration`, `development`, `sealed-test`) by source app, layout family, and capture sequence before generating crops or resized images.
2. Keep `before`/`after` frame pairs and resized copies in the same split. Preserve `before`/`after` pairs and input timestamps for future temporal tests.
3. Use resized copies only for coordinate-transform and Python-to-Swift parity checks. Evaluate `1080p` vs `4K` deployment behavior on independently captured or rendered screens.
4. Keep reviewers blind to all model predictions and deterministic HCF proposals. Preserve accessibility drafts (`ax_element_type`) and every reviewer correction.
5. Before toggling Simulator `Focus Style`, record the original `focus_style` and restore that exact original value on every exit path, including timeouts and failures.
6. Freeze candidate selection, thresholds `(T_high, T_low)`, and model choice on `development` and `calibration` data before scoring `sealed-test` once.

## 7. Licensing and Shippable Ablations

Any conditional full-screen detector uses the Apache-2.0 `YOLOX` implementation (`PermissiveDetector667.md`). Starting checkpoints are tracked as a separate dependency (`Megvii-BaseDetection/YOLOX#1915`): closed-source bundles require random initialization on rights-cleared data or a documented redistributable checkpoint with source, version, hash, and licence evidence. Always report benchmark results with any optional generic UI detector disabled so the independently shippable configuration is measured directly.
