# Ultralytics 8.4.124 source verification for YOLO11 box-only detection training

Version checked: **ultralytics 8.4.124**. This is the version pinned in `scripts/requirements-yolo-eval.txt` and named as the resident training version in `Research/ADR-0011-Measured-Training-Efficiency.md`. Exports used 8.4.153. It was installed in `.build/ultra-venv` (Python 3.13, CPU, git-ignored per `.gitignore:7`). In the citations below, `ul/` means `.build/ultra-venv/lib/python3.13/site-packages/ultralytics/`. The smoke scripts are in the scratchpad (`.../scratchpad/ultra/scripts/`). No training was run.

## 1. copy_paste with box-only labels

### Takeaway
With box-only labels, `copy_paste` does nothing in either mode, because it needs polygon segments. If each box is written as a 4-point polygon in a normal detect dataset, it works. I confirmed this with a smoke test.

### Cited Findings
- `copy_paste` defaults to 0.0 and `copy_paste_mode` defaults to `flip` (the other option is `mixup`) — `ul/cfg/default.yaml:131-132`
- `CopyPaste.__call__` returns early when there are no segments: `if len(labels["instances"].segments) == 0 or self.p == 0: return labels`. The flip/mixup choice comes after this check, so both modes are skipped — `ul/data/augment.py:1922-1932`
- The paste mask is drawn from polygons: `cv2.drawContours(im_new, instances2.segments[[j]]...)`. In `flip` mode it pastes horizontally mirrored copies of the image's own objects. In `mixup` mode it pastes objects from another sampled image. Objects are only pasted where the IoA with existing boxes is below 0.30, and `p` is the fraction of eligible objects to paste — `ul/data/augment.py:1934-2001` (`get_params`, `apply_image`)
- Where it sits in `v8_transforms`: in `flip` mode it runs between Mosaic and RandomPerspective. In `mixup` mode it runs after them, with its own Mosaic and affine pre-transform — `ul/data/augment.py:2821-2832`
- Segments are parsed even when task=detect. `verify_image_label` treats any row with more than 6 values as a polygon, converts it to a box with `segments2boxes`, and keeps the segments. A file that mixes polygon rows and 5-value box rows fails the assertion `"labels mix segment and detection rows"` and the image is marked corrupt — `ul/data/utils.py:335-339`
- `YOLODataset.update_labels_info` resamples segments to 1000 points and stores them in `Instances` whatever the task. `use_segments` only controls mask output (`return_mask=self.use_segments`) — `ul/data/dataset.py:96, 390-405, 324`
- If an entire dataset has segments in some files but not others, the box and segment counts differ and all segments are dropped, with a warning — `ul/data/dataset.py:245-252`
- `close_mosaic` sets `copy_paste` to 0 for the last N epochs — `ul/data/dataset.py:365-375`
- Smoke test: 2 dummy 640x640 images, each with 2 boxes on the left half, task=detect, mosaic=0, copy_paste=1.0, fliplr=0.
  - Box-only labels: segments shape `(0,1000,2)`, and 2 boxes after transforms in both modes.
  - 4-point polygon labels, flip mode: segments `(2,1000,2)`, and **4 boxes after transforms** (cls `[0,1,0,1]`).
  - Polygon labels, mixup mode: 2 boxes. The other image had identical box positions, so IoA was 1 and nothing was eligible. This is expected.
  - Source: scratchpad `smoke.py`.

### Inferences
- Label format needed: one row per object, `cls x1 y1 x2 y1 x2 y2 x1 y2`, normalised to 0-1, every row in polygon form. The dataset yaml stays a normal detect dataset and you still train with task=detect. The box rebuilt by `segments2boxes` from an axis-aligned rectangle equals the original box.
- Side effect (inferred from the `RandomPerspective` segment branch, `ul/data/augment.py:1219-1232`): when segments are present, boxes after the affine step are recomputed from the transformed polygons, and the candidate area threshold changes from 0.10 to 0.01. So switching to polygon labels changes the geometric-augmentation behaviour as well as enabling copy-paste. This should be its own ablation arm.
- Flip mode pastes mirrored UI elements, so mirrored text and glyphs appear. Mixup mode pastes elements from other screenshots.
- Pasting a rectangular mask copies the background inside the box along with the element.

### Gaps
- I did not measure the accuracy effect.

## 2. save_period, last.pt/best.pt contents, and weight averaging

### Takeaway
Every checkpoint (last.pt, best.pt, `epochN.pt`) is written from the same in-memory snapshot. It holds **only the EMA weights in fp16** plus the optimizer state. The raw model is stored as `None`. The `epochN.pt` files from `save_period` can be used for averaging, but what you would be averaging are EMA weights in fp16.

### Cited Findings
- `save_model` stores the following, all in one buffer:
  - `"model": None,  # resume and final checkpoints derive from EMA`
  - `"ema": deepcopy(ema).half()` (non-finite values replaced by `nan_to_num_`)
  - `"updates"` (EMA update count)
  - `"optimizer"` (state dict converted to fp16)
  - `"scaler"`, `"epoch"`, `"best_fitness"`, `"train_args"`, `"train_metrics"`, `"train_results"`
  - Source: `ul/engine/trainer.py:712-763`
- Writes: `last.pt` every epoch. `best.pt` when `best_fitness == fitness`. `epoch{N}.pt` when `save_period > 0 and epoch % save_period == 0`, where `epoch` is 0-indexed — `ul/engine/trainer.py:768-772`
- `save_period` defaults to -1 (disabled) — `ul/cfg/default.yaml:18`
- When training finishes, `final_eval` calls `strip_optimizer` on last.pt and best.pt. This sets `model = ema`, converts to half, sets `optimizer/best_fitness/ema/updates/scaler = None`, and sets `epoch = -1`. The `epochN.pt` files are **not** stripped, so they keep the optimizer state — `ul/engine/trainer.py:941-949`; `ul/utils/torch_utils.py:780-845`
- EMA settings: `ModelEMA(decay=0.9999, tau=2000)` with the ramp `decay*(1-exp(-updates/tau))` — `ul/utils/torch_utils.py:725-739`
- When loading, `load_checkpoint` uses `ckpt.get("ema") or ckpt.get("model")` — `ul/nn/tasks.py:1904`

### Inferences
- An average across epochs (SWA-style) built from `epochN.pt` would average EMA weights that already have temporal smoothing. An average across seeds would use best.pt or last.pt `model`, which is the EMA too. The weights are stored as fp16, so upcast to fp32 before averaging. After averaging, BatchNorm statistics are averaged as well, so re-estimating BN on training data may be needed (standard practice, not checked in this code).
- Because of the 0-indexed modulus, `save_period=5` saves epoch0, epoch5, and so on (the file names use the 0-based index).

## 3. Exact resume in two wall-clock chunks

### Takeaway
`resume=True` restores the optimizer, GradScaler, EMA (weights and update count), best_fitness, epoch, and LR-scheduler position. It does **not** give bit-exact continuation. Training can be split, but the result will differ from an uninterrupted run. Only epoch boundaries are resumable.

### Cited Findings
- `_load_checkpoint_state` loads optimizer, scaler, EMA and `updates`, and best_fitness. `resume_training` sets `start_epoch = ckpt["epoch"]+1` and closes mosaic if that is past the close_mosaic point. `scheduler.last_epoch = start_epoch-1` — `ul/engine/trainer.py:1011-1021, 1063-1087, 419`
- **Live weights come from the EMA.** The checkpoint holds `model=None`, so `setup_model`/`load_checkpoint` builds the training model from `ckpt["ema"]` in fp16, upcast. The raw (non-EMA) weights are never saved — `ul/engine/trainer.py:742`; `ul/nn/tasks.py:1904`
- RNG: `init_seeds(self.args.seed + 1 + RANK, ...)` runs once in `BaseTrainer.__init__`. No RNG state goes into the checkpoint (see the key list in `save_model`). The dataloader `torch.Generator` is re-seeded from `torch.initial_seed()` when the loader is built. So a resumed run replays the shuffle and augmentation stream from the start, not from where it stopped — `ul/engine/trainer.py:139`; `ul/data/build.py:350, 365-382`
- `EarlyStopping` is recreated fresh (`best_epoch` resets), so patience counts again from the resume point — `ul/engine/trainer.py:417`
- On resume, these args can be overridden: imgsz, batch, device, close_mosaic, augmentations, save_period, workers, cache, patience, time, freeze, val, plots, distill_model, save_dir. Custom Albumentations are not restored — `ul/engine/trainer.py:974-1002`
- `time=` recomputes `epochs` from the measured mean epoch time and rebuilds the scheduler on every epoch — `ul/engine/trainer.py:620-628`
- On the first epoch, a CUDA OOM auto-halves the batch and rebuilds the optimizer and scheduler (single GPU) — `ul/engine/trainer.py:520-545`
- `deterministic=True` (the default) calls `torch.use_deterministic_algorithms(True, warn_only=True)`, so non-deterministic kernels only produce a warning — `ul/utils/torch_utils.py:686-691`

### Inferences
- Splitting by wall clock: run with fixed `epochs=E`. Do **not** use `time=`, because its schedule depends on measured speed. Stop after some epoch, then run `resume=True`. The LR schedule, EMA, and momentum will line up. The raw weights jump to the EMA, and the augmentation and shuffle order replays from the seed. Report the result as "resumed", not "identical".
- Two seeds that have each been resumed are not comparable bit-for-bit with unresumed runs. Use the same chunking for every arm.

## 4. P6 config for YOLO11

### Takeaway
8.4.124 has no `yolo11-p6.yaml` (`cfg/models/11` contains detect/seg/pose/obb/cls/yoloe only). P6 configs exist for v5, v8 (detect, seg, pose, ghost) and **yolo26-p6** (end2end, reg_max=1). I wrote a custom YOLO11-P6 YAML and it builds and runs a forward pass.

### Cited Findings
- File listing: `ul/cfg/models/11/` has no p6 file. P6 files: `v5/yolov5-p6.yaml`, `v8/yolov8-p6.yaml`, `v8/yolov8-{seg,pose,ghost}-p6.yaml`, `26/yolo26-p6.yaml`. `yolo26-p6.yaml` sets `end2end: True` and `reg_max: 1`.
- `yolov8-p6.yaml` follows the pattern: extra `Conv 768 s2` → P5, `Conv 1024 s2` → P6/64, SPPF at layer 11, a 4-level FPN/PAN, and `Detect` on [P3, P4, P5, P6] — `ul/cfg/models/v8/yolov8-p6.yaml`
- Smoke test with a custom YAML. It takes yolo11.yaml and inserts a P5 level at 768 channels plus a P6 level at 1024 (C3k2), with SPPF and C2PSA moved to after P6, a 4-level C3k2 head, and `Detect([21,24,27,30])`.
  - Result at nc=10, scale n: strides `[8,16,32,64]`, 4.11M params (yolo11n is 2.59M, yolov8n-p6 is 4.79M, yolo26n-p6 is 3.98M), output `(1,14,34000)` at 1280.
  - Source: scratchpad `yolo11-p6.yaml` and `smoke.py`.

### Inferences
- Layer indices after layer 6 shift, so loading `yolo11*.pt` would only transfer weights for layers 0-6 and any later layers whose names and shapes happen to match. Most of the head would train from scratch. (Inferred from `intersect_dicts`-style loading. I did not test it, because no weights could be downloaded.)
- P6 mainly helps large objects and inputs of 1280 or more. UI elements are often small, so P2 may be more relevant. `yolov8-p2.yaml` and `yolo26-p2.yaml` exist, but there is no yolo11-p2.

## 5. Task-aligned assigner defaults

### Takeaway
For YOLO11 detection the assigner uses topk=10, alpha=0.5, beta=6.0. These are hardcoded and cannot be set from train args.

### Cited Findings
- `v8DetectionLoss.__init__(model, tal_topk=10, tal_topk2=None)` builds `TaskAlignedAssigner(topk=tal_topk, num_classes=self.nc, alpha=0.5, beta=6.0, ...)` — `ul/utils/loss.py:338-369`
- The class defaults (`topk=13, alpha=1.0, beta=6.0`) are overridden — `ul/utils/tal.py:31-39`
- `DetectionModel.init_criterion` returns `v8DetectionLoss(self)` for models that are not end2end (YOLO11 is not end2end) — `ul/nn/tasks.py:595-597`
- Verified at runtime: `assigner 10 0.5 6.0` (smoke).
- The loss gains that train args can set are `box=7.5`, `cls=0.5`, `dfl=1.5`, and `cls_pw` (see §8) — `ul/cfg/default.yaml:105-108`

### Inferences
- To change topk, alpha or beta you need a custom trainer: subclass `DetectionModel.init_criterion` or patch the criterion after setup.

## 6. Fitness for best.pt

### Takeaway
In 8.4.124, fitness is **mAP50-95 only**.

### Cited Findings
- `Metric.fitness`: `w = [0.0, 0.0, 0.0, 1.0]  # weights for [P, R, mAP@0.5, mAP@0.5:0.95]` — `ul/utils/metrics.py:1007-1010`
- `DetMetrics.fitness` returns `self.box.fitness()` — `ul/utils/metrics.py:1206-1208`
- best.pt is written when `best_fitness == fitness` — `ul/engine/trainer.py:769`
- If there is no validation fitness, it falls back to `-loss` — `ul/engine/trainer.py:874`

### Inferences
- Older releases used `[0,0,0.1,0.9]` (from memory; not checked here). Do not assume those weights for 8.4.124.

## 7. AMP and MPS

### Takeaway
`check_amp` returns False on MPS and CPU, so training on MPS is always fp32. There are several other MPS-specific paths.

### Cited Findings
- `check_amp`: `if device.type in {"cpu", "mps"}: return False  # AMP only used on accelerator devices` — `ul/utils/checks.py:998-999`
- `check_amp` is only called when `amp=True`, and the result decides `self.amp` — `ul/engine/trainer.py:365-373`
- Other MPS-specific behaviour:
  - workers forced to 0 on cpu and mps (`ul/engine/trainer.py:164-165`)
  - world_size 0, so no DDP (`:170`)
  - memory is cleared after every validation and epoch on MPS, citing a leak, issue #22621 (`:600, 631, 688-689`)
  - memory reported via `torch.mps.driver_allocated_memory()` (`:671-672`)
  - AutoBatch is disabled on MPS (`ul/utils/autobatch.py:81-83`)
  - `autocast` on MPS needs torch>=2.5 (`ul/utils/torch_utils.py:126`)
  - EMA `_foreach` update on MPS needs torch>=2.4 (`ul/utils/torch_utils.py:761`)
  - `non_blocking` transfer is off on mps (`ul/models/yolo/detect/train.py:118`)

## 8. Data pipeline: cache, close_mosaic, rect, fraction, multi_scale, freeze, sampling weights

### Cited Findings
- **cache**: `True` maps to `'ram'`.
  - `'ram'` first checks that the estimated size × 1.5 fits in available RAM, otherwise it disables caching with a warning. The estimate samples 30 random images resized to imgsz.
  - `'disk'` writes `*.npy` files next to the images and checks that the directory is writable and has free space.
  - What gets cached is the **resized** image (long side = imgsz), so changing imgsz invalidates the RAM cache.
  - Without the RAM cache, a rolling buffer of `min(n, batch*8, 1000)` images is kept in memory.
  - Source: `ul/data/base.py:130-145, 251-278, 280-366`
- **close_mosaic** (default 10): at `epoch == epochs - close_mosaic`, it rebuilds the transforms with mosaic, copy_paste, mixup and cutmix all set to 0, and resets the loader. On resume it is applied if the resume point is past that epoch — `ul/engine/trainer.py:459-461, 1085-1095`; `ul/data/dataset.py:362-375`
- **rect**:
  - For training, `rect=True` sets mosaic, mixup and cutmix to 0. It does not change copy_paste, which still runs in flip mode — `ul/data/dataset.py:313-317`
  - The dataset is sorted by aspect ratio, and shuffle is turned **off** with a warning whenever batch shapes differ — `ul/data/base.py:370-380`; `ul/models/yolo/detect/train.py:93-96`
  - Validation always uses rect (`rect=mode == "val"`) — `ul/models/yolo/detect/train.py:76`
- **fraction**: keeps the **first** `round(N*fraction)` files of the sorted file list. This is deterministic and alphabetical, not a random subset — `ul/data/base.py:177-183`
- **multi_scale** (a float, default 0.0): for each batch, picks a size in `[imgsz*(1-ms), imgsz*(1+ms)+stride)`, rounds it to a stride multiple, and bilinearly resizes the whole batch on the device. It does not reload images at a higher resolution — `ul/models/yolo/detect/train.py:120-136`
- **freeze**: an int N freezes `model.0.` through `model.{N-1}.`. A list freezes those specific indices. `.dfl` is always frozen. Freezing everything raises an error. BatchNorm in frozen layers is kept in eval mode — `ul/engine/trainer.py:335-361, 709`
- **Sampling weights**: there is no per-image, class-balanced, or repeat-factor sampler. The train loader uses plain shuffle, or `DistributedSampler` under DDP — `ul/data/build.py:351-375`. A search for `WeightedRandomSampler` or `repeat_factor` found nothing. What does exist is **loss-level class weighting**: `cls_pw` (0-1, default 0) computes `(1/count)**cls_pw`, normalises it to mean 1, and multiplies it into the classification BCE — `ul/models/yolo/detect/train.py:162-186`; `ul/utils/loss.py:358-362, 439-440`

### Inferences
- Repeat-factor sampling (inferred) has two possible routes: duplicate image paths in a txt list (the `img_path` list is sorted but duplicates are not removed; not verified), or a custom `build_dataloader`.
- With rect=True for training on mixed-aspect screenshots, every epoch sees batches in the same order and there is no mosaic.

## 9. TTA (augment=True)

### Takeaway
TTA is supported for YOLO11 detection with PyTorch weights. It runs 3 passes: scale 1.0, scale 0.83 with a left-right flip, and scale 0.67. The outputs are concatenated before NMS.

### Cited Findings
- `DetectionModel._predict_augment`: `s = [1, 0.83, 0.67]`, `f = [None, 3, None]  # flips (2-ud, 3-lr)`. Predictions are de-scaled and de-flipped, and `_clip_augmented` drops the largest-scale tail of the first output and the smallest-scale tail of the last. It is disabled for end2end models and for any head that is not `Detect` — `ul/nn/tasks.py:531-591`
- `BaseModel._predict_augment` only warns and falls back to single-scale — `ul/nn/tasks.py:202-208`
- In val it is only applied when not training. For exported formats such as CoreML it warns and is ignored — `ul/engine/validator.py:157, 197-199`

### Inferences
- The left-right flip mirrors text and layout. It is also not available in the shipped CoreML path. So TTA can only be an offline or teacher tool, for example for pseudo-labelling.

## 10. Semi-supervised and pseudo-label support

### Takeaway
None in 8.4.124.

### Cited Findings
- A source search for `pseudo` and `semi-supervis` across `ul/**/*.py` found 0 matches. There is a knowledge-distillation feature (`distill_model` arg, `ul/nn/distill_model.py`), but it is teacher-to-student feature distillation, not pseudo-labelling.

### Inferences
- Pseudo-labelling would need an external loop: predict on unlabeled images with `conf` thresholds, write YOLO txt labels, and retrain.

### Gaps
- I did not look into the scope and behaviour of `distill_model`.
