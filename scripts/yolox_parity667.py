"""Conversion-only parity on fixed D2 calibration pixels, not benchmark accuracy."""
import argparse,json,hashlib,time,statistics
from pathlib import Path
import numpy as np
from PIL import Image
import torch
import coremltools as ct
from export_yolox_coreml import ROOT,load_model

def letterbox(path):
    im=Image.open(path).convert('RGB');scale=min(640/im.width,640/im.height)
    w,h=int(im.width*scale),int(im.height*scale)
    canvas=Image.new('RGB',(640,640),(114,114,114));canvas.paste(im.resize((w,h),Image.Resampling.BILINEAR),((640-w)//2,(640-h)//2));return canvas

def iou(a,b):
    lo=np.maximum(a[:2]-a[2:]/2,b[:2]-b[2:]/2);hi=np.minimum(a[:2]+a[2:]/2,b[:2]+b[2:]/2)
    inter=np.maximum(0,hi-lo).prod();return float(inter/(a[2:].prod()+b[2:].prod()-inter+1e-12))

def nms(conf,boxes,threshold=.25):
    scores=conf.max(1);classes=conf.argmax(1);order=np.argsort(-scores,kind='stable');kept=[]
    for i in order:
        if scores[i]<threshold:break
        if not any(classes[i]==classes[j] and iou(boxes[i],boxes[j])>.3 for j in kept):kept.append(int(i))
    return [(int(classes[i]),float(scores[i]),boxes[i]) for i in kept]

def compare(a,b):
    used=set();errors=[]
    for cls,score,box in a:
        eligible=[(iou(box,ob),j) for j,(oc,os,ob) in enumerate(b) if oc==cls and j not in used]
        overlap,j=max(eligible,default=(0,-1))
        if overlap<.5:continue
        used.add(j);ob=b[j][2]
        corners=lambda x:np.concatenate([x[:2]-x[2:]/2,x[:2]+x[2:]/2])
        errors.append((float(np.max(np.abs(corners(box)-corners(ob)))*640),abs(score-b[j][1])))
    return dict(matched=len(errors),unmatchedTorch=len(a)-len(errors),unmatchedCoreML=len(b)-len(errors),maxEdgeErrorPixels=max([e[0] for e in errors],default=0),maxScoreError=max([e[1] for e in errors],default=0))

def run(variant,folder,units="CPU_ONLY",weights=None,num_classes=80):
    compute = getattr(ct.ComputeUnit, units)
    folder=Path(folder);torch.set_num_threads(4)
    weights = Path(weights) if weights else ROOT/f'NativeUITrainer/yolox/yolox_{variant}.pth'
    model=load_model(variant,weights,num_classes)
    raw=ct.models.MLModel(str(folder/('raw.mlpackage' if (folder/'raw.mlpackage').exists() else 'raw.mlmodel')),compute_units=compute)
    deployed=ct.models.MLModel(str(folder/('detector.mlpackage' if (folder/'detector.mlpackage').exists() else 'detector.mlmodel')),compute_units=compute)
    mp=ROOT/'reports/work/TRAIN666/membership/d2-v1/membership.json';membership=json.loads(mp.read_text())
    rows=sorted([r for r in membership['rows'] if r['role']=='calibration'],key=lambda r:r['id'])[:20];assert len(rows)==20
    results=[];times=[]
    for r in rows:
        p=ROOT/r['image']['path'];assert hashlib.sha256(p.read_bytes()).hexdigest()==r['image']['sha256']
        im=letterbox(p);x=torch.from_numpy(np.array(im)[:,:,::-1].copy().transpose(2,0,1)).float().unsqueeze(0)
        with torch.inference_mode(): tc,tb=[v.numpy() for v in model(x)]
        cr=raw.predict({'image':im});cc=cr['rawConfidence'];cb=cr['rawCoordinates']
        assert cc.shape==tc.shape and cb.shape==tb.shape
        start=time.perf_counter();pred=deployed.predict({'image':im,'confidenceThreshold':.25,'iouThreshold':.3});elapsed=(time.perf_counter()-start)*1000;times.append(elapsed)
        pc,pb=pred['confidence'],pred['coordinates'];a=nms(tc,tb);b=[(int(c.argmax()),float(c.max()),box) for c,box in zip(pc,pb)]
        cmp=compare(a,b);rawScores=float(np.max(np.abs(tc-cc)));rawBoxes=float(np.max(np.abs(tb-cb))*640)
        result=dict(id=r['id'],group=r['group'],image=r['image'],rawScoreMaxError=rawScores,rawCoordinateMaxErrorPixels=rawBoxes,torchDetections=len(a),coremlDetections=len(b),postNMS=cmp,coremlMs=elapsed)
        result['passed']=rawScores<=.01 and rawBoxes<=1 and cmp['unmatchedTorch']==0 and cmp['unmatchedCoreML']==0 and cmp['maxEdgeErrorPixels']<=1 and cmp['maxScoreError']<=.01
        results.append(result);print(r['id'],result['passed'],len(a),cmp,flush=True)
    report=dict(variant=variant,provisional=True,accuracyMeasured=False,scope=f'20 D2 calibration frames; {num_classes}-class head; '+units,weightsSHA256=hashlib.sha256(weights.read_bytes()).hexdigest(),manifestSHA256=hashlib.sha256(mp.read_bytes()).hexdigest(),passed=all(r['passed'] for r in results),totalMatched=sum(r['postNMS']['matched'] for r in results),medianWarmCoreMLMs=statistics.median(times[1:]),rows=results)
    (folder/('parity.json' if units=='CPU_ONLY' else 'parity-'+units+'.json')).write_text(json.dumps(report,indent=2)+'\n');print('PASS',report['passed'],'matched',report['totalMatched'],'median ms',report['medianWarmCoreMLMs'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--variant',required=True);p.add_argument('--folder',required=True);p.add_argument('--compute-units',default='CPU_ONLY',choices=['CPU_ONLY','ALL']);a=p.parse_args();run(a.variant,a.folder,a.compute_units)
