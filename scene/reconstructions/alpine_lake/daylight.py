"""Fit a sky-only environment and a distant sun for the early light on the west cliffs."""
import math

import numpy as np
from PIL import Image

from common import C, S, FOCAL, photo_radiance


def basis(x, y):
    return np.stack((np.ones_like(x), x, y, x*x, x*y, y*y, x*x*x, x*x*y, x*y*y), axis=-1)


def sky_fit(photo):
    # Keep the measurements inside the clear sky. Peaks and forest are never in the map.
    skyline = [(0, 42), (130, 166), (260, 188), (340, 320), (420, 293),
               (570, 250), (650, 225), (735, 225), (810, 165), (953, 145),
               (1045, 188), (1140, 185), (1190, 240), (1300, 238),
               (1410, 226), (1530, 148), (1650, 65), (1715, 0)]
    rgb = np.asarray(photo)
    px, py, colors = [], [], []
    for x in range(9, 1705, 16):
        top = np.interp(x, *np.array(skyline).T)
        for y in range(9, int(top) - 12, 14):
            px.append((x - 960) / 960)
            py.append((y - 140) / 400)
            colors.append(np.median(rgb[y-3:y+4, x-3:x+4], axis=(0, 1)))
    px,py,colors=np.asarray(px),np.asarray(py),np.asarray(colors)
    coeff=np.linalg.lstsq(basis(px,py), colors, rcond=None)[0]
    residual=colors-basis(px,py)@coeff
    # Store only broad sky colour deviations at 32 x 12 control points.
    # No photographed pixels are pasted into the spherical environment.
    delta=np.zeros((12,32,3),dtype=np.float32)
    for j in range(12):
        for i in range(32):
            x,y=(i+.5)*1920/32,(j+.5)*680/12
            q=(((px*960+960)-x)/87)**2+(((py*400+140)-y)/57)**2
            weight=np.exp(-q)
            delta[j,i]=np.sum(residual*weight[:,None],axis=0)/max(.4,np.sum(weight))
    return coeff,delta


def lights(ctx):
    w, h = 1536, 768
    phi = (np.arange(w)[None, :] + 0.5) * (2 * np.pi / w)
    theta = (np.arange(h)[:, None] + 0.5) * (np.pi / h)
    dx, dy, dz = np.sin(theta) * np.cos(phi), np.cos(theta), np.sin(theta) * np.sin(phi)
    forward = -dy * S - dz * C
    safe = np.maximum(forward, 0.001)
    x = 960 + FOCAL * dx / safe
    y = 640 - FOCAL * (dy * C - dz * S) / safe
    xs = np.clip((x - 960) / 960, -1.04, 1.0)
    ys = np.clip((y - 140) / 400, -0.42, 1.23)
    poly,delta=sky_fit(ctx.photo)
    correction=np.stack([np.asarray(Image.fromarray(delta[:,:,i]).resize((480,170),Image.Resampling.BICUBIC))
                         for i in range(3)],axis=-1)
    ix=np.clip(np.rint(x*.25).astype(int),0,479)
    iy=np.clip(np.rint(y*.25).astype(int),0,169)
    fitted=np.clip(basis(xs,ys)@poly+correction[iy,ix],[1,70,140],[200,222,250])
    visible_sky = photo_radiance(fitted)
    # A display photograph poorly constrains radiance near saturation. Fit the
    # upper end using the sky reflected in open water as a second exposure.
    # Apply the same smooth shoulder in each channel on the world-space dome.
    bright = np.maximum(visible_sky-2.4,0)
    visible_sky -= .47*bright*bright/(bright+.9)
    # Continue the dome outside the photographed azimuth with an elevation gradient
    # and a warm aureole in the same world-space direction as the sun.
    yaw=np.arctan2(dx,-dz)
    altitude=np.arcsin(dy)
    # Azimuth/elevation windows fade independently over dozens of degrees.
    # A rectangular window in the source camera becomes visible from the side.
    def taper(lo,hi,angle):
        q=np.clip((angle-lo)/(hi-lo),0,1)
        return 1-q*q*(3-2*q)
    blend=(taper(.53,1.50,np.abs(yaw)) * taper(.40,1.25,altitude)
           * taper(.045,.43,-altitude))
    direction = np.array([.82,.43,.38])
    unit = direction / np.linalg.norm(direction)
    elevation = np.clip(dy,0,1)**.52
    zenith = np.array([34,111,187])
    haze = np.array([145,178,203])
    sky = haze + elevation[:, :, None] * (zenith-haze)
    sun_dot = np.clip(dx*unit[0] + dy*unit[1] + dz*unit[2], 0, 1)
    sky = np.clip(sky + sun_dot[:,:,None]**18 * [54,43,29],0,239)
    ambient = photo_radiance(sky)
    # Broad open sky behind the camera provides a soft fill under the eastern
    # ridge. It is a spherical radiance lobe sampled by MIS from all positions.
    fill_dir=np.array([-.20,.81,.55])
    fill_dir/=np.linalg.norm(fill_dir)
    sky_fill=np.maximum(0,dx*fill_dir[0]+dy*fill_dir[1]+dz*fill_dir[2])**4
    ambient += sky_fill[:,:,None]*np.array([3.7,4.1,4.6])
    underground = np.clip((-dy-.015)/.28,0,1)[:, :, None]
    ambient = ambient*(1-underground) + np.array([.08,.11,.12])*underground
    radiance = visible_sky * blend[:, :, None] + ambient * (1 - blend[:, :, None])
    with (ctx.assets / "daylight.pfm").open("wb") as stream:
        stream.write(f"PF\n{w} {h}\n-1.0\n".encode())
        stream.write(np.asarray(radiance[::-1], dtype="<f4").tobytes())

    result = [{"type": "environment", "map": "assets/daylight.pfm"}]
    # Keep inverse-square falloff nearly constant across the valley.
    distance = 25000.0
    result.append({"type": "point", "position": list(unit * distance),
                   "intensity": list(math.pi * np.array([5.75,5.2,4.6]) * distance**2)})
    return result
