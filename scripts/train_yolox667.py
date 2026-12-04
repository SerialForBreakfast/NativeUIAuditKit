"""Independent YOLOX preparation. No fit command until runner qualification.

Own data transforms; model/optimizer/EMA implementations come from pinned YOLOX.
No Ultralytics code, imports, weights, or teacher outputs are used.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'third_party/YOLOX'
SOURCE_REVISION = '6ddff4824372906469a7fae2dc3206c7aa4bbaee'
NANO_SHA256 = 'cd28f55fbbc1829f99d9ac9b38a16d259a22889739c8728ea877610201feff7b'
CLASSES = ('button','cell','picture','textField','toggle','segmentedControl','pageControl','bar','dialog','indicator')

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

@dataclass(frozen=True)
class Configuration:
    seed: int = 371
    epochs: int = 100
    size: int = 640
    close_mosaic: int = 15
    batch_size: int = 8
    augmentation: str = 'quadrant-mosaic-hsv-v1'
    selection: str = 'fixed-last'
    def validate(self):
        if self.seed not in (371,372) or self.epochs != 100 or self.size != 640:
            raise ValueError('unqualified seed, epoch count or input size')
        if self.close_mosaic != 15 or self.batch_size <= 0:
            raise ValueError('unqualified schedule')
        if self.augmentation != 'quadrant-mosaic-hsv-v1' or self.selection != 'fixed-last':
            raise ValueError('unqualified recipe')
        return self

def centered(image, boxes, size):
    """RGB PIL input; pixel xyxy boxes with class in column zero."""
    scale=min(size/image.width,size/image.height)
    w,h=int(image.width*scale),int(image.height*scale)
    dx,dy=(size-w)//2,(size-h)//2
    canvas=Image.new('RGB',(size,size),(114,114,114))
    canvas.paste(image.resize((w,h),Image.Resampling.BILINEAR),(dx,dy))
    result=boxes.astype(np.float32,copy=True)
    # Use actual rounded image dimensions, not the ideal scale.
    result[:,[1,3]]=result[:,[1,3]]*(w/image.width)+dx
    result[:,[2,4]]=result[:,[2,4]]*(h/image.height)+dy
    return canvas,result

def hsv(image,rng):
    arr=np.array(image.convert('HSV')).astype(np.float32)
    arr[:,:,0]=(arr[:,:,0]+rng.uniform(-.015,.015)*255)%256
    arr[:,:,1]=np.clip(arr[:,:,1]*rng.uniform(.7,1.3),0,255)
    arr[:,:,2]=np.clip(arr[:,:,2]*rng.uniform(.8,1.2),0,255)
    return Image.fromarray(arr.astype(np.uint8),'HSV').convert('RGB')

class PreparedDataset:
    """Read only the hash-validated preparation output. No silent box truncation."""
    def __init__(self,directory,role,configuration):
        self.config=configuration.validate();self.role=role;self.epoch=0
        if role not in ('train','calibration'):raise ValueError('invalid role')
        self.root=Path(directory);self.images=sorted((self.root/'images'/role).glob('*'))
        if not self.images:raise ValueError('empty prepared role')
    def __len__(self):return len(self.images)
    def set_epoch(self,epoch):
        if not 0<=epoch<self.config.epochs:raise ValueError('epoch out of bounds')
        self.epoch=epoch
    def source(self,index):
        path=self.images[index]
        with Image.open(path) as im:image=im.convert('RGB')
        values=[]
        for line in (self.root/'labels'/self.role/(path.stem+'.txt')).read_text().splitlines():
            c,x,y,w,h=map(float,line.split())
            if c!=int(c) or not 0<=c<len(CLASSES):raise ValueError('invalid class')
            values.append([c,(x-w/2)*image.width,(y-h/2)*image.height,(x+w/2)*image.width,(y+h/2)*image.height])
        return image,np.asarray(values,dtype=np.float32).reshape(-1,5)
    def __getitem__(self,index):
        rng=np.random.default_rng(np.random.SeedSequence([self.config.seed,self.epoch,index]))
        mosaic=self.role=='train' and self.epoch<self.config.epochs-self.config.close_mosaic
        if mosaic:
            canvas=Image.new('RGB',(self.config.size,self.config.size),(114,114,114));all_boxes=[]
            indices=[index]+rng.integers(0,len(self),size=3).tolist();half=self.config.size//2
            for quadrant,j in enumerate(indices):
                image,boxes=self.source(j);image,boxes=centered(image,boxes,half)
                dx,dy=(quadrant%2)*half,(quadrant//2)*half
                boxes[:,[1,3]]+=dx;boxes[:,[2,4]]+=dy
                canvas.paste(image,(dx,dy));all_boxes.append(boxes)
            boxes=np.concatenate(all_boxes);image=canvas
        else:image,boxes=centered(*self.source(index),self.config.size)
        if self.role=='train':image=hsv(image,rng)
        # YOLOX loss expects class,cx,cy,w,h in input pixels.
        targets=boxes.copy();targets[:,1:3]=(boxes[:,1:3]+boxes[:,3:5])/2;targets[:,3:5]=boxes[:,3:5]-boxes[:,1:3]
        if not np.isfinite(targets).all() or np.any(targets[:,3:5]<=0):raise ValueError('invalid transformed box')
        pixels=np.asarray(image)[:,:,::-1].transpose(2,0,1).copy().astype(np.float32)
        return pixels,targets

def collate(samples):
    import torch
    count=max((len(t) for _,t in samples),default=0)
    targets=np.zeros((len(samples),count,5),dtype=np.float32)
    for i,(_,t) in enumerate(samples):targets[i,:len(t)]=t
    return torch.from_numpy(np.stack([x for x,_ in samples])),torch.from_numpy(targets)

def initialize(configuration,weights):
    """Build ten-role model without performing forward/backward or fitting."""
    configuration.validate()
    revision=subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip()
    if revision!=SOURCE_REVISION or digest(weights)!=NANO_SHA256:raise ValueError('initializer identity mismatch')
    sys.path.insert(0,str(SOURCE))
    import torch
    from yolox.exp import get_exp
    random.seed(configuration.seed);np.random.seed(configuration.seed);torch.manual_seed(configuration.seed)
    torch.use_deterministic_algorithms(True)
    exp=get_exp(None,'yolox-nano');exp.num_classes=len(CLASSES);exp.max_epoch=configuration.epochs
    exp.no_aug_epochs=configuration.close_mosaic;exp.input_size=(configuration.size,configuration.size)
    model=exp.get_model();state=torch.load(weights,map_location='cpu',weights_only=True)['model']
    fresh=model.state_dict();new={k for k in fresh if k.startswith('head.cls_preds.')}
    if len(new)!=6 or set(state)!=set(fresh):raise ValueError('unexpected head structure')
    transferred={k:v for k,v in state.items() if k not in new}
    if any(fresh[k].shape!=v.shape for k,v in transferred.items()):raise ValueError('incompatible initializer')
    info=model.load_state_dict(transferred,strict=False)
    if set(info.missing_keys)!=new or info.unexpected_keys:raise ValueError('transfer mismatch')
    return model,exp,{'transferredTensors':len(transferred),'initializedTensors':sorted(new)}

def checkpoint_payload(model,ema,optimizer,epoch,step,identity):
    import torch
    return {'model':model.state_dict(),'ema':ema.ema.state_dict(),'ema_updates':ema.updates,
            'optimizer':optimizer.state_dict(),'epoch':epoch,'step':step,'identity':identity,
            'rng':{'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state(),
                   'mps':torch.mps.get_rng_state() if next(model.parameters()).device.type=='mps' else None}}

def save_checkpoint(path,payload):
    import torch
    path=Path(path);temporary=path.with_suffix(path.suffix+'.tmp')
    if temporary.exists():raise ValueError('unfinished checkpoint write')
    torch.save(payload,temporary);os.replace(temporary,path)

def check_resume_identity(payload,expected):
    if payload.get('identity')!=expected:raise ValueError('resume identity mismatch')
    for key in ('model','ema','ema_updates','optimizer','epoch','step','rng'):
        if key not in payload:raise ValueError('incomplete resume state')



def optimizer_step(model, ema, optimizer, scheduler, images, targets, step, device):
    """One production update, shared with bounded execution qualification."""
    import torch
    rate = scheduler.update_lr(step + 1)
    for group in optimizer.param_groups:
        group['lr'] = rate
    images = images.to(device); targets = targets.to(device)
    optimizer.zero_grad(set_to_none=True)
    # Upstream string Tensor.type("torch.mps.FloatTensor") is unsupported.
    # Populate its standard grid cache with the same values on the input device.
    # No weights, losses, coordinates or assignment logic change.
    if images.device.type == 'mps':
        from yolox_device667 import install_for_mps
        install_for_mps(model)
        for k, stride in enumerate(model.head.strides):
            height, width = images.shape[-2] // stride, images.shape[-1] // stride
            grid = model.head.grids[k]
            if grid.shape[2:4] != (height, width) or grid.device != images.device:
                yy, xx = torch.meshgrid(torch.arange(height, device=images.device),
                                       torch.arange(width, device=images.device), indexing='ij')
                model.head.grids[k] = torch.stack((xx, yy), 2).reshape(1, 1, height, width, 2).to(images.dtype)
    result = model(images, targets); loss = result['total_loss']
    if not torch.isfinite(loss):
        raise FloatingPointError('nonfinite loss')
    loss.backward()
    if any(p.grad is not None and not torch.isfinite(p.grad).all() for p in model.parameters()):
        raise FloatingPointError('nonfinite gradient')
    optimizer.step(); ema.update(model)
    return float(loss.detach().cpu())


def restore_checkpoint(path, expected_sha256, identity, model, ema, optimizer, *, device, iterations, epochs):
    """Restore a hash-pinned, complete epoch boundary; never guess run identity."""
    import torch
    if expected_sha256 is None or digest(path) != expected_sha256:
        raise ValueError('unpinned resume')
    payload = torch.load(path, map_location=device, weights_only=False)
    check_resume_identity(payload, identity)
    epoch = payload['epoch']; step = payload['step']
    if not 0 <= epoch < epochs or step != epoch * iterations:
        raise ValueError('resume must be a completed epoch boundary')
    rng = payload['rng']
    if not isinstance(rng, dict) or not all(k in rng for k in ('python','numpy','torch')):
        raise ValueError('incomplete random state')
    if device == 'mps' and rng.get('mps') is None:
        raise ValueError('missing MPS random state')
    model.load_state_dict(payload['model'], strict=True)
    ema.ema.load_state_dict(payload['ema'], strict=True)
    ema.updates = payload['ema_updates']; optimizer.load_state_dict(payload['optimizer'])
    random.setstate(rng['python']); np.random.set_state(rng['numpy'])
    torch.set_rng_state(rng['torch'].cpu())
    if device == 'mps':
        torch.mps.set_rng_state(rng['mps'].cpu())
    return epoch, step


# LICENSE667 2026-12-01: 1 loader process decoded 32 PNG files per mosaic batch and limited a fit to about
# 1.9 s per update. Samples are seeded per (seed, epoch, index) and the order comes from the per-epoch generator, so
# worker processes do not change the batches (test_loader_workers_give_identical_batches).
LOADER_WORKERS = 6
# LICENSE667 2026-12-03: s371-mps-r2 stopped making progress after epoch 71 (no batch for about 13 h; 11 leaked
# semaphores at shutdown), so a hung loader worker can stall a fit. A batch that takes longer than LOADER_TIMEOUT
# raises; fit_prepared then restores the last epoch boundary (exact resume, qualified) and repeats the epoch.
LOADER_TIMEOUT = 600
LOADER_RETRIES = 3


def epoch_loader(dataset, configuration, epoch, workers=LOADER_WORKERS):
    """The training loader for 1 epoch. The batch order depends only on seed and epoch."""
    import torch
    from torch.utils.data import DataLoader
    generator=torch.Generator().manual_seed(configuration.seed+epoch)
    return DataLoader(dataset,batch_size=configuration.batch_size,shuffle=True,num_workers=workers,
                      collate_fn=collate,generator=generator,drop_last=False,
                      persistent_workers=False,prefetch_factor=4 if workers else None,
                      timeout=LOADER_TIMEOUT if workers else 0)


def loader_failure(error):
    """True for a stalled or dead loader worker, the only failures that fit_prepared repeats."""
    text = str(error)
    return isinstance(error, RuntimeError) and ('DataLoader timed out' in text or 'exited unexpectedly' in text)


def fit_prepared(prepared, weights, configuration, max_seconds, *, device="cpu", resume=None, resume_sha256=None):
    """Runner integration entry point; not exposed by the preparation CLI.

    Requires a separately approved runner job. CPU updates and restoration pass
    bounded component tests. Full epochs and MPS remain unqualified; preparation
    alone is not execution authority.
    """
    import torch
    from torch.utils.data import DataLoader
    configuration.validate();prepared=Path(prepared)
    receipt=json.loads((prepared/'preparation.json').read_text())
    if receipt['configuration']!=asdict(configuration):raise ValueError('prepared recipe changed')
    if not receipt.get('preparedFiles'):raise ValueError('missing prepared file pins')
    for name,sha in receipt['preparedFiles'].items():
        if digest(prepared/name)!=sha:raise ValueError('prepared file changed: '+name)
    if device not in ('cpu','mps') or max_seconds<=0:raise ValueError('invalid runtime configuration')
    model,experiment,transfer=initialize(configuration,weights)
    from yolox.utils import ModelEMA
    model.to(device);model.train()
    if experiment.model is not model:raise ValueError('optimizer model identity mismatch')
    optimizer=experiment.get_optimizer(configuration.batch_size)
    ema=ModelEMA(model)
    dataset=PreparedDataset(prepared/'dataset','train',configuration)
    iterations=(len(dataset)+configuration.batch_size-1)//configuration.batch_size
    scheduler=experiment.get_lr_scheduler(experiment.basic_lr_per_img*configuration.batch_size,iterations)
    identity={'configuration':asdict(configuration),'membershipSHA256':receipt['membershipSHA256'],
              'sourceRevision':SOURCE_REVISION,'weightsSHA256':digest(weights),'names':list(CLASSES),
              'device':device,'iterationsPerEpoch':iterations,
              'trainerSHA256':digest(Path(__file__)),
              'deviceAdapterSHA256':digest(ROOT/'scripts/yolox_device667.py'),
              'preparationSHA256':digest(prepared/'preparation.json')}
    start_epoch=0;step=0
    if resume is not None:
        start_epoch, step = restore_checkpoint(resume, resume_sha256, identity, model, ema, optimizer,
                                               device=device, iterations=iterations, epochs=configuration.epochs)
    elif (prepared/'last.pth').exists():raise ValueError('existing run requires explicit pinned resume')
    else:save_checkpoint(prepared/'last.pth',checkpoint_payload(model,ema,optimizer,0,0,identity))
    started=time.monotonic();retries=0;epoch=start_epoch
    while epoch<configuration.epochs:
        dataset.set_epoch(epoch)
        loader=epoch_loader(dataset,configuration,epoch)
        if epoch>=configuration.epochs-configuration.close_mosaic:model.head.use_l1=True
        losses=[]
        try:
            for images,targets in loader:
                if time.monotonic()-started>=max_seconds:
                    raise TimeoutError('approved time exhausted; retain last complete epoch checkpoint')
                loss = optimizer_step(model, ema, optimizer, scheduler, images, targets, step, device)
                step += 1; losses.append(loss)
        except RuntimeError as error:
            if not loader_failure(error) or retries>=LOADER_RETRIES:raise
            retries+=1;del loader
            with (prepared/'loader-retries.jsonl').open('a') as log:
                log.write(json.dumps({'epoch':epoch+1,'retry':retries,'error':str(error)[:300],
                                      'elapsedSeconds':time.monotonic()-started})+'\n')
            restored,step=restore_checkpoint(prepared/'last.pth',digest(prepared/'last.pth'),identity,model,ema,optimizer,
                                             device=device,iterations=iterations,epochs=configuration.epochs)
            if restored!=epoch:raise ValueError('loader retry boundary mismatch')
            continue
        payload=checkpoint_payload(model,ema,optimizer,epoch+1,step,identity)
        save_checkpoint(prepared/'last.pth',payload)
        if (epoch+1)%10==0:save_checkpoint(prepared/f'epoch-{epoch+1:03}.pth',payload)
        with (prepared/'epochs.jsonl').open('a') as log:
            log.write(json.dumps({'epoch':epoch+1,'step':step,'trainingLoss':sum(losses)/len(losses),
                                  'elapsedSeconds':time.monotonic()-started,'provisional':True})+'\n')
        epoch+=1
    save_checkpoint(prepared/'final-ema.pth',{'model':ema.ema.state_dict(),'names':list(CLASSES),
                                            'identity':identity,'epoch':configuration.epochs})
    return {'completedEpochs':configuration.epochs,'step':step,'identity':identity,'provisional':True}


def prepare(membership,output,configuration):
    configuration.validate();membership=Path(membership);output=Path(output)
    if output.exists() and (any((output/name).exists() for name in ('dataset','preparation.json','epochs.jsonl')) or any(output.glob('*.pth'))):
        raise ValueError('preparation or run already exists; use a new output directory')
    data=json.loads(membership.read_text())
    if tuple(data['names'])!=CLASSES:raise ValueError('class order differs from qualified contract')
    if sum(r['role']=='train' for r in data['rows'])<1000:raise ValueError('full-scale membership required')
    # Existing validator; deliberately never calls its Ultralytics training function.
    from detector_training419 import prepare as prepare_membership
    dataset,counts=prepare_membership(data,output)
    report={'prepared':True,'fitReady':False,'fitStarted':False,'membershipSHA256':digest(membership),
            'sourceRevision':SOURCE_REVISION,'configuration':asdict(configuration),'names':data['names'],
            'counts':counts,'dataset':str(dataset),
            'preparedFiles':{str(p.relative_to(output)):digest(p) for p in sorted((output/'dataset').rglob('*')) if p.is_file()},'remaining':['runner adapter','training-loop execution qualification','resume execution qualification','exact job approval']}
    (output/'preparation.json').write_text(json.dumps(report,indent=2)+'\n')
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--membership',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path);parser.add_argument('--seed',type=int,choices=[371,372],default=371)
    args=parser.parse_args();print(json.dumps(prepare(args.membership,args.out,Configuration(seed=args.seed)),indent=2))
if __name__=='__main__':main()
