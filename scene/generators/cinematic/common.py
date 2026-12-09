"""Geometry and scene output for the three ACG cinematic scenes."""
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np


class Meshes:
    def __init__(self):
        self.vertices = defaultdict(list)
        self.faces = defaultdict(list)

    def polygon(self, material, *points):
        first = len(self.vertices[material]) + 1
        self.vertices[material].extend(points)
        for i in range(1, len(points) - 1):
            self.faces[material].append((first, first+i, first+i+1))

    def indexed(self, material, points, triangles):
        first = len(self.vertices[material]) + 1
        self.vertices[material].extend(points)
        self.faces[material].extend(tuple(first+i for i in face) for face in triangles)

    def box(self, material, center, size, yaw=0):
        x,y,z = np.array(size)*0.5
        points = np.array([(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),
                           (-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)])
        c,s=math.cos(yaw),math.sin(yaw)
        points = points @ np.array([[c,0,s],[0,1,0],[-s,0,c]]) + center
        for indices in ((3,2,1,0),(4,5,6,7),(0,1,5,4),(3,7,6,2),(0,4,7,3),(1,2,6,5)):
            self.polygon(material, *(points[i] for i in indices))

    def beam(self, material, start, finish, width, sides=6, end_width=None):
        a,b = np.asarray(start),np.asarray(finish)
        direction = b-a
        direction = direction/np.linalg.norm(direction)
        helper = [0,0,1] if abs(direction[2]) < .93 else [1,0,0]
        x = np.cross(direction,helper)
        x /= np.linalg.norm(x)
        y = np.cross(direction,x)
        ring = [x*math.cos(i*math.tau/sides)+y*math.sin(i*math.tau/sides) for i in range(sides)]
        bottom = [a+q*width for q in ring]
        top = [b+q*(end_width if end_width is not None else width) for q in ring]
        for i in range(sides):
            j=(i+1)%sides
            self.polygon(material,bottom[i],bottom[j],top[j],top[i])
        self.polygon(material,*reversed(bottom))
        self.polygon(material,*top)

    def loft(self, materials, rings):
        count = len(rings[0])
        for level,(bottom,top) in enumerate(zip(rings,rings[1:])):
            for i in range(count):
                j=(i+1)%count
                material=materials(level,i) if callable(materials) else materials
                self.polygon(material,bottom[i],top[i],top[j],bottom[j])

    def write(self, output):
        directory=output/'meshes'
        directory.mkdir(parents=True,exist_ok=True)
        objects=[]
        for material,vertices in self.vertices.items():
            filename=f'meshes/{material}.obj'
            with (output/filename).open('w',encoding='ascii',newline='\n') as stream:
                np.savetxt(stream,np.asarray(vertices),fmt='v %.10g %.10g %.10g')
                np.savetxt(stream,np.asarray(self.faces[material]),fmt='f %d %d %d')
            objects.append({'mesh':filename,'position':[0,0,0],'material':material})
        return objects


def matte(color, roughness=.8, metallic=0):
    return {'type':'principled','color':list(color),'roughness':roughness,'metallic':metallic}


def emit(color):
    return {'type':'emissive','color':list(color)}


def point(position,intensity):
    return {'type':'point','position':list(position),'intensity':list(intensity)}


def camera(position,target,horizontal_fov):
    vertical=math.degrees(2*math.atan(math.tan(math.radians(horizontal_fov)/2)*9/16))
    return {'position':list(position),'target':list(target),'fov_degrees':vertical}


def sky(output,name,zenith,horizon,ground,glow=(0,0,0),azimuth=0,detail=False):
    width,height=(704,960) if detail else (384,192)
    u=(np.arange(width)+.5)*math.tau/width
    y=np.cos((np.arange(height)+.5)*math.pi/height)
    t=np.sqrt(np.maximum(0,y))[:,None,None]
    blend=(1-t)*np.asarray(horizon)+t*np.asarray(zenith)
    result=np.broadcast_to(blend,(height,width,3)).copy()
    result[y<0]=np.asarray(ground)+(np.asarray(horizon)-np.asarray(ground))*np.exp(18*y[y<0,None,None])
    angular=1-np.cos(u-azimuth)
    result+=np.exp(-8*angular[None,:]-18*(y[:,None]-.06)**2)[:,:,None]*np.asarray(glow)
    if detail:
        horizontal=y[:,None]
        longitude=u[None,:]
        haze=np.exp(-34*(horizontal-.16)**2)
        streaks=np.sin(horizontal*32+np.sin(longitude*3.0)*2.0+np.cos(longitude*11.0)*.35)
        streaks+=.4*np.cos(horizontal*61+np.sin(longitude*4)*1.8)
        result *= (1+.09*haze*streaks)[:,:,None]
    with (output/name).open('wb') as stream:
        stream.write(f'PF\n{width} {height}\n-1.0\n'.encode())
        np.maximum(0,result[::-1]).astype('<f4').tofile(stream)
    return {'type':'environment','map':name}


def scene(output,name,view,materials,objects,lights,medium=None):
    payload={'film':{'width':3840,'height':2160},'camera':view,'materials':materials,
             'objects':objects,'lights':lights}
    if medium is not None:
        payload['medium']=medium
    (output/f'{name}.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def describe(output,variants):
    (output/'variants.json').write_text(json.dumps(variants,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
