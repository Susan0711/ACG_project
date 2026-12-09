"""Single-exposure half-water rig and deep-water alternatives."""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from common import Meshes, camera, describe
from ice_scene import generate as build_ice


def housing(output, name, center, radius):
    """The ocean and inward-facing dome share the same rim vertices."""
    mesh=Meshes()
    samples=224
    angles=np.arange(samples)*math.tau/samples
    cx,cy,cz=center
    # Smaller steps near the glass rim, larger steps out toward the horizon.
    distances=np.r_[np.linspace(radius,8,24)[:-1],np.linspace(8,144,62)[:-1],np.linspace(144,720,36)]
    ocean=[]
    for r in distances:
        x=cx+r*np.cos(angles)
        z=cz+r*np.sin(angles)
        ramp=min(1,max(0,(r-radius)/4.9))
        y=ramp*(.043*np.sin(x*.16+z*.095)+.028*np.cos(z*.23-x*.115)+.007*np.cos(x*1.33+z*.82))
        ocean.extend(np.c_[x,y,z])
    ocean_faces=[]
    for row in range(len(distances)-1):
        offset=row*samples
        for i in range(samples):
            j=(i+1)%samples
            ocean_faces.extend([(offset+i,offset+j,offset+j+samples),
                                (offset+i,offset+j+samples,offset+i+samples)])
    mesh.indexed(f'open-ocean-{name}',ocean,ocean_faces)
    dome=[]
    levels=np.linspace(-.5*math.pi,0,26)[1:]
    for angle in levels:
        r=radius*math.cos(angle)
        dome.extend(np.c_[cx+r*np.cos(angles),np.full(samples,cy+radius*math.sin(angle)),cz+r*np.sin(angles)])
    dome.append((cx,cy-radius,cz))
    dome_faces=[]
    for row in range(len(levels)-1):
        offset=row*samples
        for i in range(samples):
            j=(i+1)%samples
            dome_faces.extend([(offset+i,offset+j+samples,offset+i+samples),
                               (offset+i,offset+j,offset+j+samples)])
    for i in range(samples):
        dome_faces.append((len(dome)-1,(i+1)%samples,i))
    mesh.indexed(f'dome-{name}',dome,dome_faces)
    objects=mesh.write(output)
    for obj in objects:
        obj['material']='water'
    return objects


def run(output,survey):
    build_ice(output,survey)
    template=json.loads((output/'shot-01.json').read_text(encoding='utf-8'))
    air_water=[((25,0,82),(0,-16,0),88,'海面在上方，保留银白冰峰和下潜冰脊'),
               ((-20,0,91),(0,-15,0),84,'冰山横向展开，观察船和冰峰比例'),
               ((39,0,91),(7,-15,0),90,'从水面斜看，保留船和冰脊亮边'),
               ((-42,0,93),(1,-12,0),85,'冰体迎光边更完整，增加左右空间')]
    notes=[]
    for i,(position,target,fov,description) in enumerate(air_water,1):
        name=f'{i:02}'
        dome=housing(output,name,position,.78)
        medium=dict(template['medium'],absorption_rgb=[.024,.010,.0032],
                    absorption_cavity={'center':list(position),'radius':.78})
        objects=[dict(obj,position=[15,.13,17]) if obj['material'] in {'boat','cabin','window'} else obj
                 for obj in template['objects'] if obj['material']!='water']+dome
        payload=dict(template,camera=camera(position,target,fov),objects=objects,medium=medium)
        (output/f'shot-{name}.json').write_text(json.dumps(payload,indent=2)+'\n',encoding='utf-8')
        payload.pop('medium')
        (output/f'absorption-off-{name}.json').write_text(json.dumps(payload,indent=2)+'\n',encoding='utf-8')
        notes.append({'file':f'shot-{name}.json','description':description,'horizontal_fov':fov})
    for i,previous in [(5,6),(6,7)]:
        for family in ('shot','absorption-off'):
            data=(output/f'{family}-{previous:02}.json').read_text(encoding='utf-8')
            (output/f'{family}-{i:02}.json').write_text(data,encoding='utf-8')
        notes.append({'file':f'shot-{i:02}.json','description':'备用全水下仰视，从深处看亮冰脊'})
    describe(output,notes)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('survey',type=Path)
    args=parser.parse_args()
    run(args.output,args.survey)
