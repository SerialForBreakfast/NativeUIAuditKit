"""Compile simple HCF descriptions into existing queue jobs. Never approve implicitly."""
import argparse
import json
from pathlib import Path

import research_queue as q
import research_execution_policy as policy
from experiment_templates import checked, pin

CATALOG_FIELDS={'task','outcomes','hypothesis','controlledComparison'}

CONTRACTS={
 'T108':({'configuration','initialization','membership','benchmark','qualification'},set(),'yolox_queue667.queue_run','training','training'),
 'T107':({'configuration','initialization','membership'},set(),'train_detector604.queue_run','training','training'),
 'T105':({'model','manifest'},set(),'role_detector567.score','artifact','diagnostic'),
 'T106':({'baseline','candidate'},set(),'role_detector567.compare','artifact','diagnostic'),
 'T104':({'source','candidate','model'},set(),'focus_discrimination565.anchors','artifact','diagnostic'),
 'T101':({'suite'},set(),'focus_discrimination565.prepare','artifact','diagnostic'),
 'T102':({'baseline','candidate','suite','retention'},set(),'focus_discrimination565.compare','artifact','diagnostic'),
 'T103':({'protocol','model'},set(),'focus_discrimination565.feature_probe','artifact','diagnostic'),
 'T99':({'plan','model'},set(),'proposal_correction564.proposals','artifact','diagnostic'),
 'T100':({'baseline','candidate'},set(),'proposal_correction564.compare','artifact','diagnostic'),
 'T98':({'source'},set(),'weight_surgery_queue.detector_initializations','artifact','diagnostic'),
 'T94':({'base','donor','preflight','completion','recipe'},set(),'weight_surgery_queue.produce','artifact','diagnostic'),
 'T95':({'model','suite'},set(),'weight_surgery_queue.score','artifact','diagnostic'),
 'T96':({'baseline','classifier','head'},set(),'weight_surgery_queue.compare','artifact','diagnostic'),
 'T97':({'plan'},set(),'weight_surgery_queue.prepare','artifact','diagnostic'),
 'T93':({'membership','original','suite'},set(),'training_anchors495.run','artifact','diagnostic'),
 'T91':({'membership','button','row','tab','tool'},{'arm'},'proposal_crop_training421.prepare','artifact','diagnostic'),
 'T92':({'admission'},set(),'proposal_crop_training421.qualify_labels','artifact','diagnostic'),
 'T89':({'configuration','initialization','membership'},set(),'detector_training419.run','training','training'),
 'T90':({'checkpoint'},set(),'detector_training419.checkpoint_review','artifact','diagnostic'),
 'T87':({'admission'},{'family'},'training_proposals419.run','artifact','diagnostic'),
 'T88':({'frames','model'},{'count','seed'},'training_proposals419.run','artifact','diagnostic'),
 'T86':({'checkpoints','trainingManifests'},{'mergeMode','recalibrateBn'},'fisher_model_soup418.run','artifact','diagnostic'),
 'T85':({'screenFeaturesManifest'},{'mode','containmentIoaThreshold'},'focus_graph_relation418.run','artifact','diagnostic'),
 'T84':({'poolManifest'},{'selectionStrategy','targetCount','uncertaintyWeight','seed'},'submodular_coreset_subset418.run','artifact','diagnostic'),
 'T83':({'cropsManifest'},{'interventionMode','haloOuterPx','bodyInnerInsetPx'},'context_counterfactual_crops418.run','artifact','diagnostic'),
 'T82':({'observationsPath','adversarialPath'},{'anchorPhrase','maxTailCost'},'prefix_ocr_route_matcher418.run','artifact','diagnostic'),
 'T81':({'configuration','initialization','membership','evalLabels'},{'projIouWeight','enableStripPooling','seed'},'strip_iou_detector418.run','training','training'),
 'T80':({'calibrationReports','evaluationReports'},{'alpha','temperature','oodEnergyThreshold'},'conformal_energy_abstention418.run','artifact','diagnostic'),
 'T79':({'configuration','initialization','membership','selectionGroups'},{'mode','droEta','droSizePenalty','seed'},'group_dro_pareto418.run','training','training'),
 'T78':({'configuration','initialization','membership','trainingMatches'},{'samplerMode','enableStnRefiner','stnLossWeight','seed'},'copula_proposal_stn418.run','training','training'),
 'T77':({'configuration','initialization','membership','anchorManifest'},{'subspaceEnergy','lpWarmupEpochs','seed'},'nullspace_focus_train418.run','training','training'),
 'T76':({'primaryPreds','secondaryPreds','groundTruth','renderedBodies'},{'minConfidence','iouMatchThreshold'},'confident_label_auditor418.run','artifact','diagnostic'),
 'T75':({'pairsManifest'},{'scrollPhaseThreshold','coneHalfAngleDeg'},'kinematic_transition418.run','artifact','diagnostic'),
 'T74':({'checkpoint','calibrationManifest'},{'compressionMode','marginTemperature','flipPenalty','maxBytes'},'distilled_coreml_compress418.run','artifact','diagnostic'),
 'T73':({'model','labels'},{'tileLayout','scaleGatePolicy','wbfIouThreshold','confidence'},'sahi_wbf_inference418.run','artifact','diagnostic'),
 'T72':({'failureReport'},{'twinFamily','pairCount','seed'},'counterfactual_synthesis418.run','artifact','diagnostic'),
 'T71':({'manifest'},{'kernelVariant','dipoleZMin','moatContrastMin'},'dipole_ring_proposals418.run','artifact','diagnostic'),
 'T70':({'configuration','initialization','membership'},{'encodingMode','stripHeight','perimeterWidth','seed'},'coord_ring_crop418.run','training','training'),
 'T69':({'configuration','initialization','membership','screenGroups'},{'supconWeight','listmleWeight','temperature','seed'},'set_contrastive_focus418.run','training','training'),
 'T68':({'configuration','initialization','membership','styleRefs'},{'beta','blendProb','seed'},'fda_transfer418.run','training','training'),
 'T67':({'configuration','initialization','membership','evalLabels'},{'nwdWeight','nwdConstant','smallAreaMax','seed'},'nwd_detector_train418.run','training','training'),
 'T66':({'highReport','highReceipt','lowReport','lowReceipt'},{'policy'},'proposal_tier_policy.run','artifact','diagnostic'),
 'T65':({'labels','baseline','candidate'},{'confidence'},'detector_scorecard_comparison.run','artifact','diagnostic'),
 'T64':({'bundle'},set(),'native_selection_comparison.run','artifact','diagnostic'),
 'T62':({'archive'},set(),'consumer_crop_comparison.prepare','artifact','diagnostic'),
 'T63':({'membership','model','tool'},{'backend'},'consumer_crop_comparison.score','artifact','diagnostic'),
 'T60':({'report','receipt'},{'policy'},'cached_focus_policy.run','artifact','diagnostic'),
 'T61':({'report','receipt'},set(),'proposal_geometry_audit.run','artifact','diagnostic'),
 'T59':({'capture'},set(),'capture_detector_inputs.run','artifact','diagnostic'),
 'T58':({'button','row','tab'},set(),'detector_focus_pilot.report','artifact','diagnostic'),
 'T57':({'capture','scorecard','ringProposals','mapping','baseline','candidate','baselineSelection','candidateSelection','tool'},set(),'detector_focus_pilot.run','artifact','diagnostic'),
 'T55':({'configuration'},set(),'detector_native_inputs.run','artifact','diagnostic'),
 'T56':({'labels','model'},{'engine','confidence','imageSize','slice'},'detector_native_inference.run','artifact','diagnostic'),
 'T54':({'configuration','artwork','native'},set(),'native_control_membership.run','artifact','diagnostic'),
 'T53':({'configuration','decision'},set(),'native_control_admission.run','artifact','diagnostic'),
 'T42':({'bundle'},{'slice','classes','groups','matching'},'detector_case_match411.run','artifact','diagnostic'),
 'T50':({'labels','baseline','tool'},{'proposals','slice'},'vision_proposals415.run','artifact','diagnostic'),
 'T51':({'bundle','tool'},{'arm','elementType'},'swift_fallback416.run','artifact','diagnostic'),
 'T52':({'bundle','model','tool'},set(),'ring_pixels420.run','artifact','diagnostic'),
 'T43':({'labels','baseline','model'},{'engine','confidence','imageSize','slice'},'detector_inference412.run','artifact','diagnostic'),
 'T44':({'manifests','quotas'},{'quotaSet','eligibility','dimensions'},'quota_comparison413.run','artifact','diagnostic'),
 'T46':({'recipe','generator'},{'target','timeoutSeconds'},'ios_native_capture_t46.run','artifact','diagnostic'),
 'T47':({'pairs','model'},{'direction','thresholds'},'temporal_pairs414.run','artifact','diagnostic'),
 'T49':({'configuration','initialization','membership','admission','pairs','prior'},{'arm','seed'},'transition_training415.training','training','training'),
 'T41':({'bundle','model','tool'},{'source','intervention'},'box_intervention410.run','artifact','diagnostic'),
 'T48':({'bundle','model','tool'},{'source','representation'},'representation_t48.run','artifact','diagnostic'),
 'T40':({'bundle'},set(),'cached_selection405.run','artifact','diagnostic'),
 'T37':({'capture','proposals','geometry','mapping','model','tool'},set(),'native_selection404.run','artifact','diagnostic'),
 'T39':({'qualification'},set(),'checkpoint_negative404.run','artifact','diagnostic'),
 'T38':({'configuration','initialization','membership'},set(),'checkpoint404.qualify','training','training'),
 'T01':({'catalog'},set(),'template_adapters395.run','artifact','diagnostic'),
 'T02':({'catalog','policy'},set(),'template_adapters395.run','artifact','diagnostic'),
 'T03':({'recipe'},set(),'template_bridge395.capture','capture','capture'),
 'T04':(set(),set(),'hcf_study371.admit','aggregation','diagnostic'),
 'T05':({'configuration'},set(),'hcf_study371.prepare_crops','aggregation','diagnostic'),
 'T06':({'configuration','initialization','membership'},set(),'hcf_factor_train376.train','training','training'),
 'T07':({'manifest','model','prepared','tensors'},{'batchSize'},'template_bridge395.score','evaluation','diagnostic'),
 'T08':({'predictions'},set(),'template_bridge395.report','artifact','diagnostic'),
 'T09':({'review','checkpoint'},{'method'},'template_adapters395.run','artifact','diagnostic'),
 'T10':({'candidate','environment'},{'experimentalID','precision'},'template_adapters395.run','artifact','export'),
 'T11':({'export','membership'},set(),'template_adapters395.run','artifact','diagnostic'),
 'T12':({'export','membership','parity'},{'repetitions'},'template_adapters395.run','artifact','diagnostic'),
 'T13':({'export','parity','runtime','license'},set(),'template_adapters395.run','artifact','diagnostic'),
 'T14':({'bundle','receipt','expected'},set(),'template_adapters395.run','artifact','diagnostic'),
 'T15':({'baseline','candidate'},{'comparison'},'template_analysis397.run','artifact','diagnostic'),
 'T16':({'qualification'},{'suite'},'template_analysis397.run','artifact','diagnostic'),
 'T17':({'catalog'},{'repetitions','maxFrames'},'template_analysis397.run','artifact','diagnostic'),
 'T18':({'catalog','retained','rules','model','tool'},set(),'template_analysis397.run','evaluation','diagnostic'),
 'T19':({'export','membership'},{'sourceRevision'},'template_analysis397.run','artifact','diagnostic'),
 'T20':({'catalog','retained','rules','selection'},set(),'template_analysis397.run','artifact','diagnostic'),
 'T21':({'catalog','retained','rules','model','tool'},{'scale'},'template_analysis397.run','evaluation','diagnostic'),
 'T22':({'export','membership'},{'sourceRevision'},'template_analysis397.run','artifact','diagnostic'),
 'T23':({'receipt','expected'},set(),'template_analysis397.run','artifact','diagnostic'),
 'T24':({'catalog','retained','rules','selection'},{'scale'},'template_analysis397.run','artifact','diagnostic'),
 'T25':({'catalog','retained','membership','sourceManifest','kernel','geometry','errors','driver'},set(),'outer_ring398.run','artifact','diagnostic'),
 'T26':({'catalog','retained','proposals','selection'},{'mode'},'geometry399.run','artifact','diagnostic'),
 'T27':({'kernel'},set(),'geometry399.run','artifact','diagnostic'),
 'T28':({'export','membership','parity','bundle','tool'},{'sourceRevision'},'geometry399.run','artifact','diagnostic'),
 'T29':({'proposals','geometry'},set(),'ring_body399.run','artifact','diagnostic'),
 'T30':({'primary','fallback'},{'enabled'},'fallback400.run','artifact','diagnostic'),
 'T31':({'proposals','geometry','partition'},set(),'fixed_insets401.run','artifact','diagnostic'),
 'T32':({'baseline','candidate','partition'},set(),'fixed_insets401.run','artifact','diagnostic'),
 'T33':({'evaluation'},{'className'},'coverage_reports402.run','artifact','diagnostic'),
 'T34':({'capture','mapping','kernel'},set(),'coverage_reports402.run','artifact','diagnostic'),
 'T36':({'capture'},set(),'profile_pixels402.run','artifact','diagnostic'),
}

NOVEL418_MODULES = {f'T{n}': CONTRACTS[f'T{n}'][2].split('.')[0] for n in range(67, 87)}


def validate_novel418_parameters(template_id, values):
    if template_id in NOVEL418_MODULES:
        mod = __import__(NOVEL418_MODULES[template_id])
        mod.parameters(values)


def build(doc):
    required={'version','id','owner','template','question','decision','inputs','parameters','dependencies'}
    # BACKLOG410: optional catalog identity and decision text. Absent fields keep the original spec bytes.
    q.require(set(doc)<=required|{'capture','training','conditions','continueIndependentOnFailure'}|CATALOG_FIELDS and required<=set(doc),'description_fields')
    if 'task' in doc:q.require(isinstance(doc['task'],str) and q.ID.fullmatch(doc['task']),'description_task')
    if 'outcomes' in doc:
        q.require(isinstance(doc['outcomes'],dict) and {'supported','contradicted'}<=set(doc['outcomes'])
                  <={'supported','contradicted','inconclusive'} and
                  all(isinstance(v,str) and len(v.strip())>=12 for v in doc['outcomes'].values()),'description_outcomes')
    for key in ('hypothesis','controlledComparison'):
        if key in doc:q.require(isinstance(doc[key],str) and len(doc[key].strip())>=12,'description_'+key)
    q.require(doc['version']=='hcf-template-description-v1','description_version')
    q.require(doc['template'] in CONTRACTS,'template_unknown')
    inputs,parameters,step,kind,authority=CONTRACTS[doc['template']]
    optional={'T03':{'staging'},'T10':{'sourceReport','sourcePackage'},'T18':{'membership'},'T21':{'membership'},'T41':{'candidate'},'T47':{'prior','rule'},'T56':{'baseline'},'T96':{'bias','donor-base-bn'},'T107':{'resume','resumeBest','resumeHistory'}}.get(doc['template'],set())
    q.require(inputs<=set(doc['inputs']) and set(doc['inputs'])<=inputs|optional,'template_inputs')
    # T47 `scorer` is optional so that registered T47 specifications keep their identity.
    # B405-125/B405-119: T20 `taxonomy` and T25 `kernelSettings` are optional for the same reason.
    q.require(set(doc['parameters'])-{'T10':{'maximumPackageBytes'},'T47':{'scorer'},'T20':{'taxonomy'},'T25':{'kernelSettings'},'T103':{'cropPolicy'}}.get(doc['template'],set())==parameters,'template_parameters')
    validate_novel418_parameters(doc['template'], doc['parameters'])
    if doc['template']=='T103':
        q.require(doc['parameters'].get('cropPolicy','stretch') in ('stretch','aspect-fit'),'training_crop_policy')
    if doc['template']=='T41':
        from box_intervention410 import parameters as intervention
        intervention(doc['parameters'])
    if doc['template']=='T48':
        from representation_t48 import parameters as representation
        representation(doc['parameters'])
    if doc['template']=='T42':
        from detector_case_match411 import parameters as case
        case(doc['parameters'])
    if doc['template']=='T50':
        from vision_proposals415 import parameters as proposals
        proposals(doc['parameters'])
    if doc['template'] in ('T43','T56'):
        from detector_inference412 import parameters as inference
        inference(doc['parameters'])
    if doc['template']=='T56' and 'path' in doc['inputs']['labels']:
        from detector_native_inference import validate as native_labels
        native_labels(q.load(checked(doc['inputs']['labels'])))
    if doc['template']=='T49':
        from transition_training415 import parameters as transition
        transition(doc['parameters'])
    if doc['template']=='T47':
        from temporal_pairs414 import parameters as temporal
        temporal(doc['parameters'])
    if doc['template']=='T44':
        from quota_comparison413 import parameters as quota
        quota(doc['parameters'])
    if doc['template']=='T46':
        from ios_native_capture_t46 import parameters as native
        native(doc['parameters'])
    if doc['template']=='T51':
        from swift_fallback416 import parameters as fallback
        fallback(doc['parameters'])
    if doc['template']=='T25' and 'kernelSettings' in doc['parameters']:
        from outer_ring398 import KERNEL_SETTINGS
        q.require(doc['parameters']['kernelSettings'] in KERNEL_SETTINGS,'kernel_settings')
    if doc['template']=='T20' and 'taxonomy' in doc['parameters']:
        from template_analysis397 import TAXONOMY
        q.require(doc['parameters']['taxonomy']==TAXONOMY,'taxonomy_unknown')
    for ref in doc['inputs'].values():
        if set(ref)=={'job','output'}:
            q.check_name(ref['output'])
            q.require(any(d['job']==ref['job'] and ref['output'] in d['outputs'] for d in doc['dependencies']),
                      'input_dependency_not_declared')
            q.require(doc['template'] not in ('T03','T05','T06','T07'),'binding_requires_pinned_inputs')
        else:checked(ref)
    if doc['template']=='T10':
        compressed=doc['parameters']['precision'] in ('int8weights','palette6weights','int8largestweights')
        retained=doc['parameters']['precision']=='fp16' and 'sourcePackage' in doc['inputs']
        q.require(('sourceReport' in doc['inputs'])==(compressed or retained) and
                  ('sourcePackage' in doc['inputs'])==(compressed or retained),'compression_inputs')
        if 'maximumPackageBytes' in doc['parameters']:
            limit=doc['parameters']['maximumPackageBytes']
            q.require(doc['parameters']['precision'] in ('fp16','fp32') and type(limit) is int and 0<limit<=50_000_000,'export_size_limit')
    q.require(('capture' in doc)==(authority=='capture'),'capture_contract')
    q.require(('training' in doc)==(authority=='training'),'training_contract')
    if authority=='capture':
        q.require(doc['capture']['plan']==doc['inputs']['recipe'],'capture_recipe_binding')
    if authority=='training':
        # TRAIN666 applies at compilation. Historical specs and their retries stay valid.
        if doc['template'] in ('T89', 'T107', 'T108'):
            prediction = doc['training'].get('expectedScoreboardChange')
            q.require(isinstance(prediction, str) and bool(prediction.strip()),
                      'training_expected_scoreboard_change')
        q.require(doc['training']['initialization']==doc['inputs']['initialization'],'training_initialization_binding')
        q.require(doc['inputs']['membership'] in doc['training']['membership'],'training_membership_binding')
        # T49 keeps the frozen 10-epoch FOCUS366 recipe. T107 allows 1-300 epochs (RESET604 100-epoch default). Other training templates use 30 epochs.
        if doc['template'] in ('T107','T108'):
            q.require(isinstance(doc['training']['epochs'],int) and 1<=doc['training']['epochs']<=300 and doc['training']['resume']=='restart','training_variant')
        else:
            q.require(doc['training']['epochs']==(10 if doc['template']=='T49' else 30) and doc['training']['resume']=='restart','training_variant')
        config=q.load(checked(doc['inputs']['configuration']))
        q.require(config['initialization']==doc['inputs']['initialization'],'training_configuration_binding')
        if doc['template']=='T107':
            # TRAIN666 H2 arm C: chained chunks of 1 fit. A resumed chunk takes all 3 outputs of the previous chunk.
            chunked={'resume','resumeBest','resumeHistory'}&set(doc['inputs'])
            q.require(chunked in (set(),{'resume','resumeBest','resumeHistory'}),'training_chunk_inputs')
            q.require(('startEpoch' in config)==bool(chunked),'training_chunk_start')
            epochs=doc['training']['epochs']
            q.require(config.get('epochs',100)==epochs,'training_chunk_epochs')
            stop,start=config.get('stopEpoch'),config.get('startEpoch',1)
            q.require(stop is None or type(stop) is int and type(start) is int and 1<=start<=stop<epochs,'training_chunk_stop')
            q.require(type(start) is int and 1<=start<=epochs,'training_chunk_start')
    if doc['template']=='T108':
        from yolox_queue667 import validate_inputs
        _, recipe, _ = validate_inputs(doc['inputs'])
        q.require(doc['training']['epochs']==recipe.epochs,'yolox_training_epochs')
    module=step.split('.')[0]
    # The immutable spec records compiler provenance. Only execution sources are runtime inputs.
    sources=[pin(q.MODULES/(module+'.py'))]
    if doc['template']=='T10':
        sources.extend(pin(q.MODULES/name) for name in
            ('export_focus_ring_coreml.py','compress_focus_ring_coreml.py','focus_ring_backbone.py','focus_ring_baseline.py'))
    if doc['template'] in ('T11','T12'):
        sources += [pin(q.ROOT/'.build/standard392-swift/arm64-apple-macosx/debug/FocusRingTool'),
                    pin(q.ROOT/'Tools/FocusRingTool/main.swift')]
    stage=[]
    if 'configuration' in doc['inputs']:stage=[dict(to='config.json',**{'from':doc['inputs']['configuration']})]
    pinned=[r for r in doc['inputs'].values() if 'path' in r]
    if doc['template'] == 'T108':
        sources.extend(pin(q.MODULES/name) for name in ('train_yolox667.py','yolox_device667.py','detector_training419.py','detector_native_inputs.py','roles559.py'))
        sources.extend(pin(path) for path in sorted((q.ROOT/'third_party/YOLOX/yolox').rglob('*.py')))
    if doc['template'] == 'T107':
        sources.extend(pin(q.MODULES/name) for name in ('detector_training419.py', 'detector_native_inputs.py', 'roles559.py'))
    if doc['template'] == 'T89':
        sources.append(pin(q.MODULES/'train_yolo.py'))
        if config.get('verifyInitialization'):sources.append(pin(q.MODULES/'detector_initializer567.py'))
    if doc['template'] == 'T89' and 'teacherPreservation' in config:
        from detector_preservation551 import validate
        validate(config['teacherPreservation'], q.load(checked(doc['inputs']['membership'])))
        pinned += [config['teacherPreservation'][key] for key in ('model', 'anchors')]
        sources.append(pin(q.MODULES/'detector_preservation551.py'))
        if 'geometryWeight' in config['teacherPreservation']:
            sources.append(pin(q.MODULES/'detector_geometry570.py'))
    if doc['template'] == 'T06' and 'teacherPreservation' in config:
        from teacher_preservation495 import validate_config as teacher_config, validate_anchors
        teacher = teacher_config(config['teacherPreservation'])
        for key in ('model', 'anchors'):
            checked(teacher[key])
            pinned.append(teacher[key])
        validate_anchors(q.load(checked(doc['inputs']['membership']))['rows'],
                         q.load(checked(teacher['anchors']))['rows'])
    if doc['template']=='T63':
        q.require(doc['parameters']['backend'] in ('pytorch','vision'),'consumer_backend')
        if 'path' in doc['inputs']['membership']:
            data=q.load(checked(doc['inputs']['membership']))
            if data.get('version')=='consumer-sdk-crops-v1':
                q.require(doc['parameters']['backend']=='pytorch','consumer_sdk_backend')
                from consumer_crop_comparison import sdk_input_pins
                pinned+=sdk_input_pins(data,doc['inputs']['tool'])
                sources.extend(pin(q.MODULES/name) for name in ('sdk_episode_labels530.py','sdk_episode529.py','sdk_packet502.py',
                    'focus_runtime.py','train_focus_ring_detector.py','focus_ring_backbone.py'))
    reads=list(dict.fromkeys(r['path'] for r in pinned))
    evidence=dict(reads=reads,artifactReceipt='artifact-receipt.json')
    if kind=='aggregation':evidence=dict(reads=reads,citations='sources.json')
    if kind=='capture':evidence=dict(reads=reads,captureReceipt='capture-evidence.json')
    if kind=='training':
        evidence=dict(reads=reads,weights='final.pt',history='history.json',trainingReport='fit.json')
    if kind=='evaluation':
        reference=doc['inputs']['rules' if doc['template'] in ('T18','T21') else 'manifest']
        if 'job' in reference:
            q.require('membership' in doc['inputs'],'dependency_membership_required')
            membership=q.load(checked(doc['inputs']['membership']))
        else: membership=q.load(checked(reference))
        evidence=dict(reads=reads,model=doc['inputs']['model']['path'],
            predictions='proposal-selection.json' if doc['template'] in ('T18','T21') else 'predictions.json',membershipCount=len(membership['rows']))
    # Legacy native operations retain their adapters. The bridge adds receipts only.
    if doc['template'] in ('T04','T05','T06'):
        step='template_bridge395.native';module='template_bridge395'
        sources.append(pin(q.MODULES/(module+'.py')))
    spec=dict(version='research-spec-v2',id=doc['id'],task=doc.get('task','TEMPLATE395'),owner=doc['owner'],kind='screen',
        authority=authority,jobKind=kind,question=doc['question'],hypothesis=doc.get('hypothesis',doc['question']),
        controlledComparison=doc.get('controlledComparison',
            'Use fixed inputs and existing implementations. Keep data roles and Standard models unchanged.'),
        decisionRule=doc['decision'],nextActionByOutcome=doc.get('outcomes',dict(supported='Review the verified output before preparing a dependent job.',
            contradicted='Preserve the failure and repair its exact requirement before an explicit successor.')),
        inputs=list({p['path']:p for p in sources+pinned}.values()),
        dependencies=doc['dependencies'],stage=stage,evidence=evidence,
        adapter=dict(type='python-callable',steps=[step],outputAttributes=[module+'.OUT']),
        limits=dict(timeoutSeconds=policy.TRAINING_SECONDS if authority=='training' else 1800 if authority=='export' else 800,
                    maxOutputBytes=2<<30 if authority in ('training','export') else 100_000_000,maxAttempts=1),
        template=dict(id=doc['template'],version=1,inputs=doc['inputs'],parameters=doc['parameters'],
                      compiler=pin(Path(__file__))))
    for name in ('capture','training','conditions','continueIndependentOnFailure'):
        if name in doc:spec[name]=doc[name]
    q.validate(spec)
    return spec


def register(doc,queue=q.QUEUE):
    spec=build(doc)
    queue=q.local_path(q.ROOT,q.relative(Path(queue).absolute()));queue.mkdir(parents=True,exist_ok=True)
    with q.host_lock(queue/'template-registration.lock'):
        folder=queue/'template-registrations'/doc['id'];folder.mkdir(parents=True,exist_ok=True)
        path=folder/'spec.json'
        if path.exists():q.require(q.load(path)==spec,'immutable_registration_conflict')
        else:q.save(path,spec)
        state=q.submit(path,queue)
    return dict(id=spec['id'],state=state,approved=False,executionStarted=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['catalog','preview','register'])
    parser.add_argument('description',type=Path,nargs='?')
    parser.add_argument('--queue',type=Path,default=q.QUEUE)
    args=parser.parse_args()
    if args.action=='catalog':
        print(json.dumps([dict(id=ident,version=1,requiredInputs=sorted(value[0]),
            requiredParameters=sorted(value[1]),jobKind=value[3],authority=value[4],
            qualification='See TEMPLATE395 results. A callable adapter does not establish native or model qualification.')
            for ident,value in CONTRACTS.items()],indent=2))
    else:
        if args.description is None:parser.error('description is required')
        doc=q.load(args.description)
        print(json.dumps(build(doc) if args.action=='preview' else register(doc,args.queue),indent=2))
