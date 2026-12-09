"""Spruces and larches around the lake, with branch geometry in tree space."""
from functools import lru_cache
import math
import random

import numpy as np
from PIL import Image, ImageDraw

from common import srgb_encode, write_p3


SPECIES = ("spruce_deep", "spruce_green", "larch")
PIGMENTS = ((.019, .063, .035), (.032, .091, .046), (.081, .151, .044))
CELLS = 4


def branch_textures(directory):
    """One tile depicts one woody spray with its side shoots and needle tufts."""
    w, h = 112, 156
    full_mask = np.zeros((3*h, CELLS*w), dtype=np.uint8)
    full_color = np.empty((3*h, CELLS*w, 3), dtype=np.uint8)
    for species, pigment in enumerate(PIGMENTS):
        for variant in range(CELLS):
            rng = random.Random(710 * species + 91 * variant + 15)
            scale = 3
            coverage = Image.new("L", (scale*w, scale*h))
            detail = Image.new("L", coverage.size, 148)
            mask, ink = ImageDraw.Draw(coverage), ImageDraw.Draw(detail)

            def stroke(a, b, thick, light):
                p = tuple(round(i*scale) for i in (*a, *b))
                width = max(1, round(thick*scale))
                mask.line(p, fill=255, width=width)
                ink.line(p, fill=light, width=width)

            def spine(t):
                return (w*.5 + 2.8*math.sin(t*5 + variant)*t, 4 + t*(h-10))

            for j in range(16):
                stroke(spine(j/16), spine((j+1)/16), 2.0-.085*j, 103)
            for side in (-1, 1):
                for j in range(17):
                    t = (j+rng.uniform(.12,.82))/18.2
                    ax, ay = spine(t)
                    reach = w*(.083+.36*math.sin(math.pi*(t+.11)/1.16)**.85)
                    reach *= rng.uniform(.76, 1.07)
                    travel = (h-5-ay)*rng.uniform(.18,.38)
                    bx, by = ax+side*reach, ay+travel
                    stroke((ax,ay), (bx,by), 1.25, rng.randrange(110,155))
                    for k in range(14):
                        f = (k+.3)/14
                        sx, sy = ax+(bx-ax)*f, ay+travel*f
                        long = rng.uniform(3.2,7.6)*(1.3-.58*f)
                        # Each terminal twig carries two combs of short needles.
                        for sign in (-1,1):
                            ex = sx+side*long*rng.uniform(.36,.98)
                            ey = sy+sign*long*rng.uniform(.68,1.20)+travel*.037
                            stroke((sx,sy),(ex,ey),rng.uniform(.66,1.40),
                                   int(134+69*f+rng.uniform(-20,23)))
            box = (slice(species*h,(species+1)*h), slice(variant*w,(variant+1)*w))
            full_mask[box] = np.asarray(coverage.resize((w,h), Image.Resampling.LANCZOS))
            value = np.asarray(detail.resize((w,h), Image.Resampling.LANCZOS))/157.
            color = value[:,:,None] * np.array(pigment)*(.85+.115*variant)
            full_color[box] = np.rint(255*srgb_encode(color)).astype(np.uint8)
    write_p3(directory/"basin_shoots.ppm", full_color)
    write_p3(directory/"basin_shoot_coverage.ppm", np.repeat(full_mask[:,:,None],3,axis=2))


class TreeMesh:
    def __init__(self):
        self.points, self.uv, self.faces = [], [], []

    def vertex(self, p, uv=(0,0)):
        self.points.append(p)
        self.uv.append(uv)
        return len(self.points)-1

    def arrays(self):
        return np.array(self.points), np.array(self.uv), np.array(self.faces, dtype=int)


def wood_segment(mesh, start, end, r0, r1, sides):
    start, end = np.array(start), np.array(end)
    axis = end-start
    axis /= np.linalg.norm(axis)
    helper = (0,0,1) if abs(axis[2]) < .90 else (1,0,0)
    across = np.cross(axis,helper)
    across /= np.linalg.norm(across)
    along = np.cross(axis,across)
    rings = []
    for point, radius in ((start,r0),(end,r1)):
        ring = []
        for j in range(sides):
            a = math.tau*j/sides
            normal = across*math.cos(a)+along*math.sin(a)
            ring.append(mesh.vertex(point+radius*normal))
        rings.append(ring)
    lo, hi = rings
    for j in range(sides):
        k = (j+1)%sides
        mesh.faces.extend([(lo[j],lo[k],hi[j]),(lo[k],hi[k],hi[j])])


@lru_cache(maxsize=None)
def crown(species, detail, variant):
    rng = random.Random(1201 + 109*variant + 1293*detail + 11003*species)
    wood, foliage = TreeMesh(), TreeMesh()
    lean_x, lean_z = rng.uniform(-.045,.045), rng.uniform(-.041,.041)
    def axis(h):
        return np.array([lean_x*h*h,h,lean_z*h*h])
    trunk_radius = rng.uniform(.009,.014)
    for low,high in ((-.035,.37),(.37,.73),(.73,1.007)):
        wood_segment(wood, axis(low), axis(high), trunk_radius*(1.02-low),
                     trunk_radius*(1.02-high), 6 if detail==2 else 4)

    def shoot(start, angle, length, width, drop, lift, bank, elaborate):
        radial = np.array([math.cos(angle),0.,math.sin(angle)])
        side = np.array([-radial[2],0.,radial[0]])
        up = np.array([0.,1.,0.])
        cell = rng.randrange(CELLS)
        twist, bow = rng.uniform(-.24,.24), rng.uniform(-.14,.14)*length
        # The centre rib bends downward and then turns up at the live tip.
        def point(t):
            return start+radial*length*t+side*bow*t*t+up*(drop*t*(2-t)+lift*t**3)
        def vertex(t,s,u):
            roll = bank + twist*t
            p = point(t)+width*(side*math.cos(roll)+up*math.sin(roll))*s
            p[1] -= abs(s)*width*(.24+.21*t)
            return foliage.vertex(p, ((cell+.015+.97*u)/CELLS,
                                        1-(species+.01+.98*t)/3))
        if elaborate:
            rows = [[vertex(t,-1,0),vertex(t,0,.5),vertex(t,1,1)] for t in (0,.48,1)]
            for a,b in zip(rows,rows[1:]):
                for j in (0,1):
                    foliage.faces.extend([(a[j],a[j+1],b[j]),(a[j+1],b[j+1],b[j])])
        else:
            rows = [[vertex(t,-1,0),vertex(t,1,1)] for t in (0,.5,1)]
            for a,b in zip(rows,rows[1:]):
                foliage.faces.extend([(a[0],a[1],b[0]),(a[1],b[1],b[0])])
        return point

    lowest = rng.uniform(.085,.23)
    whorls = (8,11,15)[detail] + rng.randrange(-1,2)
    phase = rng.uniform(0,math.tau)
    breadth = rng.uniform(.145,.225)*(1.07 if species==2 else 1)
    for tier in range(whorls):
        t = tier/whorls
        level = lowest+(1-lowest)*t
        phase += rng.uniform(1.4,3.0)
        branches = rng.randint(4,6) + int(detail==2 and t<.76)
        for j in range(branches):
            a = phase + math.tau*(j+rng.uniform(-.19,.19))/branches
            h = level+rng.uniform(-.30,.30)*(1-lowest)/whorls
            length = breadth*(1-t)**.76*rng.uniform(.76,1.20)
            # Sporadic shorter lower limbs let the trunk show through the crown.
            if t<.32 and rng.random()<.18:
                length *= rng.uniform(.47,.75)
            start = axis(h)
            drop = length*(-.40+.66*t+rng.uniform(-.26,.15))
            lift = length*rng.uniform(.09,.31)
            width = length*rng.uniform(.26,.43)
            bank = rng.uniform(-.47,.47)
            point = shoot(start,a,length,width,drop,lift,bank,detail==2)
            if detail and tier%2==0 and t<.76:
                wood_segment(wood,start,point(.68),length*.037,length*.012,3)
            if detail==2 or (detail==1 and j%2==0):
                for sign in (-1,1):
                    f = rng.uniform(.36,.72)
                    secondary = length*rng.uniform(.32,.63)
                    shoot(point(f),a+sign*rng.uniform(.56,1.17),secondary,
                          secondary*rng.uniform(.29,.48),-secondary*rng.uniform(.39,1.07),
                          .16*secondary,bank+sign*rng.uniform(.38,1.01),False)
    return wood.arrays(), foliage.arrays()


def write_stands(ctx, trees):
    """Expand reusable tree-space variants to indexed native OBJ files."""
    from contextlib import ExitStack
    branch_textures(ctx.assets)
    kinds = ("bark", *SPECIES)
    offsets = dict.fromkeys(kinds,0)
    triangle_count = 0
    with ExitStack() as stack:
        files = {k:stack.enter_context((ctx.assets/f"basin_{k}.obj").open("w",encoding="ascii",newline="\n"))
                 for k in kinds}
        for root,height,fat,species,detail,variant,turn in trees:
            co,si = math.cos(turn)*fat, math.sin(turn)*fat
            transform = np.array([[co,0,si],[0,1,0],[-si,0,co]])*height
            for kind,(p,uv,f) in zip(("bark",SPECIES[species]),crown(species,detail,variant)):
                out = files[kind]
                np.savetxt(out,p@transform+root,fmt="v %.5f %.5f %.5f")
                idx = f+offsets[kind]+1
                if kind=="bark":
                    np.savetxt(out,idx,fmt="f %d %d %d")
                else:
                    np.savetxt(out,uv,fmt="vt %.5f %.5f")
                    np.savetxt(out,np.repeat(idx,2,axis=1),fmt="f %d/%d %d/%d %d/%d")
                offsets[kind] += len(p)
                triangle_count += len(f)
    mats = materials()
    objs = [{"mesh":f"assets/{key}.obj","material":key,"position":[0,0,0]} for key in mats]
    print(f"  Lakeside woods: {len(trees)} trees, {triangle_count:,} triangles",flush=True)
    return mats,objs


def materials():
    mats = {}
    for species in SPECIES:
        mats["basin_"+species] = {"type":"diffuse","texture":"assets/basin_shoots.ppm",
            "texture_filter":"mipmap","opacity_map":"assets/basin_shoot_coverage.ppm"}
    mats["basin_bark"] = {"type":"diffuse","color":[.060,.034,.022]}
    return mats
