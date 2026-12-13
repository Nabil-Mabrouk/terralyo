"""Approved Blender scripts: the only code a Blender worker ever runs.

The bundle (every file of `scripts/`) is pinned by SHA-256. A worker refuses
to run a job whose bundle hash differs from its own approved hash, and the
runner refuses to start when the files on disk do not match the approval:
changing a script means bumping GENERATOR_VERSION and recording the new hash
here (a reviewed change), never shipping code with a job. Parameters are data
only, validated against a JSON Schema per script before Blender starts.
"""

import hashlib
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

SCRIPTS_DIR = Path(__file__).parent / "scripts"
BLENDER_VERSION = "4.5.17"
GENERATOR_ID = "terralyo.blender"
# Bump with every approved change of scripts/ (asset versions derive from it).
GENERATOR_VERSION = "1.0.0"
APPROVED_BUNDLE_SHA256 = "90b9891649c24b6d0ac10a7ac4d9b9fc99e77db14e22eeec1e13c15c411ce62d"


class NotApproved(RuntimeError):
    """Script bundle or parameters are not approved: nothing is executed."""


def bundle_files() -> list[Path]:
    return sorted(p for p in SCRIPTS_DIR.glob("*.py") if p.is_file())


@lru_cache
def bundle_sha256() -> str:
    """Hash of every script (name + content, LF-normalised: same on Windows/Linux)."""
    digest = hashlib.sha256()
    for path in bundle_files():
        digest.update(path.name.encode() + b"\0")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


def check_bundle() -> str:
    actual = bundle_sha256()
    if actual != APPROVED_BUNDLE_SHA256:
        raise NotApproved(f"script bundle {actual[:12]} is not the approved "
                          f"{APPROVED_BUNDLE_SHA256[:12]} (update registry.py after review)")
    return actual


_NUM = {"type": "number"}
_VEC3 = {"type": "array", "items": _NUM, "minItems": 3, "maxItems": 3}
_RGB = {"type": "array", "items": {"type": "number", "minimum": 0, "maximum": 1},
        "minItems": 3, "maxItems": 3}

SCHEMAS: dict[str, dict] = {
    "calibration": {
        "type": "object", "additionalProperties": False,
        "properties": {"roughness": {"type": "array", "maxItems": 8,
                                     "items": {"type": "number", "minimum": 0, "maximum": 1}}},
    },
    "materials": {
        "type": "object", "additionalProperties": False, "required": ["size", "seed"],
        "properties": {"size": {"enum": [256, 512, 1024]}, "seed": {"type": "integer"},
                       "only": {"type": "array", "items": {"type": "string"}, "maxItems": 64}},
    },
    "sky": {
        "type": "object", "additionalProperties": False,
        "required": ["sun_azimuth_deg", "sun_elevation_deg", "width"],
        "properties": {
            "sun_azimuth_deg": {"type": "number", "minimum": 0, "maximum": 360},
            "sun_elevation_deg": {"type": "number", "minimum": 1, "maximum": 89},
            "width": {"enum": [512, 1024, 2048]},
            "air_density": {"type": "number", "minimum": 0, "maximum": 10},
            "dust_density": {"type": "number", "minimum": 0, "maximum": 10},
            "ozone_density": {"type": "number", "minimum": 0, "maximum": 10},
        },
    },
    "ground": {
        "type": "object", "additionalProperties": False,
        "required": ["world_size_m", "road_width_m", "sidewalk_width_m", "sidewalk_height_m",
                     "plazas"],
        "properties": {
            "world_size_m": {"type": "number", "minimum": 20, "maximum": 400},
            "road_width_m": {"type": "number", "minimum": 3, "maximum": 30},
            "sidewalk_width_m": {"type": "number", "minimum": 1, "maximum": 10},
            "sidewalk_height_m": {"type": "number", "minimum": 0, "maximum": 0.4},
            "plazas": {"type": "array", "maxItems": 8, "items": {
                "type": "object", "additionalProperties": False, "required": ["min", "max"],
                "properties": {"min": {"type": "array", "items": _NUM, "minItems": 2,
                                       "maxItems": 2},
                               "max": {"type": "array", "items": _NUM, "minItems": 2,
                                       "maxItems": 2}}}},
        },
    },
    "building": {
        "type": "object", "additionalProperties": False,
        "required": ["width_m", "depth_m", "height_m", "roof", "style", "seed"],
        "properties": {
            # width: across the facade normal (runtime X), depth: along the street (Z).
            "width_m": {"type": "number", "minimum": 4, "maximum": 40},
            "depth_m": {"type": "number", "minimum": 4, "maximum": 40},
            "height_m": {"type": "number", "minimum": 3, "maximum": 40},
            "roof": {"type": "object", "additionalProperties": False,
                     "required": ["type", "height_m"],
                     "properties": {"type": {"enum": ["gable", "hip"]},
                                    "height_m": {"type": "number", "minimum": 0.5,
                                                 "maximum": 8}}},
            "style": {"type": "object", "additionalProperties": False,
                      "required": ["wall", "shutters", "ground_floor"],
                      "properties": {
                          "wall": {"enum": ["plaster-cream", "plaster-ochre", "plaster-rose",
                                            "plaster-grey", "brick-red", "stone-limestone"]},
                          "shutters": {"enum": ["none", "shutter-green", "shutter-blue",
                                                "shutter-grey"]},
                          "ground_floor": {"enum": ["shop", "residential"]},
                          "balconies": {"type": "boolean"},
                      }},
            "seed": {"type": "integer"},
        },
    },
    "furniture": {
        "type": "object", "additionalProperties": False, "required": ["items"],
        "properties": {"items": {"type": "array", "minItems": 1, "maxItems": 16, "items": {
            "enum": ["bench", "street-lamp", "terrace-set", "bollard", "planter", "waste-bin"]}}},
    },
    "vegetation": {
        "type": "object", "additionalProperties": False, "required": ["species", "seed"],
        "properties": {"species": {"type": "array", "minItems": 1, "maxItems": 8, "items": {
            "enum": ["plane-tree", "small-tree"]}}, "seed": {"type": "integer"}},
    },
}


@lru_cache
def _validator(script: str) -> Draft202012Validator:
    return Draft202012Validator(SCHEMAS[script])


def script_path(script: str) -> Path:
    if script not in SCHEMAS or script.startswith("_"):
        raise NotApproved(f"unknown script {script!r}")
    path = SCRIPTS_DIR / f"{script}.py"
    if not path.is_file():
        raise NotApproved(f"script file missing for {script!r}")
    return path


def validate_params(script: str, params: dict) -> None:
    script_path(script)
    errors = sorted(_validator(script).iter_errors(params), key=lambda e: list(e.path))
    if errors:
        first = errors[0]
        where = "/".join(str(p) for p in first.absolute_path) or "<root>"
        raise NotApproved(f"params for {script}: {where}: {first.message}")
