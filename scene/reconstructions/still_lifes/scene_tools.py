"""Geometry and camera utilities for the two OBJ still lifes. Coordinates are Y-up."""
from pathlib import Path
import json
import math
from collections import defaultdict
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
V = lambda x: np.asarray(x, dtype=float)

def unit(x):
    x = V(x)
    return x / np.linalg.norm(x)

class Camera:
    def __init__(self, h, z, pitch, focal, lens=0, focus=1):
        self.origin = V([0,h,z])
        a = math.radians(pitch)
        self.fwd = V([0,-math.sin(a),-math.cos(a)])
        self.up = V([0,math.cos(a),-math.sin(a)])
        self.focal = focal
        self.spec = dict(position=self.origin.tolist(), target=(self.origin+self.fwd).tolist(),
                         fov_degrees=math.degrees(2*math.atan(512/focal)),lens_radius=lens,focus_distance=focus)

    def ray(self,x,y):
        return self.fwd + self.up*((512-y)/self.focal) + V([(x-768)/self.focal,0,0])

    def floor(self,x,y):
        d = self.ray(x,y)
        return self.origin-d*(self.origin[1]/d[1])

    def plane(self,x,y,normal,point):
        d = self.ray(x,y)
        return self.origin+d*np.dot(V(point)-self.origin,normal)/np.dot(d,normal)

class Scene:
    def __init__(self,name,cam):
        self.name=name
        self.root=ROOT/name
        self.assets=self.root/"assets"
        self.assets.mkdir(parents=True,exist_ok=True)
        self.cam=cam
        self.materials={}
        self.mesh=defaultdict(list)
        self.lights=[]

    def diffuse(self,name,color):
        self.materials[name]=dict(type="diffuse",color=color)

    def face(self,name,mat,points,normals=None,uv=None):
        ps=[V(p) for p in points]
        if uv is None: uv=[(0,0)]*len(ps)
        if normals is None: normals=[None]*len(ps)
        for i in range(1,len(ps)-1):
            ids=(0,i,i+1)
            a,b,c=(ps[j] for j in ids)
            if np.linalg.norm(np.cross(b-a,c-a))>1e-10:
                self.mesh[name,mat].append([(ps[j],normals[j],uv[j]) for j in ids])

    def box(self,name,mat,lo,hi):
        a,b,c=lo; d,e,f=hi
        ps=[(a,b,c),(d,b,c),(d,e,c),(a,e,c),(a,b,f),(d,b,f),(d,e,f),(a,e,f)]
        for inds in [(0,3,2,1),(4,5,6,7),(0,4,7,3),(1,2,6,5),(3,7,6,2),(0,1,5,4)]:
            self.face(name,mat,[ps[i] for i in inds])

    def rings(self,name,mat,position,normal,rows,steps,reverse=False,skip=None):
        data=[[(position(v,j/steps),normal(v,j/steps),(j/steps,i/(len(rows)-1))) for j in range(steps+1)] for i,v in enumerate(rows)]
        for i in range(len(rows)-1):
            for j in range(steps):
                if skip and skip((rows[i]+rows[i+1])*.5,(j+.5)/steps): continue
                corners=[data[i][j],data[i+1][j],data[i+1][j+1],data[i][j+1]]
                if reverse: corners.reverse()
                ps,ns,uv=zip(*corners)
                self.face(name,mat,ps,ns,uv)

    def ellipsoid(self,name,mat,center,radii,steps=96,levels=48,inside=False):
        center=V(center); s=V(radii)
        def direction(t,u):
            a=2*math.pi*u
            return V([math.cos(t)*math.cos(a),math.sin(t),math.cos(t)*math.sin(a)])
        self.rings(name,mat,lambda t,u:center+s*direction(t,u),
                   lambda t,u:unit(direction(t,u)/s)*(-1 if inside else 1),
                   np.linspace(-math.pi/2,math.pi/2,levels+1),steps,inside)

    def area(self,center,u,v,rgb,aim):
        u=V(u);v=V(v);c=V(center)
        if np.dot(np.cross(u,v),V(aim)-c)<0: v=-v
        self.lights.append(dict(type="area",origin=(c-(u+v)*.5).tolist(),u=u.tolist(),v=v.tolist(),radiance=rgb))

    def point(self,p,intensity):
        self.lights.append(dict(type="point",position=list(p),intensity=intensity))

    def texture(self,name,srgb):
        s=np.asarray(srgb)
        if s.dtype!=np.uint8: s=np.rint(np.clip(s,0,255)).astype(np.uint8)
        h,w,_=s.shape
        with (self.assets/(name+".ppm")).open("w",encoding="ascii",newline="\n") as f:
            f.write(f"P3\n{w} {h}\n255\n")
            np.savetxt(f,s.reshape(h,-1),fmt="%d")
        self.materials[name]=dict(type="diffuse",texture=f"assets/{name}.ppm")

    def save(self):
        objects=[]
        for (name,mat),tris in self.mesh.items():
            assert mat in self.materials,mat
            tables=[{}, {}, {}]; faces=[]
            def idx(table,value):
                key=tuple(round(float(x),7) for x in value)
                return table.setdefault(key,len(table)+1)
            for tri in tris:
                verts=[]
                for p,n,uv in tri:
                    v=idx(tables[0],p); t=idx(tables[1],uv)
                    verts.append(f"{v}/{t}/{idx(tables[2],n)}" if n is not None else f"{v}/{t}")
                faces.append("f "+" ".join(verts))
            obj=f"{name}__{mat}.obj"
            with (self.assets/obj).open("w",encoding="ascii",newline="\n") as f:
                for prefix,table in zip(["v","vt","vn"],tables):
                    for row in table: f.write(prefix+" "+" ".join(f"{x:.8g}" for x in row)+"\n")
                f.write("\n".join(faces)+"\n")
            objects.append(dict(mesh=f"assets/{obj}",material=mat,position=[0,0,0]))
        (self.root/(self.name+".json")).write_text(json.dumps(dict(
            film=dict(width=1920,height=1080),camera=self.cam.spec,materials=self.materials,
            objects=objects,lights=self.lights),indent=2)+"\n",encoding="utf-8")

def turn(scene,name,mat,shape,origin,axis=(0,1,0),steps=80,extra=0,skip=None):
    # Each station stores a longitudinal coordinate and a radius.
    origin=V(origin);axis=unit(axis)
    e=unit(np.cross(axis,(0,0,1))) if abs(axis[2])<.94 else unit(np.cross(axis,(1,0,0)))
    k=unit(np.cross(e,axis))
    aa=np.arange(len(shape),dtype=float)
    s=np.array(shape)
    def getpoint(t,u):
        i=int(t);a,r=s[i]
        radial=e*math.cos(2*math.pi*u)+k*math.sin(2*math.pi*u)
        return origin+axis*a+radial*max(0,r+(extra if r>0 else 0))
    def normal(t,u):
        i=int(t)
        d=s[min(len(s)-1,i+1)]-s[max(0,i-1)]
        radial=e*math.cos(2*math.pi*u)+k*math.sin(2*math.pi*u)
        return unit(radial*d[0]-axis*d[1])
    scene.rings(name,mat,getpoint,normal,aa,steps,skip=skip)

