"""Build the moon-gate courtyard as standalone triangular OBJ meshes and a renderer scene."""
from pathlib import Path
from collections import defaultdict
import json
import math
import random
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
ASSETS.mkdir(exist_ok=True)
F = 1296.0
ALBEDO_SCALE = .25
REBUILD_TEXTURES = True
parts = defaultdict(list)
bindings = {}
materials = {}
lights = []
rng = random.Random(74)


def texture(name, base, strength, kind):
    dest = ASSETS / (name + ".ppm")
    if dest.exists() and not REBUILD_TEXTURES:
        return
    seed = sum((i + 1)*ord(c) for i, c in enumerate(name))
    gen = np.random.default_rng(seed)
    n = 512
    def noise(w, h):
        values = gen.normal(0, 1, (h, w)).astype("float32")
        return np.array(Image.fromarray(values).resize((n,n), Image.Resampling.BICUBIC))
    coarse = noise(11,11)
    middle = noise(64,64)
    fine = noise(n,n)
    field = .23*coarse + .32*middle + .45*fine
    if kind == "stone":
        field += .23*noise(22,85) + .28*(np.maximum(0,fine-1.1)**1.4)
    if kind == "wood":
        field = .40*noise(220,5) + .33*noise(80,12) + .17*fine
    if kind == "paint":
        field = .25*noise(18,7) + .25*fine
    srgb = np.clip(np.array(base)[None,None,:]*(1 + strength*field[:,:,None])/255, .004, .995)
    linear = np.where(srgb <= .04045, srgb/12.92, ((srgb+.055)/1.055)**2.4) * ALBEDO_SCALE
    if kind == "limed_reveal":
        # A lighter lime finish wraps the worn inner edge on the passage side.
        start = math.asin(-2.025/2.208)
        angle = np.linspace(start, math.pi-start, n)
        mix = np.clip((angle-2.66)/.50, 0, 1)
        mix = mix*mix*(3-2*mix)
        linear *= (1+3.5*mix)[None,:,None]
    rgb = np.uint8(np.rint(255*np.where(linear < .0031308,12.92*linear,1.055*linear**(1/2.4)-.055)))
    with dest.open("w",encoding="ascii",newline="\n") as out:
        out.write(f"P3\n{n} {n}\n255\n")
        np.savetxt(out,rgb.reshape(n,-1),fmt="%d")


def face(name, mat, pts, uv=None, normals=None):
    bindings[name] = mat
    if uv is None:
        normal = abs(np.cross(np.subtract(pts[1],pts[0]),np.subtract(pts[2],pts[0])))
        axes = [(2,1),(0,2),(0,1)][int(np.argmax(normal))]
        uv = [(p[axes[0]]*.64,p[axes[1]]*.64) for p in pts]
    for i in range(1,len(pts)-1):
        ids = [0,i,i+1]
        a,b,c = (np.array(pts[j]) for j in ids)
        if np.linalg.norm(np.cross(b-a,c-a)) > 1e-9:
            parts[name].append([(pts[j],uv[j],normals[j] if normals is not None else None) for j in ids])


def box(name,mat,x0,x1,y0,y1,z0,z1):
    corners=[(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),
             (x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)]
    for ids in [(0,3,2,1),(4,5,6,7),(0,4,7,3),(1,2,6,5),(3,7,6,2),(0,1,5,4)]:
        face(name,mat,[corners[i] for i in ids])


def lathe(name,mat,x,z,profile,n=80):
    for (y0,r0),(y1,r1) in zip(profile, profile[1:]):
        for j in range(n):
            p=[]; uv=[]; normals=[]
            for k,y,r in [(j,y0,r0),(j,y1,r1),(j+1,y1,r1),(j+1,y0,r0)]:
                a=2*math.pi*k/n
                p.append((x+r*math.cos(a),y,z+r*math.sin(a)))
                uv.append((k/n*2,y*.6))
                normals.append(((y1-y0)*math.cos(a),r0-r1,(y1-y0)*math.sin(a)))
            face(name,mat,p,uv,normals)


def moon_gate():
    cx,cy,rx,ry=-1.01,2.025,2.0926,2.208
    # Sweep only the visible part of the ellipse. The passage opens onto the paving.
    corner=math.asin(-cy/ry)
    angles=np.linspace(corner,math.pi-corner,221)
    ring=[(cx+rx*math.cos(a),max(0,cy+ry*math.sin(a))) for a in angles]
    xs=sorted(set([cx-rx,cx+rx,cx-rx-8,4.75]+[round(x,8) for x,y in ring]))
    def upper_lower(x):
        c=math.sqrt(max(0,1-((x-cx)/rx)**2))
        return cy+ry*c, max(0,cy-ry*c)
    for z in [0,-.52]:
        for a,b in zip(xs,xs[1:]):
            if b-a < 1e-7: continue
            if b<=cx-rx+1e-8 or a>=cx+rx-1e-8:
                face("gate_faces","ochre",[(a,0,z),(b,0,z),(b,5.65,z),(a,5.65,z)])
            else:
                ua,la=upper_lower(a); ub,lb=upper_lower(b)
                face("gate_faces","ochre",[(a,ua,z),(b,ub,z),(b,5.65,z),(a,5.65,z)])
                if la>.00001 or lb>.00001:
                    face("gate_faces","ochre",[(a,0,z),(b,0,z),(b,lb,z),(a,la,z)])
    for j,((xa,ya),(xb,yb)) in enumerate(zip(ring,ring[1:])):
        p=[(xa,ya,0),(xb,yb,0),(xb,yb,-.52),(xa,ya,-.52)]
        ns=[(-math.cos(angles[k])/rx,-math.sin(angles[k])/ry,0) for k in (j,j+1,j+1,j)]
        face("gate_reveal","reveal",p,[((angles[k]-corner)/(math.pi-2*corner)*.998+.001,t) for k,t in [(j,.002),(j+1,.002),(j+1,.998),(j,.998)]],ns)


def pavers():
    box("paving_bed","grout",-13,13,-.10,-.014,-19,8)
    # Individually bevel the top edges. UV offsets vary from slab to slab.
    z=-18
    while z<8:
        depth=rng.uniform(.65,.91)
        x=-13+rng.uniform(-1.4,0)
        while x<13:
            w=rng.uniform(1.07,1.76)
            if max(abs(x),abs(z)*.51)<12:
                a,b=x+.0018,x+w-.0018; c,d=z+.0018,z+depth-.0018
                h=rng.uniform(-.002,.001); bevel=.0045
                ox,oz=rng.uniform(0,9),rng.uniform(0,9)
                top=[(a+bevel,h,c+bevel),(a+bevel,h,d-bevel),(b-bevel,h,d-bevel),(b-bevel,h,c+bevel)]
                bottom=[(a,h-.007,c),(a,h-.007,d),(b,h-.007,d),(b,h-.007,c)]
                uv=lambda ps: [(v[0]*.85+ox,v[2]*.85+oz) for v in ps]
                face("paving","paving",top,uv(top))
                for j in range(4):
                    pts=[bottom[j],top[j],top[(j+1)%4],bottom[(j+1)%4]]
                    face("paving","paving",pts,uv(pts))
            x+=w
        z+=depth


def courtyard():
    box("rear_plaster","sage",-3.76,8.9,0,5.22,-7.55,-7.15)
    box("rear_skirt","skirting",-3.79,8.93,.002,.195,-7.56,-7.12)
    # Angled boundary wall receding beyond the left passage.
    a,b=(-7.80,-11.90),(-5.05,-20.20)
    def boundary(name,mat,lo,hi,front):
        ax,az=a; bx,bz=b
        p=[(ax,lo,az+front),(bx,lo,bz+front),(bx,hi,bz+front),(ax,hi,az+front)]
        q=[(x-.28,y,z-.10) for x,y,z in p]
        face(name,mat,p);face(name,mat,q)
        for i in range(4):
            face(name,mat,[p[i],p[(i+1)%4],q[(i+1)%4],q[i]])
    box("passage_return","passage",-12.1,-7.79,0,4.78,-12.20,-11.91)
    box("passage_return_cap","limestone",-12.1,-7.79,4.76,4.89,-12.21,-11.90)
    box("passage_return_skirt","skirting",-12.1,-7.79,0,.19,-12.21,-11.89)
    boundary("passage_wall","passage",0,4.78,0)
    boundary("passage_cap","limestone",4.76,4.89,.018)
    boundary("passage_skirt","skirting",0,.19,.022)
    # Vermilion column turns on a carved two-roll limestone plinth.
    x,z=-3.62,-6.03
    lathe("column_plinth","limestone",x,z,[(0,.350),(.025,.367),(.085,.365),(.118,.331),
          (.135,.292),(.155,.302),(.18,.327),(.225,.341),(.257,.331),(.291,.297),(.319,.269)])
    lathe("lacquer_column","cinnabar",x,z,[(.314,.273),(.345,.273),(4.92,.273),(5.03,.306)])
    # A thin easing on the front lip catches the light without a black outline.
    box("bench_feet","granite",-1.50,-1.17,0,.69,-6.98,-6.58)
    box("bench_feet","granite",1.00,1.35,0,.69,-6.98,-6.58)
    box("bench_seat","granite",-1.59,1.45,.686,.875,-7.04,-6.49)
    box("lintel","timber",-3.38,7.3,5.02,5.24,-7.45,-6.64)
    box("column_header","timber",-7.2,-3.38,4.92,5.22,-7.38,-5.88)
    for i in range(14):
        x=-7.3+i*.63
        box("cedar_rafters","timber",x,x+.255,5.18,5.44,-7.5,-2.25)
    box("rear_crossbeam","timber",-7.3,6.0,5.42,5.62,-7.55,-7.22)


def screen(name,height,z0,z1,shade_ranges,slope):
    # q = x - y * (Lx/Ly) is constant along a sun ray. The widths below are
    # measured on the receiving plane; all stripes are cast by actual solids.
    for q0,q1 in shade_ranges:
        box(name,"screen_wood",q0+height*slope,q1+height*slope,height,height+.035,z0,z1)


def illumination():
    slope=1.82
    screen("outer_louvres",6.3,-.25,8.0,[(-28,-5.35),(-4.62,-4.21),(-3.48,-3.03),(-2.32,-1.91)],slope)
    screen("court_louvres",10.7,-5.0,1.9,[(-30,-7.80),(-7.16,-6.58),(-5.96,-5.38),(-4.75,-4.18),(-3.55,26)],slope)
    face("west_sun_screen","screen_wood",[(11,y,z) for y,z in [(-1,2.65),(16,6.13),(16,16),(-1,16)]])
    box("forecourt_sill_screen","screen_wood",-3,50,1,11.5,8,8.08)
    box("lane_shade","screen_wood",4.85,20,9.4,9.48,-22,-4.8)
    face("lane_scrim","shade_cloth",[(x,9.42,z) for x,z in [(-2,-22),(-2,-4.8),(4.85,-4.8),(4.85,-22)]])
    box("side_pier","screen_wood",3.95,4.03,3.64,10.3,-3.01,-2.55)
    # Finite distant area source produces a small, controllable solar penumbra.
    direction=np.array([1.,1/slope,.39]); direction/=np.linalg.norm(direction)
    dist=240.;size=5.0
    center=direction*dist + np.array([0,2,-2])
    # A distant canopy softens the transition to shade on the right of the facade.
    cutoff_height = 39
    receiver = np.array([2.93,1.53,0])
    shadow_edge = receiver + (center-receiver)*(cutoff_height-receiver[1])/(center[1]-receiver[1])
    box("far_canopy","screen_wood",shadow_edge[0],shadow_edge[0]+42,cutoff_height,cutoff_height+.04,shadow_edge[2]-3.4,shadow_edge[2]+9)
    # The side gallery projects short, oblique stripes across the paving.
    for t0,t1 in [(-6.75,-6.27),(-5.60,-5.13),(-4.55,-4.05),(-3.50,-3.02),(-2.53,-2.1)]:
        ends = (4.25,12.5)
        pts = [(x,4.55,t+.36*x+.25) for x,t in [(ends[0],t0),(ends[0],t1),(ends[1],t1),(ends[1],t0)]]
        face("gallery_shades","screen_wood",pts)
    u=np.cross(direction,[0,1,0]); u=u/np.linalg.norm(u)*size
    v=np.cross(u/size,direction)*size
    omega=(size/dist)**2
    sun_rgb=np.array([10.5,3.18,1.62])*math.pi/(omega*direction[2])
    lights.append(dict(type="area",origin=(center-(u+v)/2).tolist(),u=u.tolist(),v=v.tolist(),radiance=(sun_rgb/ALBEDO_SCALE).tolist()))
    lights.append(dict(type="point",position=[-5.0,6.6,-9.0],intensity=[525,510,408]))
    # Open-sky fill in the forecourt and the shaded colonnade.
    lights.append(dict(type="area",origin=[-3.3,1.25,7.4],u=[0,4.4,0],v=[5.0,0,0],radiance=[39,38,44]))
    # A warm return from the side of the entry catches the cut edge of the arch.
    lights.append(dict(type="area",origin=[1.45,.45,-1.05],u=[.8,0,.6],v=[0,1.65,0],radiance=[245,198,129]))
    lights.append(dict(type="point",position=[-1.45,3.45,-3.4],intensity=[62,66,59]))
    # The sky beyond the corridor is a lightly graded set of distant strips.
    for j in range(64):
        y=-5+j*.55
        t=min(1,max(0,(y-1)/20))
        rgb=[2.75-2.43*t,3.05-2.25*t,3.4-1.94*t]
        mat=f"sky_{j:02d}"; materials[mat]=dict(type="emissive",color=rgb)
        face(mat,mat,[(-65,y,-41),(65,y,-41),(65,y+.55,-41),(-65,y+.55,-41)])


def write_scene():
    objects=[]
    for name,tris in parts.items():
        obj=ASSETS/(name+".obj")
        # Each face references separate OBJ position/UV/normal streams.
        positions={}; texcoords={}; normals={}; faces=[]
        def idx(table,vec):
            vec=tuple(round(float(v),8) for v in vec)
            return table.setdefault(vec,len(table)+1)
        for tri in tris:
            line=[]
            for p,uv,n in tri:
                token=f"{idx(positions,p)}/{idx(texcoords,uv)}"
                if n is not None: token+=f"/{idx(normals,n)}"
                line.append(token)
            faces.append("f "+" ".join(line))
        with obj.open("w",encoding="ascii",newline="\n") as out:
            for label,table in [("v",positions),("vt",texcoords),("vn",normals)]:
                for entry in table: out.write(label+" "+" ".join(f"{v:.8g}" for v in entry)+"\n")
            out.write("\n".join(faces)+"\n")
        objects.append(dict(mesh="assets/"+obj.name,position=[0,0,0],material=bindings[name]))
    scene=dict(film=dict(width=1920,height=1080),
        camera=dict(position=[0,2,6],target=[0,2,0],fov_degrees=math.degrees(2*math.atan(512/F))),
        materials=materials,objects=objects,lights=lights)
    (ROOT/"moon_gate.json").write_text(json.dumps(scene,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    for name,base,grain,kind in [
        ("reveal",(177,133,91),.12,"limed_reveal"),("ochre",(194,146,96),.13,"plaster"),("sage",(120,138,110),.095,"plaster"),
        ("passage",(119,133,112),.09,"plaster"),("limestone",(181,164,140),.13,"stone"),
        ("skirting",(135,131,114),.12,"stone"),("granite",(157,147,137),.17,"stone"),
        ("paving",(156,143,129),.16,"stone"),("cinnabar",(151,47,30),.10,"paint"),
        ("timber",(88,62,43),.25,"wood")]:
        texture(name,base,grain,kind)
        materials[name]=dict(type="diffuse",texture=f"assets/{name}.ppm")
    materials["grout"]=dict(type="diffuse",color=[.04,.038,.035])
    materials["shade_cloth"]=dict(type="diffuse",color=[.025,.023,.019],opacity=.90)
    materials["screen_wood"]=dict(type="diffuse",color=[.012,.01,.009])
    moon_gate(); pavers(); courtyard(); illumination(); write_scene()

