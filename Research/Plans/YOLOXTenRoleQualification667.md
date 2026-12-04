# YOLOX ten-role interface qualification — December 1, 2026

Scope: LICENSE667, H2 arm X. User requests continued ten-role work alongside the Core AI diagnostic. No training or promotion.

Use Nano FP32 ML Program. Preserve the qualified COCO exports. Read the exact role order from D2 membership.
Initialize a new ten-class network at seed 371. Transfer all compatible COCO tensors except the six final class-prediction tensors.
Keep newly initialized class weights and the upstream 0.01 class-prior bias. Preserve pretrained objectness, regression and shared head features.
Verify strict checkpoint reload and deterministic initialization. Reject any unexpected missing or incompatible tensor.

Export the initialized network with the normal image, threshold, confidence and coordinate interface. Compare against PyTorch on the same 20 calibration images.
Require raw coordinate error at most 1 pixel and score error at most 0.01. Report NMS parity separately.
An untrained class head can produce no detections. Empty NMS output does not establish semantic quality or nonempty NMS parity.
The existing COCO nonempty parity remains separate evidence. Do not score the benchmark or claim UI accuracy from this head.

Next: prepare the independent trainer and exact runner jobs. No new fit is authorized by this qualification.

## Automatic-compute NMS correction — December 1

User requests a fix under automatic compute selection and the same 20-image parity test. Preserve the failed export. Test whether the raw-output boundary representation causes the NMS discrepancy. Keep class order, scores, boxes, confidence 0.25 and IoU 0.30 unchanged. Qualify any fix against PyTorch and CPU outputs, including the full assembled pipeline. Do not substitute CPU-only execution for the requested ALL mode.

### Correction result

An FP32 identity stage between the ML Program and native NMS restores ALL parity on all 20 images: 60 matched, zero unmatched. CPU parity and the 80-class regression also pass. Native Swift ALL prediction returns four detections at 0.25 and zero at 0.99 on the first image. This is a boundary workaround; the internal backend cause is unproven. [Evidence](../../reports/work/LICENSE667/ten-role-nms-fix/README.md). No trained accuracy claim or fit admission.

## Post-fix latency check — December 1

Measure the corrected ten-role Nano and the corrected 80-class Nano against shipped Standard and the retained pre-fix 80-class Nano. Use the same 20 hash-pinned calibration images. ALL compute, model.predict only, 3 warmups and 3 rotated serial repetitions. Keep preparation, compilation and loading outside measured intervals. Gate timing on the existing full parity records. Pause other diagnostic compute during measurement. This is desktop latency, not tvOS/TTR or trained accuracy qualification.

### Latency outcome

Corrected ten-role Nano: median 6.233 ms, versus Standard 2.266 ms (2.75x). The <=2x criterion is unmet. The original 80-class export also measures slower than its earlier pass, so the full change cannot be attributed to the identity stage. Keep model acceptance provisional. [Timing evidence](../../reports/work/LICENSE667/nms-latency/README.md).
