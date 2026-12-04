"""LICENSE667 isolated YOLOX exporter. No Ultralytics imports or model code.
Uses pinned upstream YOLOX and Apple's coremltools. COCO export is conversion
qualification only, not a trained NUIAK ten-role detector.
"""
import argparse
import hashlib
import json
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'third_party/YOLOX'))
import torch
import numpy as np
import coremltools as ct
from yolox.exp import get_exp
from yolox.data.datasets.coco_classes import COCO_CLASSES

class Decoded(torch.nn.Module):
    def __init__(self, model):
        super().__init__(); self.model = model
    def forward(self, image):
        y = self.model(image)[0]
        # YOLOX eval already decodes pixel center/width/height. Multiply
        # objectness by conditional class probability before class-aware NMS.
        return y[:, 5:] * y[:, 4:5], y[:, :4] / 640.0

def load_model(variant, weights, num_classes=80):
    experiment = get_exp(None, 'yolox-' + variant)
    experiment.num_classes = num_classes
    model = experiment.get_model().eval()
    model.load_state_dict(torch.load(weights, map_location='cpu', weights_only=True)['model'], strict=True)
    return Decoded(model).eval()

def make_nms_materializer(num_classes):
    """Materialize FP32 outputs before native NMS under automatic compute.

    A direct MLProgram-to-NMS boundary dropped all ten-role detections on
    the qualified macOS ALL backend. Identity layers preserve numeric values
    while providing an explicit network output boundary. See LICENSE667.
    """
    from coremltools.models.neural_network import NeuralNetworkBuilder
    pairs = [("rawConfidence", "materializedConfidence", num_classes),
             ("rawCoordinates", "materializedCoordinates", 4)]
    builder = NeuralNetworkBuilder(
        [(a, ct.models.datatypes.Array(8400, width)) for a, b, width in pairs],
        [(b, ct.models.datatypes.Array(8400, width)) for a, b, width in pairs],
        disable_rank5_shape_mapping=True)
    for a, b, width in pairs:
        builder.add_activation(b, "LINEAR", a, b, params=[1.0, 0.0])
    for feature in list(builder.spec.description.input) + list(builder.spec.description.output):
        feature.type.multiArrayType.dataType = ct.proto.FeatureTypes_pb2.ArrayFeatureType.FLOAT32
    return ct.models.MLModel(builder.spec, compute_units=ct.ComputeUnit.ALL)

def export(variant, weights, destination, representation="neuralnetwork", fuse=False, classes=None):
    classes = list(COCO_CLASSES) if classes is None else list(classes)
    if not classes or len(classes) != len(set(classes)):
        raise ValueError("Class names must be nonempty and unique")
    program = representation.startswith("mlprogram")
    source_commit = subprocess.check_output(['git', '-C', str(ROOT / 'third_party/YOLOX'), 'rev-parse', 'HEAD'], text=True).strip()
    if source_commit != '6ddff4824372906469a7fae2dc3206c7aa4bbaee':
        raise ValueError('YOLOX source revision differs from the qualified acquisition')
    destination = Path(destination); destination.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(4)
    wrapper = load_model(variant, weights, len(classes))
    if fuse:
        from yolox.utils.model_utils import fuse_model
        wrapper.model = fuse_model(wrapper.model)
    example = torch.full((1, 3, 640, 640), 114.0)
    with torch.inference_mode():
        traced = torch.jit.trace(wrapper, example)
    raw = ct.convert(traced, convert_to='mlprogram' if program else 'neuralnetwork',
        **({'compute_precision': ct.precision.FLOAT16 if representation.endswith('fp16') else ct.precision.FLOAT32} if program else {}),
        inputs=[ct.ImageType(name='image', shape=example.shape, color_layout=ct.colorlayout.BGR, scale=1.0)],
        outputs=[ct.TensorType(name='rawConfidence', dtype=np.float32), ct.TensorType(name='rawCoordinates', dtype=np.float32)],
        minimum_deployment_target=ct.target.iOS15 if program else ct.target.iOS14)
    spec = raw.get_spec()
    for output, shape in zip(spec.description.output, [(8400, len(classes)), (8400, 4)]):
        del output.type.multiArrayType.shape[:]; output.type.multiArrayType.shape.extend(shape)
    raw = ct.models.MLModel(spec, weights_dir=raw.weights_dir if program else None, compute_units=ct.ComputeUnit.CPU_ONLY)
    raw.save(str(destination / ('raw.mlpackage' if program else 'raw.mlmodel')))
    nms = ct.proto.Model_pb2.Model(); nms.specificationVersion = spec.specificationVersion
    for output in spec.description.output: nms.description.input.add().CopyFrom(output)
    for source, name, columns in [('rawConfidence', 'confidence', len(classes)), ('rawCoordinates', 'coordinates', 4)]:
        feature = nms.description.output.add(); feature.name = name
        feature.type.multiArrayType.dataType = ct.proto.FeatureTypes_pb2.ArrayFeatureType.FLOAT32
        for lower, upper in [(0, -1), (columns, columns)]:
            size = feature.type.multiArrayType.shapeRange.sizeRanges.add();size.lowerBound=lower;size.upperBound=upper
    for name in ['iouThreshold', 'confidenceThreshold']:
        feature=nms.description.input.add();feature.name=name;feature.type.doubleType.SetInParent()
    n = nms.nonMaximumSuppression
    n.confidenceInputFeatureName='rawConfidence';n.coordinatesInputFeatureName='rawCoordinates'
    n.confidenceOutputFeatureName='confidence';n.coordinatesOutputFeatureName='coordinates'
    n.iouThresholdInputFeatureName='iouThreshold';n.confidenceThresholdInputFeatureName='confidenceThreshold'
    n.iouThreshold=.3;n.confidenceThreshold=.25;n.pickTop.perClass=True
    n.stringClassLabels.vector.extend(classes)
    pipeline=ct.models.pipeline.Pipeline(input_features=[('image',ct.models.datatypes.Array(3,640,640)),('iouThreshold',ct.models.datatypes.Double()),('confidenceThreshold',ct.models.datatypes.Double())],output_features=['confidence','coordinates'])
    pipeline.add_model(spec);pipeline.add_model(nms)
    pipeline.spec.specificationVersion=spec.specificationVersion
    pipeline.spec.description.input[0].CopyFrom(spec.description.input[0])
    for i,output in enumerate(nms.description.output):pipeline.spec.description.output[i].CopyFrom(output)
    pipeline.spec.description.metadata.userDefined['names']=json.dumps(dict(enumerate(classes)))
    pipeline.spec.description.metadata.userDefined['qualification']='Conversion diagnostic; no model accuracy qualification'
    if program:
        bridge = make_nms_materializer(len(classes))
        for feature in nms.description.input:
            if feature.name in ("rawConfidence", "rawCoordinates"):
                feature.name = feature.name.replace("raw", "materialized", 1)
        n.confidenceInputFeatureName = "materializedConfidence"
        n.coordinatesInputFeatureName = "materializedCoordinates"
        model = ct.utils.make_pipeline(raw, bridge,
            ct.models.MLModel(nms, compute_units=ct.ComputeUnit.ALL),
            compute_units=ct.ComputeUnit.ALL)
    else:
        model = ct.models.MLModel(pipeline.spec, compute_units=ct.ComputeUnit.ALL)
    model.user_defined_metadata['names'] = json.dumps(dict(enumerate(classes)))
    model.user_defined_metadata['qualification'] = 'Conversion diagnostic; no model accuracy qualification'
    # MLModel can warn instead of raising on compilation failure. Force native
    # prediction before claiming an export succeeded.
    from PIL import Image
    check = model.predict({'image': Image.new('RGB', (640,640), (114,114,114)), 'confidenceThreshold': .25, 'iouThreshold': .3})
    if check['confidence'].shape[1] != len(classes) or check['coordinates'].shape[1] != 4:
        raise ValueError('Export output contract mismatch')
    model.save(str(destination/('detector.mlpackage' if program else 'detector.mlmodel')))
    (destination/'export.json').write_text(json.dumps(dict(variant=variant,weights=str(weights),weightsSHA256=hashlib.sha256(Path(weights).read_bytes()).hexdigest(),classes=classes,inputSize=640,preprocessing='RGB PIL input -> Core ML BGR 0..255; caller performs centered gray-114 letterbox',precision=representation,fused=fuse,nmsMaterializer=program,qualificationComputeUnits='ALL',provisional=True),indent=2)+'\n')
    return model

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--variant',choices=['nano','tiny'],required=True);p.add_argument('--weights',required=True);p.add_argument('--out',required=True);p.add_argument('--representation',choices=['neuralnetwork','mlprogram-fp16','mlprogram-fp32'],default='neuralnetwork');p.add_argument('--fuse',action='store_true');a=p.parse_args()
    export(a.variant,a.weights,a.out,a.representation,a.fuse)
