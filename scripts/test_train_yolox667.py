import json, tempfile, unittest
from pathlib import Path
import numpy as np
from PIL import Image
from train_yolox667 import Configuration,PreparedDataset,centered,collate,check_resume_identity,prepare
class _SlowDataset:
 """A dataset whose worker stalls (module level, so spawned workers can import it)."""
 def __len__(self):return 1
 def __getitem__(self,index):
  import time;time.sleep(30);return 0
class PreparationTests(unittest.TestCase):
 def test_letterbox_rounding_and_channel_order(self):
  im=Image.new('RGB',(101,50),(250,20,10));b=np.array([[0,0,0,101,50]],dtype=np.float32)
  image,box=centered(im,b,640)
  np.testing.assert_allclose(box,[[0,0,162,640,478]])
  self.assertEqual(image.size,(640,640))
 def test_recipe_determinism_calibration_and_no_truncation(self):
  with tempfile.TemporaryDirectory(dir='/private/tmp') as d:
   root=Path(d)
   for role in ('train','calibration'):
    (root/'images'/role).mkdir(parents=True);(root/'labels'/role).mkdir(parents=True)
    for i in range(4):
     Image.new('RGB',(101,50),(50+i*40,20,10)).save(root/'images'/role/f'{i}.png')
     (root/'labels'/role/f'{i}.txt').write_text('0 .5 .5 .5 .5\n'*160)
   a=PreparedDataset(root,'train',Configuration());p,t=a[0];p2,t2=a[0]
   np.testing.assert_array_equal(p,p2);np.testing.assert_array_equal(t,t2);self.assertEqual(len(t),640)
   x,y=collate([a[0],a[1]]);self.assertEqual(tuple(y.shape),(2,640,5));self.assertEqual(tuple(x.shape),(2,3,640,640))
   a.set_epoch(85);self.assertEqual(len(a[0][1]),160)
   c=PreparedDataset(root,'calibration',Configuration());self.assertEqual(len(c[0][1]),160)
   self.assertEqual(c[0][0][0,320,320],10);self.assertEqual(c[0][0][2,320,320],50)
   c.set_epoch(99);np.testing.assert_array_equal(c[0][0],PreparedDataset(root,'calibration',Configuration())[0][0])
   b=PreparedDataset(root,'train',Configuration(seed=372));self.assertFalse(np.array_equal(p,b[0][0]))
 def test_existing_preparation_is_not_overwritten(self):
  with tempfile.TemporaryDirectory(dir='/private/tmp') as d:
   (Path(d)/'preparation.json').write_text('original')
   with self.assertRaises(ValueError):prepare('missing.json',d,Configuration())
   self.assertEqual((Path(d)/'preparation.json').read_text(),'original')
 def test_device_adapter_matches_upstream_cpu_math_and_gradients(self):
  import sys, torch
  from train_yolox667 import SOURCE
  sys.path.insert(0,str(SOURCE))
  from yolox.utils.boxes import bboxes_iou
  from yolox.models.losses import IOUloss
  from yolox_device667 import device_bboxes_iou,DeviceIOULoss
  torch.manual_seed(12)
  a=torch.rand(24,4)+1;b=torch.rand(24,4)+1
  for xyxy in (False,True):
   torch.testing.assert_close(device_bboxes_iou(a,b,xyxy),bboxes_iou(a,b,xyxy),rtol=0,atol=0)
  for kind in ('iou','giou'):
   for reduction in ('none','mean','sum'):
    x=a.clone().requires_grad_();y=a.clone().requires_grad_()
    old=IOUloss(reduction,kind)(x,b);new=DeviceIOULoss(reduction,kind)(y,b)
    torch.testing.assert_close(old,new,rtol=0,atol=0)
    old.sum().backward();new.sum().backward()
    torch.testing.assert_close(x.grad,y.grad,rtol=0,atol=0)
 def test_loader_workers_give_identical_batches(self):
  # LICENSE667 2026-12-01: worker processes must not change batch order, pixels or targets.
  import torch
  from train_yolox667 import epoch_loader, ROOT
  base=ROOT/'.build/debug-output';base.mkdir(parents=True,exist_ok=True)
  with tempfile.TemporaryDirectory(dir=base) as d:
   root=Path(d)
   for role in ('train',):
    (root/'images'/role).mkdir(parents=True);(root/'labels'/role).mkdir(parents=True)
    for i in range(20):
     Image.new('RGB',(160+i,90),(10*i,200-5*i,30)).save(root/'images'/role/f'{i:02}.png')
     (root/'labels'/role/f'{i:02}.txt').write_text(f'{i%10} .5 .5 .{2+i%5} .3\n')
   cfg=Configuration();data=PreparedDataset(root,'train',cfg)
   for epoch in (0,cfg.epochs-1):
    data.set_epoch(epoch)
    a=list(epoch_loader(data,cfg,epoch,workers=0));b=list(epoch_loader(data,cfg,epoch,workers=2))
    self.assertEqual(len(a),len(b))
    for (x,y),(u,v) in zip(a,b):
     self.assertTrue(torch.equal(x,u));self.assertTrue(torch.equal(y,v))
 def test_stalled_loader_worker_is_classified_for_epoch_retry(self):
  # LICENSE667 2026-12-03: a stalled worker must raise (not hang), with an error that fit_prepared repeats.
  import torch
  from torch.utils.data import DataLoader
  from train_yolox667 import loader_failure
  loader=DataLoader(_SlowDataset(),batch_size=1,num_workers=1,timeout=1)
  with self.assertRaises(RuntimeError) as caught:next(iter(loader))
  self.assertTrue(loader_failure(caught.exception))
  self.assertFalse(loader_failure(RuntimeError('MPS backend out of memory')))
  self.assertFalse(loader_failure(ValueError('DataLoader timed out')))
 def test_mps_masked_select_loss_equals_upstream_on_cpu(self):
  # LICENSE667 2026-12-01: the MPS-only get_losses rewrite must give exactly the upstream losses and gradients.
  import copy, sys, torch
  from train_yolox667 import SOURCE
  sys.path.insert(0,str(SOURCE))
  import yolox.models.yolo_head as yh
  from yolox.exp import get_exp
  from yolox_device667 import masked_select_get_losses
  original=yh.YOLOXHead.get_losses
  try:
   torch.manual_seed(7);exp=get_exp(None,'yolox-nano');exp.num_classes=10;model=exp.get_model().train()
   x=torch.rand(2,3,320,320)*255;labels=torch.zeros(2,4,5);labels[0,:2]=torch.tensor([[1,80,80,60,40],[3,200,150,90,120]]);labels[1,0]=torch.tensor([7,160,160,100,100])
   for use_l1 in (False,True):
    a=copy.deepcopy(model);b=copy.deepcopy(model);a.head.use_l1=b.head.use_l1=use_l1
    yh.YOLOXHead.get_losses=original;la=a(x,labels)
    yh.YOLOXHead.get_losses=masked_select_get_losses(yh);lb=b(x,labels)
    for key in la:torch.testing.assert_close(torch.as_tensor(la[key]),torch.as_tensor(lb[key]),rtol=0,atol=0)
    la['total_loss'].backward();lb['total_loss'].backward()
    for (n,p),(_,q) in zip(a.named_parameters(),b.named_parameters()):
     if p.grad is not None:torch.testing.assert_close(p.grad,q.grad,rtol=0,atol=0,msg=n)
  finally:
   yh.YOLOXHead.get_losses=original
 def test_configuration_and_resume_fail_closed(self):
  for cfg in (Configuration(seed=42),Configuration(epochs=1),Configuration(size=320)):
   with self.assertRaises(ValueError):cfg.validate()
  with self.assertRaises(ValueError):check_resume_identity({'identity':{}},{'seed':371})
  with self.assertRaises(ValueError):check_resume_identity({'identity':{}},{})
if __name__=='__main__':unittest.main()
