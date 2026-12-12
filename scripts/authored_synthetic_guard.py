"""Refuse authored synthetic annotations at dataset export.

Schema v1.3 forbids extra fields, so an annotation file cannot carry an eligibility
flag. Authored generators instead write a reserved ``generatorProfile.templateFamily``
prefix, and every training export calls ``is_never_trainable`` before admitting a frame.
"""
from __future__ import annotations

NEVER_TRAINABLE_TEMPLATE_FAMILY_PREFIXES = ("synth-hcf.",)
NEVER_TRAINABLE_GENERATOR_VERSION_PREFIXES = ("synth-hcf-generator-",)


def is_never_trainable(annotation: dict) -> bool:
    profile = annotation.get("generatorProfile") or {}
    family = profile.get("templateFamily") or ""
    version = profile.get("generatorVersion") or ""
    return (family.startswith(NEVER_TRAINABLE_TEMPLATE_FAMILY_PREFIXES)
            or version.startswith(NEVER_TRAINABLE_GENERATOR_VERSION_PREFIXES))
