"""Generate or validate authored synthetic HCF frames with matched hard negatives.

  PYTHONPATH=scripts python3 scripts/synth_hcf_generate.py generate --preset pilot --out dataset/synth-hcf/pilot
  PYTHONPATH=scripts python3 scripts/synth_hcf_generate.py validate dataset/synth-hcf/pilot

Output is development material only (Research/schemas/synth-hcf-cue-v1.md).
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path

from synth_hcf import PRESETS, VARIANTS, GenerationConfig, generate, validate_run
from synth_hcf.scenes import FAMILIES, POSITIONS, THEMES


def _csv(kind):
    return lambda text: tuple(kind(part) for part in text.split(",") if part)


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    gen = commands.add_parser("generate", help="render a run into an empty directory")
    gen.add_argument("--out", type=Path, required=True)
    gen.add_argument("--preset", choices=sorted(PRESETS), default="pilot")
    gen.add_argument("--families", type=_csv(str), help=f"comma list of {','.join(FAMILIES)}")
    gen.add_argument("--positions", type=_csv(str), help=f"comma list of {','.join(POSITIONS)}")
    gen.add_argument("--seeds", type=_csv(int))
    gen.add_argument("--themes", type=_csv(str), help=f"comma list of {','.join(THEMES)}")
    gen.add_argument("--resolution", type=int, choices=(1080, 2160))
    gen.add_argument("--control-scales", type=_csv(float))
    gen.add_argument("--encoded-short-sides", type=_csv(float),
                     help="size targets after the 640 letterbox; replaces --control-scales")
    gen.add_argument("--variants", type=_csv(str), help=f"comma list of {','.join(VARIANTS)}")
    gen.add_argument("--no-validate", action="store_true")
    val = commands.add_parser("validate", help="check an existing run")
    val.add_argument("run_dir", type=Path)
    for command in (gen, val):
        command.add_argument("--structural-only", action="store_true",
                             help="accept a run checked without jsonschema (weaker than full schema v1.3)")
    return parser.parse_args(argv)


def config_from(args) -> GenerationConfig:
    overrides = {name: getattr(args, name) for name in ("families", "positions", "seeds", "themes", "resolution",
                                                        "control_scales", "encoded_short_sides", "variants")
                 if getattr(args, name) is not None}
    if "encoded_short_sides" in overrides and "control_scales" not in overrides:
        overrides["control_scales"] = ()
    if "control_scales" in overrides and "encoded_short_sides" not in overrides:
        overrides["encoded_short_sides"] = ()
    return dataclasses.replace(PRESETS[args.preset], **overrides)


def main(argv=None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.command == "generate":
        manifest = generate(config_from(args), args.out, preset=args.preset)
        print(json.dumps(manifest["counts"], indent=2))
        if args.no_validate:
            return 0
        run_dir = args.out
    else:
        run_dir = args.run_dir
    report = validate_run(run_dir, allow_structural_only=args.structural_only)
    print(json.dumps(report.as_dict(), indent=2))
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
