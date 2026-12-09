"""Rebuild this scene from its bundled photograph, preserving relative asset paths."""
import argparse
from importlib import import_module
import math
from pathlib import Path

from PIL import Image

from common import CAMERA_HEIGHT, FOV, PITCH, Context
from daylight import lights
import views

ROOT = Path(__file__).resolve().parent
PARTS = ("terrain", "forest", "basin", "boathouse", "shore", "water")


def assemble(ctx, parts=PARTS):
    scene = {
        "film": {"width": 1920, "height": 1280},
        "camera": {"position": [0, CAMERA_HEIGHT, 0],
                   "target": [0, CAMERA_HEIGHT - math.tan(PITCH), -1],
                   "fov_degrees": FOV},
        "materials": {}, "objects": [], "lights": lights(ctx),
    }
    for name in parts:
        materials, objects = import_module(name).build(ctx)
        duplicates = scene["materials"].keys() & materials.keys()
        if duplicates:
            raise ValueError(f"Duplicate material names from {name}: {duplicates}")
        scene["materials"].update(materials)
        scene["objects"].extend(objects)
        print(f"{name}: {len(objects)} meshes", flush=True)
    return scene


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, default=ROOT / "reference.png")
    args = parser.parse_args()
    with Image.open(args.reference) as source:
        if source.size != (1920, 1280):
            raise ValueError("The camera calibration expects the original 1920 × 1280 photograph")
        ctx = Context(ROOT / "assets", source.convert("RGB"))
    ctx.assets.mkdir(exist_ok=True)
    scene = assemble(ctx)
    views.write(ROOT,scene)
