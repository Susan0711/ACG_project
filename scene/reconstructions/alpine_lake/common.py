"""Camera and photographic texture calibration shared by the alpine lake meshes."""
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

WIDTH, HEIGHT = 1920, 1280
HORIZON = 625
CAMERA_HEIGHT = 2.8
FOV = 47.0
FOCAL = HEIGHT / (2 * math.tan(math.radians(FOV / 2)))
PITCH = math.atan((HEIGHT / 2 - HORIZON) / FOCAL)
S, C = math.sin(PITCH), math.cos(PITCH)


def world_at(x, y, depth):
    """Unproject source pixels to a plane at world z=-depth (metres)."""
    up = (HEIGHT / 2 - y) / FOCAL
    t = depth / (C + up * S)
    return ((x - WIDTH / 2) * t / FOCAL, CAMERA_HEIGHT + (up * C - S) * t, -depth)


def water_depth(y):
    up = (HEIGHT / 2 - y) / FOCAL
    return CAMERA_HEIGHT * (C + up * S) / (S - up * C)


def uv_at(x, y):
    return (x / WIDTH, 1 - y / HEIGHT)


def srgb_decode(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def srgb_encode(x):
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.maximum(x, 0) ** (1 / 2.4) - 0.055)


def photo_radiance(pixels):
    display = srgb_decode(np.asarray(pixels, dtype=np.float32) / 255)
    # The source is display-referred. Undo the tracer's Reinhard curve before lighting it.
    return display / np.maximum(1 - display, 0.001)


def write_p3(path, rgb):
    rgb = np.asarray(rgb, dtype=np.uint8)
    with Path(path).open("wb") as stream:
        stream.write(f"P3\n{rgb.shape[1]} {rgb.shape[0]}\n255\n".encode())
        # A short ASCII lookup is much faster than formatting each component with savetxt.
        tokens = np.array([f"{x} ".encode() for x in range(256)], dtype="S4")
        for row in rgb:
            stream.write(b"".join(tokens[row.reshape(-1)].tolist()) + b"\n")


@dataclass
class Context:
    assets: Path
    photo: Image.Image

    def write_texture(self, filename, image, gain=8.0):
        radiance = photo_radiance(np.asarray(image.convert("RGB")))
        divisor = np.asarray(gain, dtype=np.float32)
        if divisor.ndim == 2:
            divisor = divisor[:, :, None]
        reflectance = np.clip(radiance / np.maximum(divisor, 0.001), 0, 1)
        encoded = np.rint(255 * srgb_encode(reflectance)).astype(np.uint8)
        write_p3(self.assets / filename, encoded)
        return f"assets/{filename}"
