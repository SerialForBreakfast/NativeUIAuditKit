# YOLOX trainer preparation — December 1, 2026

Scope: H2 arm X preparation. No fit, time probe, admission, or promotion.

Use the full D2 membership and the pinned official YOLOX source and Nano initializer. Reuse `detector_training419.prepare` for input validation and prepared YOLO labels. Its training function is not called. No Ultralytics implementation is imported by this arm.

The first implementation provides a preparation CLI and reusable loader/model/checkpoint functions. It does not expose a fit command until the detached runner integration is qualified.

- Validate every pixel hash, dimensions, labels, group split, and eligibility through the established preparer.
- Preserve the 10-role class order and all eligible prepared images. Never cap boxes per image.
- Use centered 640-pixel letterboxing, BGR channels, and values from 0 to 255.
- Derive augmentation randomness from seed, epoch, and item index. Both seeds 371 and 372 are supported.
- Mosaic uses four independently selected training images, each aspect-preserved within a quadrant. This explicit recipe differs from upstream random-center mosaic. Record that difference before training approval.
- Apply bounded HSV perturbation after composition. Do not flip or rotate UI screenshots.
- Disable mosaic for the final 15 epochs of the fixed 100-epoch schedule. Calibration never uses augmentation.
- Transfer all compatible pretrained tensors; initialize only the six class predictor tensors.
- Checkpoints must preserve model, EMA, optimizer, completed epoch, global step, random states, membership hash, class order, source revision and configuration. Resume must fail when those identities change.

Remaining implementation: detached runner adapter, validated training loop using upstream loss/optimizer/EMA, checkpoint continuation and epoch-retention behavior, and the authorized timing probe. Preparation success is not trainer execution qualification.

## Prepared execution entry point

`fit_prepared` now assembles the upstream optimizer, loss, scheduler and EMA. It writes an atomic last checkpoint each epoch, interval checkpoints each 10 epochs, and final EMA weights. It restores full epoch-boundary state only from a hash-pinned checkpoint with matching membership, source, class order, seed, device and configuration. A time limit raises an error and preserves the last complete epoch. The CLI still performs preparation only.

This loop is implemented but unexecuted. No forward/backward training, optimizer step or resume execution was run. Tests validate data transformations and identity guards only. A detached runner adapter, execution tests under explicit authority, and timing-probe admission remain required.

## Optimizer and resume qualification — December 1

Joe requests bounded optimizer and checkpoint-resume qualification before full fits. Test actual Nano forward, loss, backward, SGD and EMA on prepared D2 training batches. Compare two continuous updates with one update, atomic save, new model initialization, restore, and the same second update. This is a software test, not a two-step training result. Preserve the production 100-epoch configuration. Require matching model, EMA and optimizer states; report any backend tolerance explicitly. Test mismatched identity, missing random state, wrong checkpoint hash and non-epoch-boundary counters. No full fit or admission.

### Qualification result

CPU forward/backward/SGD/EMA and atomic checkpoint restore pass the bounded two-update test. Continuous and restored model, EMA and optimizer states match exactly. Five corrupted checkpoint cases fail closed. The device-aware overlap/loss adapter matches upstream CPU outputs and gradients exactly. MPS reaches backward but fails strict deterministic index accumulation; keep MPS unqualified. Full epochs and exact runner fits remain unexecuted. [Evidence](../../reports/work/LICENSE667/optimizer-qualification/README.md).
