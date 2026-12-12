"""Authored synthetic High Contrast Focus frames with matched hard negatives.

Output feeds NUIAK Focus/HCF experiments through annotation schema v1.3. Frames are
development material only; see ``Research/schemas/synth-hcf-cue-v1.md``.
"""
from .generator import GENERATOR_VERSION, PRESETS, VARIANTS, GenerationConfig, generate
from .scenes import FAMILIES, POSITIONS, SceneSpec, build_scene
from .validate import ValidationReport, validate_run

__all__ = ["GENERATOR_VERSION", "PRESETS", "VARIANTS", "GenerationConfig", "generate", "FAMILIES", "POSITIONS",
           "SceneSpec", "build_scene", "ValidationReport", "validate_run"]
