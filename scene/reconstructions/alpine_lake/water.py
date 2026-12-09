"""A clear dielectric water surface above the sloping floor of the entire lake."""
from math import ceil, cos, exp, pi, radians, sin, sqrt
from functools import lru_cache

import numpy as np

from common import srgb_encode, write_p3
from basin import CENTER_Z, RIM_A, RIM_R, noise


# Wavelength (metres), peak slope, angle from the lake's long axis, phase.
# The crosswind runs roughly across the camera view in the source photograph.
SWELLS = (
    (0.69, 0.0021, 74, 0.74),
    (1.13, 0.0017, -81, 2.64),
    (1.90, 0.0015, 67, 1.11),
    (3.70, 0.0012, -64, 4.93),
    (7.00, 0.0009, 43, 3.09),
    (13.0, 0.0006, -32, 5.75),
    (26.0, 0.0004, 24, 0.43),
)
CAPILLARIES = (
    (0.23, 0.00145, 81, 2.31),
    (0.39, 0.00185, -75, 4.21),
    (0.54, 0.00110, 72, 3.09),
)


def wave_trains(waves):
    return [(2*pi/wavelength, slope, sin(radians(bearing)), cos(radians(bearing)), phase)
            for wavelength, slope, bearing, phase in waves]


def coordinate_axis(start, segments):
    """The near shores use short cells; distant offshore cells contain broad swells."""
    values = [float(start)]
    for end, max_step in segments:
        count = ceil((end - values[-1]) / max_step)
        values.extend(np.linspace(values[-1], end, count+1)[1:])
    return np.array(values)


def basin_axes():
    x = coordinate_axis(-260, [(-115, 18), (-43, 6), (-24, 1.5), (27, 0.44),
                               (52, 1.5), (90, 4), (155, 8), (260, 16)])
    depth = coordinate_axis(-55, [(-22, 3.4), (-4, 1.15), (30, 0.54), (50, 0.85),
                                  (90, 2.2), (160, 5), (400, 18), (900, 60)])
    return x, depth


@lru_cache(maxsize=1)
def bed_axes():
    xs, depths = basin_axes()
    return np.unique(np.r_[xs[::2], xs[-1]]), np.unique(np.r_[depths[::2], depths[-1]])


def bed_uv(x, z):
    """World X/Z to the shared sediment atlas used by lake floor and wetted bank."""
    xs, ds = bed_axes()
    return (np.interp(x, xs, np.linspace(0, 1, len(xs))),
            np.interp(-z, ds, np.linspace(1, 0, len(ds))))


def surface_vertex(x, depth, dx, dz, swells):
    elevation = slope_x = slope_d = 0.0
    bend = 0.27*x + 0.13*depth
    curvature = 0.55*sin(bend)
    curvature_x = 0.1485*cos(bend)
    curvature_d = 0.0715*cos(bend)
    for k, slope, ux, ud, phase in swells:
        footprint2 = (k*ux*dx)**2 + (k*ud*dz)**2
        amplitude = slope/k * exp(-0.055*footprint2)
        angle = k*(ux*x + ud*depth) + phase + curvature
        elevation += amplitude*sin(angle)
        derivative = amplitude*cos(angle)
        slope_x += derivative*(k*ux + curvature_x)
        slope_d += derivative*(k*ud + curvature_d)
    norm = sqrt(1 + slope_x*slope_x + slope_d*slope_d)
    return (x, elevation, -depth), (-slope_x/norm, 1/norm, slope_d/norm)


def water_mesh(path, xs, depths):
    swells = wave_trains(SWELLS + CAPILLARIES)
    stride, count = len(xs), len(depths)
    dxs, dzs = np.gradient(xs), np.gradient(depths)
    with path.open("w", encoding="ascii", newline="\n") as out:
        out.write("o alpine_basin_wind_surface\n")
        for j, depth in enumerate(depths):
            for i, x in enumerate(xs):
                vertex, normal = surface_vertex(x, depth, dxs[i], dzs[j], swells)
                out.write("v %.6f %.7f %.6f\n" % vertex)
                out.write("vn %.8f %.8f %.8f\n" % normal)
        for j in range(count-1):
            for i in range(stride-1):
                a = j*stride + i + 1
                b, c, d = a+1, a+stride, a+stride+1
                out.write(f"f {a}//{a} {b}//{b} {d}//{d}\n")
                out.write(f"f {a}//{a} {d}//{d} {c}//{c}\n")


def map_axis(world, samples):
    at = (np.arange(samples)+0.5)/samples * (len(world)-1)
    return np.interp(at, np.arange(len(world)), world)


def smoothstep(x):
    t = np.clip(x, 0, 1)
    return t*t*(3-2*t)


@lru_cache(maxsize=1)
def southeast_bank_segments():
    from shore import shoreline
    points = shoreline()[0]
    directions = np.diff(points, axis=0)
    directions /= np.linalg.norm(directions, axis=1)[:, None]
    # The detailed bank subdivides each straight survey segment into short mesh
    # edges. Distance to the unsplit segment gives the same bottom profile.
    bends = np.flatnonzero(np.linalg.norm(np.diff(directions, axis=0), axis=1) > 1e-7) + 1
    return points[np.r_[0, bends, len(points)-1]]


def southeast_bank_distance(x, z):
    best = np.full(np.broadcast(x, z).shape, np.inf)
    signed = np.zeros_like(best)
    points = southeast_bank_segments()
    for (ax, az), (bx, bz) in zip(points, points[1:]):
        vx, vz = bx-ax, bz-az
        length2 = vx*vx + vz*vz
        t = np.clip(((x-ax)*vx+(z-az)*vz)/length2, 0, 1)
        dx, dz = x-ax-t*vx, z-az-t*vz
        squared = dx*dx + dz*dz
        closer = squared < best
        signed = np.where(closer, (dx*vz-dz*vx)/sqrt(length2), signed)
        best = np.minimum(squared, best)
    return signed, np.sqrt(best)


def bottom_depth(x, d):
    # Follow the surrounding basin, then follow the more detailed southeast
    # gravel margin exactly where its survey is available.
    angle = np.arctan2(-d - CENTER_Z, x)
    rim = np.interp(angle, RIM_A, RIM_R, period=2*pi)
    inward = np.maximum(0, rim - np.hypot(x, -d - CENTER_Z))
    shelf = np.minimum(inward, 7.5)*0.45
    bowl = 16.3*(1-np.exp(-np.maximum(0, inward-7.5)/30))
    hummocks = (0.36*noise(x/9, d/10, 92) + 0.12*noise(x/2.6, d/3.1, 48)
                + 0.04*noise(x/0.74, d/0.81, 116))
    outer_floor = 0.09 + shelf + bowl + smoothstep(inward/8)*hummocks
    seaward, distance = southeast_bank_distance(x, -d)
    seaward = np.maximum(0, seaward)
    corrugation = 0.065*np.sin(0.6*x-0.3*d) + 0.035*np.sin(1.19*x+0.94*d)
    local_floor = np.maximum(0.035, 0.035 + 0.37*seaward - np.minimum(1,seaward*0.6)*corrugation)
    local_weight = 1 - smoothstep((distance-3.5)/9)
    return outer_floor*(1-local_weight) + local_floor*local_weight


def lakebed_mesh(path, xs, depths):
    # Water, gravel and deep silt stay in the same world coordinates in every view.
    x, d = np.meshgrid(xs, depths)
    y = -bottom_depth(x, d)
    dy_dd, dy_dx = np.gradient(y, depths, xs)
    with path.open("w", encoding="ascii", newline="\n") as out:
        out.write("o submerged_gravel_shelf_and_deep_silt\n")
        for j in range(len(depths)):
            for i in range(len(xs)):
                out.write(f"v {x[j,i]:.6f} {y[j,i]:.6f} {-d[j,i]:.6f}\n")
                vx, vz = -dy_dx[j,i], dy_dd[j,i]
                length = sqrt(1 + vx*vx + vz*vz)
                out.write(f"vn {vx/length:.7f} {1/length:.7f} {vz/length:.7f}\n")
                out.write("vt %.8f %.8f\n" % (i/(len(xs)-1), 1-j/(len(depths)-1)))
        for j in range(len(depths)-1):
            for i in range(len(xs)-1):
                a = j*len(xs)+i+1
                b, c, q = a+1, a+len(xs), a+len(xs)+1
                out.write(f"f {a}/{a}/{a} {b}/{b}/{b} {q}/{q}/{q}\n")
                out.write(f"f {a}/{a}/{a} {q}/{q}/{q} {c}/{c}/{c}\n")


def bed_albedo(path, xs, depths):
    w, h = 768, 640
    x, d = np.meshgrid(map_axis(xs, w), map_axis(depths, h))
    meters = bottom_depth(x, d)
    rng = np.random.default_rng(41827)
    flecks = 0.20*noise(x/0.43,d/0.38,51) + 0.08*noise(x/1.3,d/1.4,23)
    sediment = (1 + flecks + 0.075*rng.standard_normal((h,w)))[..., None]
    gravel = np.array([0.024, 0.19, 0.108])*sediment
    # The engine has no chromatic absorbing dielectric volume. A two-leg,
    # vertical water path gives a depth-dependent approximation on the bed.
    # Reflection and refraction at the glass itself remain entirely uncoloured.
    transmission = np.exp(-2*meters[..., None]*np.array([0.42, 0.065, 0.108]))
    # Fine suspended mineral particles leave a green return even where little
    # light makes the two-way trip to the gravel. Bake the effective diffuse
    # return on the sediment so it still receives local lighting and shadows.
    water_column = (1-np.exp(-meters[...,None]/3.7))*np.array([0.0005, 0.014, 0.012])
    submerged = gravel*transmission + water_column
    # Linear RGB averages of the actual shore_wet_gravel tile. The same wet
    # stone continues through the waterline into greener submerged silt.
    wet_rim = np.array([0.0150, 0.0204, 0.0274])*sediment
    below = smoothstep((meters-0.045)/1.25)[...,None]
    color = (1-below)*wet_rim + below*submerged
    write_p3(path, np.rint(255*srgb_encode(np.clip(color,0,1))).astype(np.uint8))


def build(ctx):
    xs, depths = basin_axes()
    water_mesh(ctx.assets/"water_surface.obj", xs, depths)
    # The lake floor needs fewer samples than the wind surface.
    bx, bd = bed_axes()
    lakebed_mesh(ctx.assets/"water_lakebed.obj", bx, bd)
    bed_albedo(ctx.assets/"water_gravel.ppm", bx, bd)
    materials = {
        "lake_water": {"type":"glass", "ior":1.333},
        "lake_bottom": {"type":"diffuse", "texture":"assets/water_gravel.ppm", "texture_filter":"mipmap"},
    }
    objects = [{"mesh":f"assets/{mesh}.obj", "material":name, "position":[0, 0, 0]}
               for mesh, name in [("water_surface","lake_water"), ("water_lakebed","lake_bottom")]]
    return materials, objects
