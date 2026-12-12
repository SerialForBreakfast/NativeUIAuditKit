"""CPU FocusRing retrain with Core ML export, for hosts without MPS (Linux containers, CI).

The recipe matches `train_focus_ring_detector.train_native_hcf` (MobileNetV4-Conv-Small, 256 x 256 RGB crops,
AdamW lr 3e-4, StepLR 10 / 0.5, BCE with positive weight, batch 16, fixed-last selection), on CPU with fixed seeds.
Crops use the FocusRingClassifier geometry (16 % expansion, clamped), resized with PIL bilinear. The geometry
matches Swift; the resampling is not pixel parity with `FocusRingClassifier.makeCrop`.
Export reuses `export_focus_ring_coreml.convert_traced`, so inputs, outputs and metadata match the shipped contract.
Core ML prediction needs macOS; on Linux the report records PyTorch reference probabilities for a later parity check.

Usage:
  focus_ring_cpu.py crops FRAMES.json --out DIR [--negatives hard|plain]
  focus_ring_cpu.py init --seed 371 --out init.pt
  focus_ring_cpu.py train CROPS.json --initialization init.pt --out DIR [--epochs 30]
  focus_ring_cpu.py export DIR/final.pt --out DIR/coreml --id RUN_ID
"""
import argparse
import hashlib
import json
import random
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

import research_queue as q
from hcf_frames import validate_frames
from prepare_focus556_corpus import make_crop

CROPS = 'focus-ring-crops-v1'
MODEL = 'mobilenetv4_conv_small'
RECIPE = dict(optimizer='AdamW', lr=3e-4, scheduler='StepLR step 10 gamma 0.5', batch=16, loss='BCEWithLogits pos_weight',
              selection='fixed-last', input='RGB 256x256 /255', device='cpu')
TRAINABLE_ROLES = {'train': 'train', 'calibration': 'development', 'development': 'development'}


def _plain_box(rng, frame, boxes):
    w, h = frame['width'], frame['height']
    for _ in range(40):
        bw, bh = rng.randint(max(24, w // 9), max(25, w // 4)), rng.randint(max(16, h // 8), max(17, h // 3))
        box = [rng.randint(0, w - bw), rng.randint(0, h - bh), bw, bh]
        grown = [box[0] - .16 * bw, box[1] - .16 * bh, 1.32 * bw, 1.32 * bh]
        if not any(grown[0] < b[0] + b[2] and b[0] < grown[0] + grown[2] and grown[1] < b[1] + b[3] and b[1] < grown[1] + grown[3]
                   for b in boxes):
            return box
    return None


def crop_items(frame, negatives, rng):
    """Labelled boxes for one frame: `hard` adds unfocused controls to the plain background negatives of the control arm.

    Unknown and obscured frames give nothing: missing focus is never a negative.
    """
    state = frame['focusState']
    if state not in ('focused', 'verified_no_focus'):
        return []
    items = [('positive', frame['targetBox'], 1)] if state == 'focused' else []
    if negatives == 'hard':
        items += [('unfocused-control', c['box'], 0) for c in frame['controls'] if not c['focused']]
    plain = _plain_box(rng, frame, [c['box'] for c in frame['controls']])
    if plain:
        items.append(('plain', plain, 0))
    return items


def build_crops(frames, out_dir, negatives='hard', seed=596):
    """Write crop PNGs and a `focus-ring-crops-v1` membership. No pixels in two labels or in train and development."""
    q.require(negatives in ('hard', 'plain'), 'crop_negatives')
    out_dir = Path(out_dir)
    (out_dir / 'crops').mkdir(parents=True, exist_ok=True)
    rng, rows, seen = random.Random(seed), [], {}
    for frame in sorted(frames, key=lambda f: f['id']):
        role = TRAINABLE_ROLES.get(frame['role'])
        items = crop_items(frame, negatives, rng) if role else []
        if not items:
            continue
        with Image.open(q.local_path(q.ROOT, frame['image']['path'])) as im:
            q.require(q.digest(q.local_path(q.ROOT, frame['image']['path'])) == frame['image']['sha256'], 'frame_image_changed')
            rgb = im.convert('RGB')
            for index, (family, box, label) in enumerate(items):
                crop = make_crop(rgb, box)
                pixels = hashlib.sha256(crop.tobytes()).hexdigest()
                seen.setdefault(pixels, set()).add((label, role))
                path = out_dir / 'crops' / f'{pixels}.png'
                if not path.exists():
                    crop.save(path)
                rows.append(dict(id=f"{frame['id']}-{index}", path=q.relative(path), sha256=q.digest(path), pixels=pixels,
                                 label=label, role=role, family=family, frame=frame['id'], layoutId=frame['layoutId']))
    conflicts = {p for p, uses in seen.items() if len({u[0] for u in uses}) > 1 or len({u[1] for u in uses}) > 1}
    kept = [r for r in rows if r['pixels'] not in conflicts]
    doc = dict(version=CROPS, negatives=negatives, seed=seed, preprocessing='focusring-geometry-016-pil-bilinear-256',
               droppedForPixelConflicts=len(rows) - len(kept),
               counts={f'{r}/{lab}': sum(x['role'] == r and x['label'] == lab for x in kept) for r in ('train', 'development') for lab in (0, 1)},
               rows=[{k: v for k, v in r.items() if k != 'pixels'} for r in kept])
    q.save(out_dir / 'crops.json', doc, replace=True)
    return doc


def validate_crops(doc):
    q.require(doc.get('version') == CROPS, 'crops_version')
    rows = doc['rows']
    q.require(rows and len({r['id'] for r in rows}) == len(rows), 'crops_rows')
    for r in rows:
        q.require(r['label'] in (0, 1) and r['role'] in ('train', 'development'), 'crops_row_fields')
    return rows


def _backbone():
    from train_focus_ring_detector import load_mobilenetv4_conv_small
    return load_mobilenetv4_conv_small()(pretrained=False, num_classes=1)


def write_initialization(path, seed=371):
    """A seeded random initialization, pinned like any checkpoint, for arms that do not start from fdr001."""
    import torch
    torch.manual_seed(seed)
    torch.save(dict(state_dict=_backbone().state_dict(), model=MODEL, initialization=f'random-seed-{seed}'), path)
    return path


def _tensor(paths):
    import numpy as np
    import torch
    arrays = []
    for path in paths:
        with Image.open(path) as image:
            q.require(image.size == (256, 256), 'crop_size')
            arrays.append(np.array(image.convert('RGB'), copy=True))
    return torch.from_numpy(np.stack(arrays)).permute(0, 3, 1, 2).contiguous().float().div_(255)


def train(crops_path, initialization, output, epochs=30, seed=371, threads=4):
    """Fixed-last CPU fit. Writes final.pt, history.json and training-report.json into `output`."""
    import numpy as np
    import torch
    from torch import nn
    q.require(type(epochs) is int and 1 <= epochs <= 30, 'cpu_epochs')
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    rows = validate_crops(q.load(crops_path))
    train_rows = [r for r in rows if r['role'] == 'train']
    paths = [q.local_path(q.ROOT, r['path']) for r in train_rows]
    q.require(all(q.digest(p) == r['sha256'] for p, r in zip(paths, train_rows)), 'crop_changed')
    positive = sum(r['label'] for r in train_rows)
    q.require(0 < positive < len(train_rows), 'cpu_class_support')
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    torch.set_num_threads(threads)
    model = _backbone()
    start = torch.load(initialization, map_location='cpu', weights_only=True)
    model.load_state_dict(start['state_dict'], strict=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=RECIPE['lr'])
    scheduler = torch.optim.lr_scheduler.StepLR(optimizer, step_size=10, gamma=.5)
    criterion = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([(len(train_rows) - positive) / positive]))
    x_all = _tensor(paths)
    y_all = torch.tensor([float(r['label']) for r in train_rows])
    history, updates = [], 0
    for epoch in range(1, epochs + 1):
        model.train()
        total = 0.0
        order = torch.randperm(len(train_rows)).tolist()
        for offset in range(0, len(order), RECIPE['batch']):
            index = order[offset:offset + RECIPE['batch']]
            if len(index) == 1:
                index = index * 2  # BatchNorm needs 2 samples, as in train_native_hcf.
            optimizer.zero_grad()
            loss = criterion(model(x_all[index]).reshape(-1), y_all[index])
            q.require(torch.isfinite(loss).item(), 'cpu_nonfinite_loss')
            loss.backward()
            optimizer.step()
            total += float(loss.item()) * len(index)
            updates += 1
        scheduler.step()
        history.append(dict(epoch=epoch, trainLoss=total / len(train_rows)))
    weights = output / 'final.pt'
    torch.save(dict(state_dict={k: v.detach().cpu() for k, v in model.state_dict().items()}, epoch=epochs, model=MODEL), weights)
    q.save(output / 'history.json', history, replace=True)
    report = dict(version='focus-ring-cpu-training-v1', recipe=RECIPE, epochs=epochs, seed=seed, threads=threads,
                  torchVersion=str(torch.__version__), crops=dict(path=q.relative(Path(crops_path)), sha256=q.digest(crops_path)),
                  initialization=dict(path=q.relative(Path(initialization)), sha256=q.digest(initialization)),
                  trainCrops=len(train_rows), positives=positive, optimizerUpdates=updates,
                  weightsSHA256=q.digest(weights), modelAccepted=False)
    q.save(output / 'training-report.json', report, replace=True)
    return report


def load_model(weights):
    import torch
    model = _backbone()
    model.load_state_dict(torch.load(weights, map_location='cpu', weights_only=True)['state_dict'], strict=True)
    return model.eval()


def probability_fn(weights):
    """Return `fn(image_path, boxes) -> probabilities` for the rescoring arms (PyTorch CPU)."""
    import torch
    model = load_model(weights)

    def score(path, boxes):
        with Image.open(path) as im:
            rgb = im.convert('RGB')
            crops = [make_crop(rgb, box) for box in boxes]
        import numpy as np
        x = torch.from_numpy(np.stack([np.array(c, copy=True) for c in crops])).permute(0, 3, 1, 2).float().div_(255)
        with torch.no_grad():
            return torch.sigmoid(model(x)).reshape(-1).tolist()
    return score


def export(weights, out_dir, experimental_id, reference_crops=()):
    """Trace and convert with the shipped FocusRing contract. Returns the export report plus PyTorch references."""
    import coremltools as ct
    import torch
    from torch import nn
    from export_focus_ring_coreml import convert_traced

    class ExportWrapper(nn.Module):
        """Same mapping as export_focus_ring_coreml.main: is_focused_prob and confidence."""

        def __init__(self, inner):
            super().__init__()
            self.inner = inner

        def forward(self, x):
            prob = torch.sigmoid(self.inner(x).reshape(-1)[:1])
            return prob.reshape(1), ((prob - 0.5).abs() * 2.0).reshape(1)

    weights, out_dir = Path(weights), Path(out_dir)
    traced = torch.jit.trace(ExportWrapper(load_model(weights)).eval(), torch.zeros(1, 3, 256, 256))
    args = SimpleNamespace(precision='fp32', experimental_id=experimental_id, pixel_contract='RGB255 focusring-geometry-016',
                           maximum_package_bytes=50_000_000)
    code = convert_traced(args, weights, q.digest(weights), out_dir, MODEL, traced, torch, ct)
    report = json.loads((out_dir / 'focus_ring_detector_training_report.json').read_text())
    references = []
    if reference_crops:
        model = load_model(weights)
        x = _tensor([q.local_path(q.ROOT, r['path']) for r in reference_crops])
        with torch.no_grad():
            references = [dict(id=r['id'], sha256=r['sha256'], torchProbability=round(float(p), 6))
                          for r, p in zip(reference_crops, torch.sigmoid(model(x)).reshape(-1).tolist())]
    report.update(sizeGateExitCode=code, coremlPredictionChecked=False,
                  parityPending='Run Core ML prediction on macOS and compare with torchProbability (tolerance 1e-3).',
                  torchReferences=references)
    (out_dir / 'focus_ring_detector_training_report.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=['crops', 'init', 'train', 'export'])
    parser.add_argument('source', nargs='?', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--negatives', default='hard', choices=['hard', 'plain'])
    parser.add_argument('--initialization', type=Path)
    parser.add_argument('--epochs', type=int, default=30)
    parser.add_argument('--seed', type=int, default=371)
    parser.add_argument('--id', default='cpu')
    args = parser.parse_args()
    if args.action == 'crops':
        value = build_crops(validate_frames(q.load(args.source)), args.out, args.negatives)['counts']
    elif args.action == 'init':
        value = str(write_initialization(args.out, args.seed))
    elif args.action == 'train':
        value = train(args.source, args.initialization, args.out, args.epochs, args.seed)
    else:
        value = export(args.source, args.out, args.id)
    print(json.dumps(value, indent=2))


if __name__ == '__main__':
    main()
