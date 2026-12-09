"""Assemble the launch site, liftoff lighting, and six camera setups."""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from common import Meshes, camera, describe, emit, matte, point, scene, sky


def shell(mesh, x, y, z, sections, material):
    theta = np.arange(96)*math.tau/96
    rings = [[(x+r*math.cos(t),y+dy,z+r*math.sin(t)) for t in theta] for dy,r in sections]
    mesh.loft(material,rings)


def texture(path, image):
    pixels=np.asarray(image.convert('RGB')).reshape(-1,3)
    with path.open('w', encoding='ascii') as stream:
        stream.write(f'P3\n{image.width} {image.height}\n255\n')
        np.savetxt(stream,pixels,fmt='%d %d %d')


def materials_and_assets(output, x, base):
    source=output/'nasa'
    inventory=json.loads((source/'nasa.json').read_text())
    colors={'sls-shell':(.78,.81,.85),'sls-charcoal':(.041,.046,.056),'sls-engine':(.13,.14,.16),
            'sls-foil':(.49,.25,.07),'light-fixture':(.30,.35,.40),'metal':(.2,.23,.26),
            'pad':(.072,.078,.089),'grass':(.021,.031,.041),'service':(.082,.093,.10),
            'white':(.81,.85,.92),'silver':(.30,.31,.31),'charcoal':(.039,.046,.051)}
    for i, shade in enumerate((.91,1.02,.88,1.08,.97)):
        colors[f'sls-foam-{i}']=tuple(shade*v for v in (.57,.205,.082))
    materials={name:matte(color,.52) for name,color in colors.items()}
    materials.update({'flame-white':emit((75,54,36)),'flame-hot':emit((19,8.1,2.8)),
                      'flame-edge':emit((3.9,1.28,.35)),'cool-lamp':emit((4.4,6,8.5)),
                      'signal':emit((3.2,.036,.014))})
    for group, image_name in [('tower','mobilelauncher_d'),('railings','mobilelauncher_railings_d_o')]:
        image=Image.open(source/f'{image_name}.png').convert('RGBA')
        texture(source/f'{group}-color.ppm',image)
        material={'type':'principled','texture':f'nasa/{group}-color.ppm','texture_filter':'bilinear','roughness':.59}
        if group=='railings':
            texture(source/f'{group}-alpha.ppm',image.getchannel('A'))
            material['opacity_map']=f'nasa/{group}-alpha.ppm'
        materials[f'launcher-{group}']=material
    objects=[]
    for key, pos in [('rocket',[x,base,0]),('launcher',[0,0,0])]:
        for name in inventory[key]['files']:
            objects.append({'mesh':'nasa/'+name,'position':pos,'material':Path(name).stem})
    return materials,objects


def ground_and_liftoff(output, x, base):
    meshes=Meshes()
    meshes.box('grass',(0,-1.32,0),(840,2.5,790))
    meshes.box('pad',(6,-.24,0),(124,.38,103))
    for j in (-1,1):
        meshes.box('service',(4,-.022,34*j),(114,.042,4.7))
        for a in (-43,-23,-5,13,32,55):
            meshes.beam('light-fixture',(a,0,j*40),(a,5.4,j*40),.10,6)
            meshes.box('cool-lamp',(a,5.38,j*40),(.46,.19,.33))
    # Opaque exterior sleeves supplement the imported structural details where
    # the high-detail archive has gaps in its continuous skin.
    shell(meshes,x,base,0,[(5.15,3.78),(6.1,4.195),(16.0,4.20),(27.9,4.20),
          (39.6,4.20),(51.6,4.20),(63.93,4.195)],lambda level,_:f'sls-foam-{min(level,4)}')
    for height in (7.0,26.7,44.2,55.8,63.88):
        shell(meshes,x,base,0,[(height-.095,4.198),(height,4.23),(height+.095,4.198)],'sls-foam-1')
    for side in (-1,1):
        center=x+6.212*side
        shell(meshes,center,base,0,[(3.8,1.78),(5.6,1.99),(7.1,2.008),(42.95,2.008),
              (45.8,1.93),(49.5,1.2),(51.95,.38),(52.5,.08)],'white')
        for level in (7.8,15.2,24.1,33.2,42.1):
            shell(meshes,center,base,0,[(level-.07,2.009),(level,2.037),(level+.07,2.009)],'silver')
        shell(meshes,center,0,0,[(base-9.3,.18),(base-6.4,.68),(base-2.0,1.05),(base+1.8,.82)],
              lambda index,_: ('flame-edge','flame-hot','flame-white')[index])
    shell(meshes,x,base,0,[(72.1,2.57),(75.2,2.57),(76.2,2.65),(80.9,2.64),(82.18,2.6)],'white')
    shell(meshes,x,base,0,[(85.2,1.05),(86.5,.62),(92.5,.34),(95.1,.28),(96.2,.018)],'white')
    for i,(dx,dz) in enumerate(((-2,-2),(-2,2),(2,-2),(2,2))):
        shell(meshes,x+dx,0,dz,[(base-11.3-.6*i,.12),(base-7,.55),(base-3.4,.86),(base+.75,.60)],
              lambda index,_: ('flame-edge','flame-hot','flame-white')[index])
    for a in (16.6,26.8):
        for h in (31,49,65,81,98,111):
            meshes.box('cool-lamp',(a,h,6.25),(.34,.28,.22))
    for z in (-7.8,5.4):
        meshes.box('signal',(28.6,121.8,z),(.24,.23,.24))
    return meshes.write(output)


def smoke(reverse=False):
    main=[((-18,15,13),(28,13,18),.12),((-36,8,19),(33,9,24),.078),((-63,12,20),(28,11,25),.048),
          ((22,8,-5),(31,8,19),.105),((54,9,-11),(34,9,21),.062),((86,8,-7),(26,8,26),.040),
          ((-3,19,1),(13,13,15),.145),((7,13,18),(18,12,16),.105),((-27,23,6),(18,11,13),.098),
          ((-46,20,17),(20,9,14),.085),((24,16,-10),(19,10,16),.088),((-7,11,-19),(20,10,12),.071),
          ((-78,14,30),(30,13,25),.071),((114,10,7),(44,11,21),.043),((-105,11,10),(48,12,31),.047)]
    main.extend([((-18,26,20),(16,17,19),.17),((-40,25,21),(19,13,21),.12),
                 ((-65,17,26),(24,14,21),.10),((-12,17,36),(25,13,31),.12),
                 ((15,20,-12),(22,16,16),.115),((43,15,-14),(26,10,25),.071),
                 ((-45,11,52),(37,8,30),.070)])
    rng=np.random.default_rng(246)
    fine=[]
    for (cx,cy,cz),(rx,ry,rz),peak in main[:11]:
        for _ in range(2):
            shift=rng.uniform(-.77,.77,3)*[rx,ry,rz]
            fine.append(((cx+shift[0],cy+shift[1]+2,cz+shift[2]),
                         tuple(rng.uniform(.24,.52,3)*[rx,ry,rz]),peak*rng.uniform(.45,.9)))
    return {'min':[-178,0,-78],'max':[175,60,91],'density':0,'albedo':.95,
            'puffs':[{'center':[(-x-12 if reverse else x),y*1.15,z],
                      'radius':[r[0],r[1]*1.25,r[2]],'peak':p*1.12}
                     for (x,y,z),r,p in main+fine]}


def generate(output):
    x,base=-8.0,26.0
    materials,objects=materials_and_assets(output,x,base)
    objects+=ground_and_liftoff(output,x,base)
    ambient=sky(output,'dawn.pfm',(.005,.010,.026),(.038,.072,.133),(.007,.009,.016),(.10,.060,.037),1.4,detail=True)
    lighting=[ambient,point((-75,125,50),(2400,3100,4300)),point((8,73,-58),(1250,1900,3400)),
              point((-69,57,37),(2050,2950,5100)),point((34,56,34),(320,530,805))]
    plume=[point((x-2,base-5,3),(1650,910,476)),point((x+4,base-10,-2),(820,380,155)),
           point((x-11,base-12,5),(295,141,58))]
    variants=[((209,42,595),(4,64,0),27,'塔在右侧，烟向左铺开',False),
              ((203,45,-622),(1,64,0),26,'从另一侧看，塔在左侧',False),
              ((527,43,245),(2,64,0),29,'塔箭略有重叠',False),
              ((-260,46,588),(3,64,0),26,'低视线侧逆光，强化箭体分离',False),
              ((207,33,526),(3,63,0),30,'贴近地平线，反转烟的主要扩展方向',True),
              ((-137,48,-689),(4,65,0),24,'更长焦，保留顶端净空与塔架层次',False),
              ((204,42,579),(-40,65,0),27,'箭塔在偏右，给左侧烟团留出宽幅画面',False),
              ((217,35,-625),(38,66,0),26,'从另一侧看，偏置取景并逆冷光',False),
              ((-212,43,581),(-30,67,0),27,'侧光照出塔架细杆与烟团的明暗边缘',False)]
    for i,(position,target,fov,description,reverse) in enumerate(variants,1):
        view=camera(position,target,fov)
        medium=smoke(reverse)
        scene(output,f'shot-{i:02}',view,materials,objects,lighting+plume,medium)
        scene(output,f'plume-off-{i:02}',view,materials,objects,lighting,medium)
    view=camera((133,65,331),(6,63,0),39)
    neutral=sky(output,'neutral.pfm',(.48,.55,.67),(.57,.61,.69),(.15,.17,.20))
    scene(output,'alignment',view,materials,objects,[neutral,point((-72,160,100),(6600,6200,5600))])
    describe(output,[{'file':f'shot-{i:02}.json','description':v[3],'horizontal_fov':v[2]} for i,v in enumerate(variants,1)])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    generate(parser.parse_args().output)
