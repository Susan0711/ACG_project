"""Survey-conditioned iceberg outline with an original closed submerged mesh."""
import argparse
import math
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from common import Meshes, camera, describe, matte, point, scene, sky


def ice_geometry(mesh, source):
    with source.open(encoding='ascii') as stream:
        raw=np.array([tuple(map(float,line.split()[1:4])) for line in stream if line.startswith('v ')])
    center=(np.quantile(raw[:,:2],.02,axis=0)+np.quantile(raw[:,:2],.98,axis=0))*.5
    xy=raw[:,:2]-center
    _,basis=np.linalg.eigh(np.cov(xy.T))
    xy=np.column_stack((xy@basis[:,1],xy@basis[:,0]))
    dz=raw[:,2]-np.quantile(raw[:,2],.015)
    tree=cKDTree(xy[::4])
    angles=np.arange(128)*math.tau/128
    bearings=np.arctan2(xy[:,1],xy[:,0])%math.tau
    radius=np.linalg.norm(xy,axis=1)
    boundary=[]
    for a in angles:
        delta=np.abs((bearings-a+math.pi)%math.tau-math.pi)
        boundary.append(np.quantile(radius[delta < .046],.986))
    edge=np.asarray(boundary)
    edge=(np.roll(edge,-1)+2*edge+np.roll(edge,1))*.25
    rings=[]
    scale=1.58
    count=len(angles)
    for layer in np.linspace(.97,0,28)[:-1]:
        asym=1+.22*np.sin(angles*3+layer*2)+.16*np.cos(7*angles-layer*3)
        shrink=(1-layer**3)**.54
        depth=-75*layer+12*layer*np.sin(2*angles+.6)*shrink+2.1*layer*np.cos(9*angles+3*layer)
        shoulder=1+.26*np.sin(math.pi*layer)+.21*np.sin(math.pi*layer)*np.cos(angles-1.2)
        r=edge*shrink*(asym*layer+1-layer)*shoulder*scale
        rings.append(np.c_[r*np.cos(angles)+17*layer,depth,r*np.sin(angles)-9*layer])
    rings.append(np.c_[edge*np.cos(angles)*scale,np.zeros(count),edge*np.sin(angles)*scale])
    for fraction in np.linspace(.975,.04,21):
        positions=np.c_[edge*np.cos(angles)*fraction,edge*np.sin(angles)*fraction]
        _,near=tree.query(positions,k=10)
        height=np.clip(np.quantile(dz[::4][near],.75,axis=1),.08,None)
        fade=np.sqrt(np.clip((1-fraction)*3.9,0,1))
        rings.append(np.c_[positions[:,0]*scale,height*fade*1.52,positions[:,1]*scale])
    points=np.vstack([*rings,[17,-76,-9],[0,float(np.median(rings[-1][:,1])),0]])
    faces=defaultdict(list)
    for layer in range(len(rings)-1):
        j=layer*count
        for i,t in enumerate(angles):
            k=(i+1)%count
            if layer < 27:
                groove=math.sin(t*11+.13*layer)+.55*math.cos(t*29+layer*.35)+.61*math.sin(layer*.61+t*4)
                material='ice-ridge' if groove > 1.12 else 'ice-blue' if groove > -.82 else 'ice-deep'
            else:
                near_surface=layer < 30
                material='ice-rim' if near_surface else 'snow' if (i+layer*3)%11 < 8 else 'snow-blue'
            faces[material].extend([(j+i,j+count+i,j+count+k),(j+i,j+count+k,j+k)])
    end=(len(rings)-1)*count
    for i in range(count):
        k=(i+1)%count
        faces['ice-deep'].append((len(points)-2,i,k))
        faces['snow'].append((len(points)-1,end+k,end+i))
    edges=Counter(tuple(sorted((a,b))) for triangles in faces.values() for tri in triangles
                  for a,b in zip(tri,(tri[1],tri[2],tri[0])))
    assert set(edges.values())=={2}, 'reconstruction has boundary or nonmanifold edges'
    for material,triangles in faces.items():
        mesh.indexed(material,points,triangles)
    print(f'Ice survey: {len(raw)} vertices. Closed reconstruction: {len(points)} vertices, {sum(map(len,faces.values()))} triangles.')


def ocean(mesh):
    # Dense near field and wider rings in the distance keep the horizon open.
    coords=np.r_[np.linspace(-680,-160,6)[:-1],np.linspace(-160,160,129),np.linspace(160,680,6)[1:]]
    x,z=np.meshgrid(coords,coords)
    y=.082*np.sin(x*.39+z*.205)+.044*np.sin(z*.74-x*.234)+.031*np.cos(x*.81+z*.58)
    mesh.indexed('water',np.c_[x.ravel(),y.ravel(),z.ravel()],
                 [(a,b,c) for j in range(len(coords)-1) for i in range(len(coords)-1)
                  for q in (j*len(coords)+i,) for a,b,c in
                  [(q,q+len(coords),q+len(coords)+1),(q,q+len(coords)+1,q+1)]])
    shell_center=(65,.0,-41)
    mesh.beam('boat', (61.3,.31,-41),(68.7,.31,-41),1.32,8,.36)
    mesh.box('boat',shell_center,(6,.97,2.5))
    mesh.box('cabin',(64.5,1,-41),(2.8,1.23,1.72))
    mesh.box('window',(64.5,1.24,-40.12),(1.51,.46,.035))
    mesh.beam('cabin',(64.5,1.7,-41),(64.5,3.1,-41),.022,5)


def generate(output, source):
    output.mkdir(parents=True,exist_ok=True)
    mesh=Meshes()
    ice_geometry(mesh,source)
    ocean(mesh)
    materials={'water':{'type':'glass','ior':1.333},'snow':matte((.88,.93,.95),.40),
               'snow-blue':matte((.57,.74,.85),.50),'boat':matte((.89,.48,.027),.32),
               'cabin':matte((.76,.74,.60),.35),'window':matte((.027,.065,.084),.2)}
    for name,base,roughness,thickness in [
        ('ice-rim',(.32,.70,.75),.29,.8),('ice-ridge',(.19,.53,.61),.31,1.1),
        ('ice-blue',(.146,.48,.57),.36,2.3),('ice-deep',(.113,.37,.47),.43,3.9),
    ]:
        materials[name]={'type':'coated','color':list(base),'roughness':roughness,
                         'coat_weight':.35,'coat_ior':1.31,'coat_roughness':.22,
                         'coat_thickness':thickness,'coat_absorption':[.31,.096,.041]}
    objects=mesh.write(output)
    ambient=sky(output,'polar.pfm',(.35,.57,.87),(.7,.82,.94),(.05,.13,.23),(.68,.57,.43),2.25)
    lights=[ambient,point((-90,100,58),(19700,15800,11800)),
            point((-53,-4.1,36),(2700,4000,4650)),point((51,-3.7,29),(520,950,1470))]
    medium={'min':[-330,-160,-330],'max':[330,0,330],'density':0,'albedo':0,'absorption_rgb':[.035,.014,.0042]}
    variants=[((26,1.30,88),(1,-14,0),77,'略高于水面的单机位，压低视线'),
              ((-39,.90,78),(2,-16,0),85,'左移试验，增加水下冰脊比例'),
              ((51,1.3,84),(5,-14,0),83,'右移试验，寻找科考艇与冰峰分离'),
              ((13,-13,92),(3,-15,0),80,'全水下浅角度，保留水面天窗'),
              ((-56,-29,92),(3,-10,1),79,'全水下仰视，读左侧冰脊'),
              ((68,-24,78),(7,-12,0),81,'全水下侧后方，分离近侧薄冰和深部'),
              ((54,-32,62),(4,-11,0),89,'贴住仰视角度，让冰脊顶缘伸出画面'),
              ((55,-33,85),(-4,-10,2),76,'稍远的强仰视，保留边缘和整个深部过渡')]
    for i,(position,target,fov,description) in enumerate(variants,1):
        view=camera(position,target,fov)
        scene(output,f'shot-{i:02}',view,materials,objects,lights,medium)
        scene(output,f'absorption-off-{i:02}',view,materials,objects,lights)
    describe(output,[{'file':f'shot-{i:02}.json','description':v[-1],'horizontal_fov':v[-2]}
                     for i,v in enumerate(variants,1)])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('survey',type=Path)
    args=parser.parse_args()
    generate(args.output,args.survey)
