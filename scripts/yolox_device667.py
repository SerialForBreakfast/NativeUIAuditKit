# Copyright (c) Megvii Inc. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
# Adapted from YOLOX commit 6ddff4824372906469a7fae2dc3206c7aa4bbaee:
# yolox/models/losses.py, yolox/utils/boxes.py and (text rewrite, MPS only) yolox/models/yolo_head.py.
# Original license: https://github.com/Megvii-BaseDetection/YOLOX/blob/6ddff4824372906469a7fae2dc3206c7aa4bbaee/LICENSE
# Only numeric change: Tensor.type(Tensor.type()) -> explicit dtype/device .to().
# Second change, MPS only (LICENSE667, 2026-12-01): in YOLOXHead.get_losses the 3 gradient-carrying selections
# `x.view(-1, C)[fg_masks]` become `torch.masked_select(...)`: same values in the same order, but the backward pass
# avoids index_put with accumulation, which has no deterministic MPS kernel.
# The underlying overlap and loss formulas remain unchanged.
import torch
import torch.nn as nn

def device_bboxes_iou(bboxes_a, bboxes_b, xyxy=True):
    if bboxes_a.shape[1] != 4 or bboxes_b.shape[1] != 4:
        raise IndexError

    if xyxy:
        tl = torch.max(bboxes_a[:, None, :2], bboxes_b[:, :2])
        br = torch.min(bboxes_a[:, None, 2:], bboxes_b[:, 2:])
        area_a = torch.prod(bboxes_a[:, 2:] - bboxes_a[:, :2], 1)
        area_b = torch.prod(bboxes_b[:, 2:] - bboxes_b[:, :2], 1)
    else:
        tl = torch.max(
            (bboxes_a[:, None, :2] - bboxes_a[:, None, 2:] / 2),
            (bboxes_b[:, :2] - bboxes_b[:, 2:] / 2),
        )
        br = torch.min(
            (bboxes_a[:, None, :2] + bboxes_a[:, None, 2:] / 2),
            (bboxes_b[:, :2] + bboxes_b[:, 2:] / 2),
        )

        area_a = torch.prod(bboxes_a[:, 2:], 1)
        area_b = torch.prod(bboxes_b[:, 2:], 1)
    en = (tl < br).to(dtype=tl.dtype, device=tl.device).prod(dim=2)
    area_i = torch.prod(br - tl, 2) * en  # * ((tl < br).all())
    return area_i / (area_a[:, None] + area_b - area_i)


class DeviceIOULoss(nn.Module):
    def __init__(self, reduction="none", loss_type="iou"):
        super(DeviceIOULoss, self).__init__()
        self.reduction = reduction
        self.loss_type = loss_type

    def forward(self, pred, target):
        assert pred.shape[0] == target.shape[0]

        pred = pred.view(-1, 4)
        target = target.view(-1, 4)
        tl = torch.max(
            (pred[:, :2] - pred[:, 2:] / 2), (target[:, :2] - target[:, 2:] / 2)
        )
        br = torch.min(
            (pred[:, :2] + pred[:, 2:] / 2), (target[:, :2] + target[:, 2:] / 2)
        )

        area_p = torch.prod(pred[:, 2:], 1)
        area_g = torch.prod(target[:, 2:], 1)

        en = (tl < br).to(dtype=tl.dtype, device=tl.device).prod(dim=1)
        area_i = torch.prod(br - tl, 1) * en
        area_u = area_p + area_g - area_i
        iou = (area_i) / (area_u + 1e-16)

        if self.loss_type == "iou":
            loss = 1 - iou ** 2
        elif self.loss_type == "giou":
            c_tl = torch.min(
                (pred[:, :2] - pred[:, 2:] / 2), (target[:, :2] - target[:, 2:] / 2)
            )
            c_br = torch.max(
                (pred[:, :2] + pred[:, 2:] / 2), (target[:, :2] + target[:, 2:] / 2)
            )
            area_c = torch.prod(c_br - c_tl, 1)
            giou = iou - (area_c - area_u) / area_c.clamp(1e-16)
            loss = 1 - giou.clamp(min=-1.0, max=1.0)

        if self.reduction == "mean":
            loss = loss.mean()
        elif self.reduction == "sum":
            loss = loss.sum()

        return loss

def install_for_mps(model):
    """Local-process device compatibility; pinned upstream files stay untouched."""
    import yolox.models.yolo_head as head_module
    # This symbol is read by upstream get_assignments at call time.
    head_module.bboxes_iou = device_bboxes_iou
    old = model.head.iou_loss
    if not isinstance(old, DeviceIOULoss):
        model.head.iou_loss = DeviceIOULoss(reduction=old.reduction, loss_type=old.loss_type)

    if not getattr(head_module.YOLOXHead.get_losses, "_license667_masked_select", False):
        head_module.YOLOXHead.get_losses = masked_select_get_losses(head_module)


UPSTREAM_HEAD_SHA256 = "0275bcdeb1b1d5dbd3172fc4897c75cb161f707843983bf582fb087676f969c2"
MASK_REWRITES = (
    ("bbox_preds.view(-1, 4)[fg_masks]", "torch.masked_select(bbox_preds.view(-1, 4), fg_masks[:, None]).view(-1, 4)"),
    ("cls_preds.view(-1, self.num_classes)[fg_masks]",
     "torch.masked_select(cls_preds.view(-1, self.num_classes), fg_masks[:, None]).view(-1, self.num_classes)"),
    ("origin_preds.view(-1, 4)[fg_masks]", "torch.masked_select(origin_preds.view(-1, 4), fg_masks[:, None]).view(-1, 4)"),
)


def masked_select_get_losses(head_module):
    """Build get_losses from the pinned upstream text with only MASK_REWRITES applied; fail closed otherwise."""
    import hashlib, inspect, textwrap
    from pathlib import Path
    source_file = Path(inspect.getsourcefile(head_module))
    if hashlib.sha256(source_file.read_bytes()).hexdigest() != UPSTREAM_HEAD_SHA256:
        raise RuntimeError("yolox_device667_upstream_head_changed")
    text = textwrap.dedent(inspect.getsource(head_module.YOLOXHead.get_losses))
    for old, new in MASK_REWRITES:
        if text.count(old) != 1:
            raise RuntimeError("yolox_device667_mask_rewrite_mismatch")
        text = text.replace(old, new)
    if "[fg_masks]" in text:
        raise RuntimeError("yolox_device667_mask_rewrite_incomplete")
    namespace = dict(vars(head_module))
    exec(compile(text, str(source_file) + " (LICENSE667 masked_select rewrite)", "exec"), namespace)
    function = namespace["get_losses"]
    function._license667_masked_select = True
    return function
