"""Liftoff with localized volume emission and a layered ground-level plume."""
import argparse
from pathlib import Path

import numpy as np

from common import camera, describe, point, scene, sky
from launch_scene import ground_and_liftoff, materials_and_assets


def plume(x, base, wind):
    puffs = []

    def add(center, radius, strength, glow=None):
        puff = {'center': list(center), 'radius': list(radius), 'peak': strength}
        if glow is not None:
            puff['glow'] = list(glow)
        puffs.append(puff)

    # Adjacent temperature zones build a single volume with a short white core.
    add((x,base-2.7,0), (4.1,5.1,3.6), 1.42, (54,37,22))
    add((x-.65,base-7.5,1.0), (5.5,6.5,4.8), .95, (17,7.2,2.4))
    add((x-1.9,base-12.9,2.1), (7.6,6.4,6.7), .58, (5.8,1.9,.45))
    add((x-5.1,base-17,5.3), (11.1,5.6,9.3), .32, (1.9,.61,.135))
    for side in (-1,1):
        add((x+6.18*side,base-.1,.25),(2.22,4.53,2.15),2.0,(71,51,29))
        add((x+6.05*side,base-5.6,.58),(2.95,5.0,2.72),1.10,(32,16,6.3))
        add((x+(6.4+side*.25)*side,base-10.1,.64),(3.75,5.95,3.35),.72,(10.2,4.1,1.30))
    roots=[((-11,9,13),(27,12,25),.22),((-25,18,12),(23,20,24),.19),((-36,30,16),(17,19,18),.24),
           ((-53,27,9),(26,18,26),.18),((-76,24,30),(26,22,28),.15),((-96,17,36),(36,15,32),.13),
           ((-123,11,47),(43,13,34),.087),((-142,7,34),(45,9,28),.066),
           ((8,8,11),(23,10,19),.18),((26,20,15),(21,16,20),.16),((48,23,23),(24,20,24),.21),
           ((71,19,25),(29,17,26),.13),((105,9,37),(40,12,35),.092),((137,7,45),(42,9,25),.052),
           ((-54,17,-17),(29,15,21),.15),((23,24,-20),(29,21,23),.15),((63,13,-27),(38,12,32),.102)]
    for i,(center,radius,strength) in enumerate(roots):
        a,b,c=center
        shift = wind*max(0,c)*.27 if i>=2 else 0
        add((a+shift,b,c),radius,strength)
    rng=np.random.default_rng(27181)
    for i in (1,2,3,4,5,8,9,10,11,14):
        center,axes,peak=roots[i]
        for j in range(2):
            ax,ay,az=axes
            offset=np.array([(-1)**j*ax*rng.uniform(.15,.48),ay*rng.uniform(.35,.70),az*rng.uniform(-.7,.5)])
            variation=rng.uniform(.28,.62,3)
            add(tuple(np.array(center)+offset),tuple(np.array(axes)*variation),peak*rng.uniform(1.10,1.95))
    assert len(puffs)<=48
    return {'min':[-204,-.05,-94], 'max':[203,67,112],'density':0,'albedo':.96,'puffs':puffs}


def generate(output):
    x,base=-8,33.0
    materials,objects=materials_and_assets(output,x,base)
    objects.extend(obj for obj in ground_and_liftoff(output,x,base) if not obj['material'].startswith('flame-'))
    ambient=sky(output,'first-light.pfm',(.0035,.0068,.0155),(.018,.031,.059),(.004,.005,.009),
                (.053,.028,.013),4.75,detail=True)
    sky_light=[ambient,point((-130,136,12),(2850,4520,7980)),
               point((84,66,-56),(1350,2150,4020)),point((35,49,52),(630,1050,1750))]
    plume_light=[dict(point((x+1,30,6),(12600,5700,2180)),softening_radius=7.0),
                 dict(point((x-9,15,19),(6820,2810,820)),softening_radius=9.8),
                 dict(point((x+11,15,-7),(7100,2700,680)),softening_radius=8.6)]
    setups=[((149,22,530),(-29,57,0),30,1,'低机位，巨大烟团占下半画面'),
            ((209,25,-553),(31,62,0),28,-1,'塔在左边，暖光与冷烟层叠'),
            ((-156,27,487),(-13,59,-1),30,1,'贴着地平线看箭塔和细钢架'),
            ((74,16,590),(-35,58,0),26,1,'长焦压缩并突出两个侧向烟峰'),
            ((252,23,527),(-24,60,0),28,-1,'三分之四侧面，拉开深处地面设施'),
            ((-121,18,-570),(34,59,0),27,-1,'画面右侧展开冲向观察者的烟层')]
    for i,(position,target,fov,wind,description) in enumerate(setups,1):
        view=camera(position,target,fov)
        medium=plume(x,base,wind)
        scene(output,f'shot-{i:02}',view,materials,objects,sky_light+plume_light,medium)
        scene(output,f'plume-off-{i:02}',view,materials,objects,sky_light,medium)
    describe(output,[{'file':f'shot-{i:02}.json','description':s[-1],'horizontal_fov':s[2]}
                     for i,s in enumerate(setups,1)])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    generate(parser.parse_args().output)
