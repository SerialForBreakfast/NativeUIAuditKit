"""Offline adapter/compiler contracts; no optimizer updates or queue admission."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import research_queue as q
import yolox_queue667 as adapter
import hcf_templates395 as compiler
from experiment_templates import pin
from train_yolox667 import Configuration,CLASSES
from dataclasses import asdict
class RunnerContracts(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(dir=q.ROOT/'reports/work/LICENSE667/runner-preparation')
  self.folder=Path(self.temp.name)
  self.init=pin(q.ROOT/'NativeUITrainer/yolox/yolox_nano.pth')
  self.config={**asdict(Configuration()),'initialization':self.init,'device':'cpu'}
  self.refs={}
  for k,v in {'configuration':self.config,'qualification':{'backends':[{'device':'cpu','passed':True}],'trainerSHA256':q.digest(q.MODULES/'train_yolox667.py'),'deviceAdapterSHA256':q.digest(q.MODULES/'yolox_device667.py')}}.items():
   p=self.folder/(k+'.json');p.write_text(json.dumps(v));self.refs[k]=pin(p)
  self.refs.update(initialization=self.init,membership=pin(q.ROOT/'reports/work/TRAIN666/membership/d2-v1/membership.json'),benchmark=pin(q.ROOT/'reports/work/TRAIN666/h1-scoring-31layouts/manifest-31layouts.json'))
 def tearDown(self):self.temp.cleanup()
 def description(self,seed=371):
  return dict(version='hcf-template-description-v1',id='yolox-offline-'+str(seed),owner='Maximum-mini-NUIAK',template='T108',question='Does the independent detector preserve benchmark accuracy?',decision='Keep results provisional and compare both paired seeds.',inputs=self.refs,parameters={},dependencies=[],training=dict(experimentLogRunId='YOLOX-OFFLINE',membership=[self.refs['membership']],initialization=self.init,epochs=100,storageBudgetBytes=8<<30,acceptanceEvidence='Use the unchanged 31-layout benchmark after export.',resume='restart',expectedScoreboardChange='H2 arm X is within three points of arm B recall at both seeds.'))
 def test_compiles_both_seeds_and_epoch_dispatch(self):
  for seed in [371,372]:
   self.config['seed']=seed;p=self.folder/'configuration.json';p.write_text(json.dumps(self.config));self.refs['configuration']=pin(p)
   s=compiler.build(self.description(seed));self.assertEqual(s['adapter']['steps'],['yolox_queue667.queue_run']);q.check_execution_epochs(s)
   self.assertTrue(any(v['path']=='scripts/train_yolox667.py' for v in s['inputs']))
   s['adapter']['steps']=['train_detector604.queue_run']
   with self.assertRaises(ValueError):q.check_execution_epochs(s)
 def test_config_and_membership_fail_closed(self):
  bad=dict(self.config,device='cuda')
  with self.assertRaises(ValueError):adapter.configuration(bad)
  bad=dict(self.config,seed=42)
  with self.assertRaises(ValueError):adapter.configuration(bad)
  altered=json.loads((q.ROOT/self.refs['membership']['path']).read_text());altered['names']=list(reversed(CLASSES));p=self.folder/'bad.json';p.write_text(json.dumps(altered));refs=dict(self.refs,membership=pin(p))
  with self.assertRaises(ValueError):adapter.validate_inputs(refs)
 def test_adapter_outputs_and_timer_binding(self):
  out=self.folder/'job/attempts/0001/out';out.mkdir(parents=True);spec=compiler.build(self.description());spec['limits']['timeoutSeconds']=86400
  (out.parents[2]/'spec.json').write_text(json.dumps(spec))
  def fake_prepare(mem,dest,c):dest.mkdir();return {'counts':{'train':5728,'calibration':435}}
  def fake_fit(dest,weights,c,seconds,device):
   self.assertEqual(seconds,86100);self.assertEqual(device,'cpu')
   (dest/'epochs.jsonl').write_text('\n'.join(json.dumps({'epoch':i,'trainingLoss':1.}) for i in range(1,101)))
   (dest/'final-ema.pth').write_bytes(b'offline-wiring-fixture-not-a-model')
   return {'completedEpochs':100}
  with patch.object(adapter,'OUT',out),patch('train_yolox667.prepare',side_effect=fake_prepare),patch('train_yolox667.fit_prepared',side_effect=fake_fit):adapter.queue_run()
  self.assertEqual(len(json.loads((out/'history.json').read_text())),100)
  self.assertFalse(json.loads((out/'fit.json').read_text())['modelAccepted'])
  from research_trust import check_training_report
  self.assertIsNone(check_training_report(out,spec['evidence'],100))
 def test_missing_qualification_refuses_before_prepare(self):
  p=self.folder/'qualification.json';p.write_text(json.dumps({'backends':[],'trainerSHA256':q.digest(q.MODULES/'train_yolox667.py'),'deviceAdapterSHA256':q.digest(q.MODULES/'yolox_device667.py')}));self.refs['qualification']=pin(p)
  out=self.folder/'job/attempts/0001/out';out.mkdir(parents=True);(out.parents[2]/'spec.json').write_text(json.dumps(compiler.build(self.description())))
  with patch.object(adapter,'OUT',out),patch('train_yolox667.prepare') as prep:
   with self.assertRaises(ValueError):adapter.queue_run()
   prep.assert_not_called()
if __name__=='__main__':unittest.main()
