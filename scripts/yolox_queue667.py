"""T108 adapter for independent YOLOX; compilation never authorizes execution."""
import json
import shutil
from pathlib import Path
from dataclasses import asdict
import research_queue as q
from experiment_templates import checked
OUT = None

def configuration(document):
    from train_yolox667 import Configuration
    fields=set(asdict(Configuration()))
    q.require(set(document)==fields|{'initialization','device'},'yolox_configuration_fields')
    c=Configuration(**{k:document[k] for k in fields}).validate()
    q.require(document['device'] in ('cpu','mps'),'yolox_device')
    return c

def validate_inputs(refs):
    from train_yolox667 import CLASSES,NANO_SHA256
    cfg=q.load(checked(refs['configuration']));c=configuration(cfg)
    q.require(cfg['initialization']==refs['initialization'],'yolox_initialization_binding')
    q.require(refs['initialization']['sha256']==NANO_SHA256,'yolox_initializer_identity')
    membership=q.load(checked(refs['membership']))
    q.require(tuple(membership['names'])==CLASSES,'yolox_class_order')
    q.require(sum(r['role']=='train' for r in membership['rows'])>=1000,'yolox_full_scale_required')
    benchmark=q.load(checked(refs['benchmark']))
    forbidden={r['image']['sha256'] for r in benchmark['cases']}
    q.require(not forbidden & {r['image']['sha256'] for r in membership['rows']},'yolox_benchmark_overlap')
    q.require(len({r['independentLayoutId'] for r in benchmark['cases']})>=30,'yolox_benchmark_support')
    aliases={'newstv':'com.jordankoch.newstv','photo':'photo-guessing-game',
             'settings':'com.apple.tvsettings','tvsettings':'com.apple.tvsettings',
             'home':'com.apple.headboard','headboard':'com.apple.headboard',
             'swiftfin':'org.jellyfin.swiftfin','plozz':'com.thatcube.plozz',
             'strimr':'org.nuiak.rc561.strimr'}
    canonical=lambda value: aliases.get(value.lower(),value.lower())
    benchmark_apps={canonical(row['app']) for row in benchmark['cases']}
    real=[row for row in membership['rows'] if row.get('sourceRole')=='training-app-real']
    q.require(all(row.get('app') in ('newstv','photo') for row in real),'yolox_unapproved_training_app')
    q.require(not benchmark_apps & {canonical(row['app']) for row in real},'yolox_app_overlap')
    return cfg,c,membership

def queue_run():
    from template_adapters395 import document, resolve_inputs
    from train_yolox667 import prepare,fit_prepared
    q.require(OUT is not None,'yolox_queue_out_unset')
    spec=q.load(OUT.parents[2]/'spec.json');refs=resolve_inputs(spec['template'],OUT)
    cfg,c,membership=validate_inputs(refs)
    qualification=document(refs['qualification'])
    q.require(qualification.get('trainerSHA256')==q.digest(q.MODULES/'train_yolox667.py'),'yolox_qualification_source_mismatch')
    q.require(qualification.get('deviceAdapterSHA256')==q.digest(q.MODULES/'yolox_device667.py'),'yolox_qualification_device_adapter_mismatch')
    passed=[r for r in qualification.get('backends',[]) if r.get('device')==cfg['device'] and r.get('passed') is True]
    q.require(len(passed)==1,'yolox_optimizer_not_qualified')
    q.require(spec['training']['epochs']==c.epochs,'yolox_epochs')
    import torch
    torch.set_num_threads(4)
    prepared=OUT/'run';receipt=prepare(checked(refs['membership']),prepared,c)
    seconds=max(1,int(spec['limits']['timeoutSeconds'])-300)
    result=fit_prepared(prepared,checked(refs['initialization']),c,seconds,device=cfg['device'])
    q.require(result['completedEpochs']==c.epochs,'yolox_incomplete_fit')
    history=[json.loads(line) for line in (prepared/'epochs.jsonl').read_text().splitlines()]
    q.require([r['epoch'] for r in history]==list(range(1,c.epochs+1)),'yolox_history_epochs')
    q.save(OUT/'history.json',[{'epoch':r['epoch'],'trainLoss':r['trainingLoss']} for r in history],replace=True)
    shutil.copyfile(prepared/'final-ema.pth',OUT/'final.pt')
    q.save(OUT/'fit.json',dict(version='yolox-fit-v1',epochs=c.epochs,seed=c.seed,
        counts=receipt['counts'],configuration=asdict(c),device=cfg['device'],
        initialization=refs['initialization'],membership=refs['membership'],qualification=refs['qualification'],
        modelAccepted=False,metricsStatus='provisional',selection='fixed-last-ema'),replace=True)
    return result
