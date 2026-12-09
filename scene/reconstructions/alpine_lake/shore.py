"""Continuous southeast beach and a solid wayside chapel. Material UVs use metres."""
import math
import random
from collections import defaultdict

import numpy as np
from PIL import Image, ImageDraw

from common import srgb_encode, water_depth, world_at, write_p3


class Mesh:
    def __init__(self):
        self.parts = defaultdict(lambda: ([], [], {}))

    def face(self, name, points, uv=None):
        p = np.asarray(points, dtype=float)
        if uv is None:
            axis = p[1] - p[0]
            axis /= np.linalg.norm(axis)
            normal = np.cross(axis, p[2]-p[0])
            if np.linalg.norm(normal) < 1e-12:
                return
            side = np.cross(normal/np.linalg.norm(normal), axis)
            uv = [(v @ axis, v @ side) for v in p]
        verts, faces, ids = self.parts[name]
        indices = []
        for xyz, tex in zip(p, uv):
            key = tuple(np.round([*xyz, *tex], 7))
            if key not in ids:
                ids[key] = len(verts)+1
                verts.append(key)
            indices.append(ids[key])
        for a, b in zip(range(1, len(p)-1), range(2, len(p))):
            if np.linalg.norm(np.cross(p[a]-p[0], p[b]-p[0])) > 1e-10:
                faces.append((indices[0], indices[a], indices[b]))

    def save(self, ctx):
        objects=[]
        for name,(verts, faces, _) in self.parts.items():
            file = name+".obj"
            with (ctx.assets/file).open("w",encoding="ascii",newline="\n") as out:
                out.writelines(f"v {x:.7f} {y:.7f} {z:.7f}\n" for x,y,z,u,v in verts)
                out.writelines(f"vt {u:.7f} {v:.7f}\n" for x,y,z,u,v in verts)
                if name == 'shore_bank_stone':
                    xyz=np.asarray(verts)[:,:3]
                    f=np.asarray(faces)-1
                    unique,ids=np.unique(xyz,axis=0,return_inverse=True)
                    normals=np.zeros_like(unique)
                    n=np.cross(xyz[f[:,1]]-xyz[f[:,0]],xyz[f[:,2]]-xyz[f[:,0]])
                    for j in range(3): np.add.at(normals,ids[f[:,j]],n)
                    normals/=np.maximum(1.e-15,np.linalg.norm(normals,axis=1)[:,None])
                    np.savetxt(out,normals[ids],fmt='vn %.7f %.7f %.7f')
                    out.writelines(f"f {a}/{a}/{a} {b}/{b}/{b} {c}/{c}/{c}\n" for a,b,c in faces)
                else:
                    out.writelines(f"f {a}/{a} {b}/{b} {c}/{c}\n" for a,b,c in faces)
            material = "lake_bottom" if name == "shore_submerged" else name
            objects.append(dict(mesh="assets/"+file, position=[0,0,0], material=material))
        return objects


def tiles(ctx):
    # Six reusable 128x128 material samples. None contains photographed objects.
    rng=np.random.default_rng(4827)
    yy, xx=np.indices((128,128))
    base = (np.sin(2*math.pi*(xx+2*yy)/128+1.3)
            + np.cos(2*math.pi*(3*xx-yy)/128+2.1)
            + .5*np.sin(2*math.pi*(6*xx+4*yy)/128))
    materials={}

    def save(name, rgb, gain):
        image=Image.fromarray(np.uint8(np.clip(rgb,0,254)))
        texture=ctx.write_texture(name+".ppm",image,gain=gain)
        materials[name]={"type":"diffuse","texture":texture,"texture_filter":"mipmap"}

    for name, color, sigma, gain in (
            ("shore_gravel",(104,113,127),9,3.80),
            ("shore_wet_gravel",(65,75,86),7,3.80),
            ("shore_earth",(68,65,48),8,4.65),
            ("shore_turf",(48,68,47),10,4.65),
            ("shore_chapel",(166,161,148),3,5.65)):
        noise=rng.normal(0,sigma,size=(128,128))+base*(sigma*.12)
        pixels=np.array(color)[None,None,:] + noise[:,:,None]*np.array([.98,1,.95])
        if "gravel" in name:
            # Embedded pebbles with a varied lithology, wrapping at tile edges.
            for _ in range(310):
                x,y=rng.integers(0,128,size=2)
                r=rng.uniform(.6,2.3)
                dx=(xx-x+64)%128-64
                dy=(yy-y+64)%128-64
                region=(dx*dx+1.6*dy*dy)<r*r
                tone=rng.uniform(-25,30)
                pixels[region] += tone
        save(name,pixels,gain)

    noise=rng.normal(0,3,(128,128))
    row=yy//16
    column=(xx+16*(row%2))//32
    tile_tones=rng.uniform(-9,8,(8,4))
    slate=tile_tones[row,column%4]+noise
    slate[(yy%16)<1] -= 21
    slate[((xx+16*(row%2))%32)<1] -= 13
    save("shore_slate",np.array([72,84,108])+slate[:,:,None],5.5)
    for name,col in {
            "shore_shingles_edge":[.027,.034,.050],"shore_plinth":[.095,.09,.083],
            "shore_window":[.009,.014,.018],"shore_wood":[.047,.030,.022],
            "shore_brass":[.28,.19,.057],"shore_rock":[.072,.080,.099],
            "shore_pale_rock":[.13,.14,.155],"shore_herb":[.018,.047,.015],
            "shore_blades":[.035,.071,.023]}.items():
        materials[name]={"type":"diffuse","color":col}
    materials.update(beach_materials(ctx))
    return materials


def beach_materials(ctx):
    # One 5.8-m stretch of loose gravel. U wraps along the beach, V measures
    # distance inland from the water. Grains and sediment are generated locally.
    rng=np.random.default_rng(68104)
    w,h=896,640
    yy,xx=np.mgrid[:h,:w]
    u=(xx+.5)/w
    d=(yy+.5)*4/h-.18
    sin=np.sin
    bar=.16+.072*sin(math.tau*u*2)+.036*sin(math.tau*u*5+.7)
    pale=.45*np.exp(-((d-bar)/.17)**2)
    silt=.27*np.exp(-((d-(.57+.23*sin(math.tau*u)))/.30)**2)
    mottling=(.08*sin(math.tau*(2*u+d*.91))+.046*sin(math.tau*(5*u-d*1.9))+
              .04*sin(math.tau*(11*u+d*3.4)))
    tone=1+pale-silt+mottling+rng.normal(0,.105,(h,w))
    # Pebbles of several limestone and slate tones sit in the finer matrix.
    # Wrap stamped clasts across the lengthwise seam.
    for _ in range(46000):
        x,y=rng.integers(w),rng.integers(h)
        r=rng.uniform(.8,3.0) if rng.random()<.96 else rng.uniform(3.,4.5)
        dx=np.arange(-math.ceil(r*1.5),math.ceil(r*1.5)+1)
        dy=dx[:,None]
        skew=rng.uniform(-.7,.7)
        disk=((dx+skew*dy)**2+(dy*rng.uniform(1,1.7))**2)<r*r
        iy,ix=np.nonzero(disk)
        sample_y=(y+dx[iy])%h; sample_x=(x+dx[ix])%w
        tone[sample_y,sample_x]*=rng.uniform(.40,1.55)*(1+.13*dx[iy]/r)
    color=tone[:,:,None]*np.array([.162,.177,.176])
    write_p3(ctx.assets/'shore_beach_gravel.ppm',
             np.rint(255*srgb_encode(np.clip(color,0,1))).astype(np.uint8))
    mats={'shore_beach_gravel':{'type':'diffuse','texture':'assets/shore_beach_gravel.ppm',
                                'texture_filter':'mipmap'}}
    # A damp, moss-flecked mineral surface at a 28 cm scale. Wrapped fields
    # supply broad weathering patches, with small exposed light mineral grains.
    n=256
    def flecks(cells):
        pad=np.tile(rng.uniform(-1,1,(cells,cells)).astype('float32'),(3,3))
        full=Image.fromarray(pad).resize((3*n,3*n),Image.Resampling.BICUBIC)
        return np.asarray(full)[n:2*n,n:2*n]
    weather=flecks(8)
    moss=np.clip((weather+.42*flecks(29)-.36)*2.3,0,1)
    grain=.47*flecks(35)+.24*flecks(87)+rng.normal(0,.17,(n,n))
    stone=np.array([.021,.026,.026])*(1+.45*weather+grain)[:,:,None]
    stone=stone*(1-moss[:,:,None])+np.array([.024,.054,.024])*moss[:,:,None]
    stone+=np.maximum(0,grain-.31)[:,:,None]*np.array([.10,.105,.095])
    write_p3(ctx.assets/'shore_weathered_stone.ppm',
             np.rint(255*srgb_encode(np.clip(stone,0,1))).astype(np.uint8))
    mats['shore_bank_stone']={'type':'diffuse','texture':'assets/shore_weathered_stone.ppm',
                              'texture_filter':'mipmap'}
    for name,color in {'shore_shingle_gray':[.105,.118,.126],
                       'shore_shingle_light':[.207,.206,.193],
                       'shore_lichen':[.041,.061,.038],
                       'shore_root_soil':[.015,.018,.010],
                       'shore_grass_green':[.014,.088,.018],
                       'shore_grass_tip':[.047,.145,.027]}.items():
        mats[name]={'type':'diffuse','color':color}
    return mats


def turf_edge(s):
    # Distance inland from the waterline to the toe of the grassy bank in metres.
    d=np.interp(s,[36,39.5,40.9,41.6,42.1,42.5,42.9,43.2,43.6,44,45,46.5,49],
                [3.5,2.85,2.27,1.98,1.85,1.76,1.64,1.51,1.39,1.26,1.37,1.93,2.7])
    bank_toe=.16*max(0,min(1,s-39.5,46-s))
    return d-bank_toe+.035*math.sin(6.5*s)+.019*math.sin(17.2*s)


def shoreline():
    # Surveyed profile of the visible margin + metric control points to the rear
    # and around the east cove. Tangent always points from southwest to northeast.
    screen=[(830,1312),(950,1279),(1025,1264),(1100,1248),(1200,1232),
            (1300,1212),(1400,1193),(1500,1173),(1600,1147),(1700,1127),
            (1800,1112),(1919,1088),(2050,1059)]
    center=[(p[0],p[2]) for x,y in screen for p in [world_at(x,y,water_depth(y))]]
    controls=[(-28,20),(-23,13),(-17,9),(-12,6),(-8,3.5),(-5,-.7),(-3,-3.7)]
    controls+=center+[(10,-11),(14,-13.5),(19,-18),(24,-25),(28,-31),
                      (32,-39),(36,-48),(39,-59),(40.1,-69),(40.5,-81),
                      (40.6,-91),(43,-101),(48,-109),(55,-118)]
    stations=[]
    for i,(a,b) in enumerate(zip(controls,controls[1:])):
        a,b=np.asarray(a),np.asarray(b)
        count=max(1,math.ceil(np.linalg.norm(b-a)/.8))
        for j in range(count):
            xy=a+(b-a)*j/count
            stations.append(xy)
    stations.append(np.array(controls[-1]))
    tangents=np.gradient(np.array(stations),axis=0)
    tangents/=np.linalg.norm(tangents,axis=1)[:,None]
    normals=np.stack([-tangents[:,1],tangents[:,0]],axis=1)
    pad=np.r_[0,np.cumsum(np.linalg.norm(np.diff(stations,axis=0),axis=1))]
    return np.array(stations),normals,pad


def bank(ctx, mesh):
    from water import bed_uv, bottom_depth
    stations,normals,dist=shoreline()
    # Resolve centimetre-scale irregularities along the accessible gravel bar.
    survey=np.unique(np.r_[dist,np.arange(35,50,.074)])
    stations=np.column_stack([np.interp(survey,dist,axis) for axis in stations.T])
    normals=np.column_stack([np.interp(survey,dist,axis) for axis in normals.T])
    normals/=np.linalg.norm(normals,axis=1)[:,None]
    dist=survey
    bands=[-2.5,-1.85,-1.5,-1.25,-1.0,-.8,-.6,-.4,-.22,-.10,0,.065,.17,.38,.75,1.2,1.75,2.5,3.6,4.8,
           6.5,8.2,11,15,19,24]

    def sample(i,d):
        edge,n=stations[i],normals[i]
        x,z=edge+n*d
        rise=min(d*.17, .85+max(d-5,0)*.045) if d>0 else .37*d
        rugged=.065*math.sin(.6*x+.3*z)+.035*math.sin(x*1.19-z*.94)
        h=rise+min(1,abs(d)*.6)*rugged
        s=dist[i]
        local=max(0,min(1,(s-35)/2,(50-s)/2))
        if local:
            # A low root bench rises behind the shingle. The swash leaves a
            # scalloped waterline, with shallower ripples on the dry gravel.
            wave=.0044*math.sin(s*9.1+d*4.2)+.0026*math.cos(s*18.9-d*8.5)
            bench=min(1,max(0,(d-turf_edge(s)+.035)/.30))
            h+=local*(wave*math.exp(-max(0,-d)*7)+bench*.10)
        if d < 0:
            # Join the real lake bed before the skirt ends. The inner edge
            # lies 28 cm below it; the two surfaces share their texture frame.
            radius=-d
            t=min(1.,radius/.90)
            blend=t*t*(3.-2.*t)
            clearance=np.clip((1.12-radius)*.205, -.29,.075)
            floor=-float(bottom_depth(x,-z))+clearance
            h=(1.-blend)*h+blend*floor
        # At the foot of the chapel a small, grassy terrace meets the stone plinth.
        hill=.92*math.exp(-((x-45.5)/5.3)**2-((z+90)/6.5)**2)
        return np.array([x,h+hill*min(1,max(0,d/2)),z])

    def ground_mat(i,d):
        if d<0:
            return "shore_submerged"
        if 35<dist[i]<50:
            if d<2.5: return "shore_beach_gravel"
            if d<4.8: return "shore_root_soil"
        if d<.075:
            return "shore_wet_gravel"
        if d<2.5:
            return "shore_gravel"
        if d<4.8:
            return "shore_earth"
        return "shore_turf"

    def warp(i,d):
        fade=min(1,max(0,(d-.4)*.40))*min(1,max(0,(17-d)*.2))
        original=d+fade*(1.05*math.sin(dist[i]*.18)+.48*math.sin(dist[i]*.62))
        s=dist[i]
        w=max(0,min(1,(s-35)/2,(50-s)/2))
        if d<=0 or not w: return original
        toe=turf_edge(s)
        revised=np.interp(d,[0,.17,2.5,4.8,8.2,24],[0,.17,toe,toe+.22,6.9,24])
        return (1-w)*original+w*revised
    grid=[[sample(i,warp(i,d)) for d in bands] for i in range(len(stations))]
    for i in range(len(stations)-1):
        for j,d in enumerate(bands[:-1]):
            p=[grid[i][j],grid[i][j+1],grid[i+1][j+1],grid[i+1][j]]
            name=ground_mat(i,(d+bands[j+1])*.5)
            # Oblique toroidal tile alignment; clast size independent of the camera.
            if name == "shore_submerged":
                uv=[bed_uv(v[0],v[2]) for v in p]
            elif name == "shore_beach_gravel":
                uv=[(dist[k]/5.8,1-(warp(k,v)+.18)/4)
                    for k,v in ((i,d),(i,bands[j+1]),(i+1,bands[j+1]),(i+1,d))]
            else:
                uv=[((v[0]+v[2]*.27)/.76,(v[2]-v[0]*.27)/.76) for v in p]
            mesh.face(name,p,uv)

    def beach_point(s,d):
        i=int(np.clip(np.searchsorted(dist,s)-1,0,len(dist)-2))
        t=(s-dist[i])/(dist[i+1]-dist[i])
        return (1-t)*sample(i,d)+t*sample(i+1,d)
    beach_details(mesh,beach_point)
    rng=random.Random(91313)
    for _ in range(1500):
        s=rng.uniform(0,dist[-1])
        i=min(len(dist)-2,max(0,int(np.searchsorted(dist,s))-1))
        blend=(s-dist[i])/(dist[i+1]-dist[i])
        d=rng.uniform(-.3,7)
        p=(1-blend)*sample(i,d)+blend*sample(i+1,d)
        r=rng.uniform(.022,.14)
        if rng.random()<.10: r*=rng.uniform(1.7,3.1)
        # Fine gravel in the photographed walking strip, larger erratic clasts farther out.
        if -9<p[2]<-4 and -.8<p[0]<6 and 0<d<2: r*=.4
        name=rng.choice(["shore_rock","shore_rock","shore_pale_rock"])
        n=6
        offset=rng.random()*6
        ring=[]
        for j in range(n):
            a=offset+j*2*math.pi/n
            ring.append(p+np.array([r*math.cos(a),-.015,r*.74*math.sin(a)])*rng.uniform(.82,1.18))
        upper=[p+(v-p)*.69+[r*.07,r*.41,-r*.05] for v in ring]
        apex=p+np.array([r*.1,r*.49,-r*.07])
        for j in range(n):
            k=(j+1)%n
            mesh.face(name,[ring[j],upper[j],upper[k],ring[k]])
            mesh.face(name,[upper[j],apex,upper[k]])
    for _ in range(1100):
        s=rng.uniform(0,dist[-1])
        i=min(len(dist)-2,max(0,int(np.searchsorted(dist,s))-1))
        blend=(s-dist[i])/(dist[i+1]-dist[i])
        d=rng.uniform(2.7,15)
        p=(1-blend)*sample(i,d)+blend*sample(i+1,d)
        for j in range(rng.randrange(3,6)):
            angle=rng.random()*math.tau
            h=rng.uniform(.06,.21)
            w=rng.uniform(.004,.014)
            dx,dz=math.cos(angle),math.sin(angle)
            blade=p+np.array([rng.uniform(-.06,.06),-.016,rng.uniform(-.06,.06)])
            mesh.face(rng.choice(["shore_herb","shore_blades"]),
                      [blade+[-w*dz,0,w*dx],blade+[w*dz,0,-w*dx],blade+[.43*h*dx,h,.43*h*dz]])


def beach_details(mesh,point):
    rng=random.Random(703185)

    def clast(center,long,wide,high,mat,lichen=False):
        # A buried lower ring, broken shoulders and an asymmetric weathered top.
        count=rng.randrange(6,10)
        azimuth=rng.uniform(0,math.tau)
        ca,sa=math.cos(azimuth),math.sin(azimuth)
        bottom=[]; top=[]
        for j in range(count):
            a=math.tau*(j+rng.uniform(-.16,.16))/count
            radius=rng.uniform(.81,1.15)
            x,z=long*radius*math.cos(a),wide*radius*math.sin(a)
            offset=np.array([x*ca-z*sa,0,x*sa+z*ca])
            bottom.append(center+offset+[0,-.30*high,0])
            top.append(center+offset*rng.uniform(.66,.88)+[0,rng.uniform(.43,.84)*high,0])
        cap=center+np.array([.08*long,high,-.08*wide])
        for j in range(count):
            k=(j+1)%count
            mesh.face(mat,[bottom[j],top[j],top[k],bottom[k]])
            patch='shore_lichen' if lichen and rng.random()<.14 else mat
            mesh.face(patch,[top[j],cap,top[k]])

    def weathered_rock(center,r):
        # Rounded fractures and a partly buried base. Adjacent height bands
        # follow the same major fractures, with some smaller chipped edges.
        sides=18
        phase=rng.uniform(0,math.tau)
        angles=[math.tau*(j+rng.uniform(-.16,.16))/sides for j in range(sides)]
        radii=[rng.uniform(.86,1.12) for _ in angles]
        lean=rng.uniform(-.24,.24)
        topo=[rng.uniform(-.09,.09) for _ in angles]
        height=r*rng.uniform(.49,.70)
        rings=[]
        for level,span in ((-.35,.79),(.04,1.0),(.31,.98),(.60,.85),(.82,.64),(.95,.35)):
            ring=[]
            for a,rad,ridge in zip(angles,radii,topo):
                w=r*span*rad*rng.uniform(.95,1.05)
                x=w*math.cos(a)+r*lean*level
                z=.75*w*math.sin(a)
                y=height*(level+ridge+rng.uniform(-.045,.045))
                ring.append(center+[x*math.cos(phase)-z*math.sin(phase),y,
                                    x*math.sin(phase)+z*math.cos(phase)])
            rings.append(ring)
        def surface(points):
            uv=[((x+.36*y)/.28,(z+.61*y)/.28) for x,y,z in points]
            mesh.face('shore_bank_stone',points,uv)
        for lo,hi in zip(rings,rings[1:]):
            for j in range(sides):
                k=(j+1)%sides
                surface([lo[j],hi[j],hi[k],lo[k]])
        cap=center+[r*lean*math.cos(phase),height*1.02,r*lean*math.sin(phase)]
        for j in range(sides):
            surface([rings[-1][j],cap,rings[-1][(j+1)%sides]])

    # Loose gravel is millimetres to centimetres high. Most of the fine grains
    # live in the local material; the larger clasts interrupt the water's edge.
    for _ in range(1150):
        s=rng.uniform(35.7,49.2)
        d=rng.uniform(-.09,turf_edge(s))
        r=rng.uniform(.006,.023)
        p=point(s,d)
        clast(p,r,r*rng.uniform(.51,.87),r*rng.uniform(.28,.52),
              rng.choice(('shore_shingle_gray','shore_shingle_gray','shore_shingle_light')))

    # Loose blocks at the eroded turf margin; a short outcrop breaks through
    # the grass on the right of the original camera. All sizes are in metres.
    for s,d,r in [(41.18,2.22,.11),(41.48,2.19,.13),(42.32,1.70,.16),
                  (42.47,1.64,.18),(42.63,1.64,.19),(42.82,1.57,.15),
                  (42.98,1.62,.23),(43.12,1.55,.18),(43.34,1.56,.17)]:
        weathered_rock(point(s,d),r*.90)
    for _ in range(105):
        s=rng.uniform(36.2,48.8)
        d=turf_edge(s)+rng.uniform(.09,1.48)
        r=rng.uniform(.033,.15)
        clast(point(s,d),r,r*rng.uniform(.55,.91),r*rng.uniform(.45,.91),
              'shore_bank_stone',True)

    for _ in range(1000):
        s=rng.uniform(35.9,49.1)
        d=turf_edge(s)+rng.uniform(-.036,1.35)
        center=point(s,d)
        height=rng.uniform(.044,.13)
        if 42.15<s<43.4 and d<turf_edge(s)+.3:
            height*=.55
        heading=rng.uniform(0,math.tau)
        for _ in range(rng.randrange(6,15)):
            a=heading+rng.uniform(-1.9,1.9)
            forward=np.array([math.cos(a),0,math.sin(a)])
            aside=np.array([-forward[2],0,forward[0]])
            foot=center+np.array([rng.uniform(-.031,.031),-.012,rng.uniform(-.031,.031)])
            h=height*rng.uniform(.68,1.35)
            w=rng.uniform(.003,.008)
            belly=foot+forward*(.28*h)+[0,.73*h,0]
            tip=foot+forward*(h*rng.uniform(.61,1.32))+[0,.86*h,0]
            mat=rng.choice(('shore_herb','shore_grass_green','shore_grass_green','shore_grass_tip'))
            mesh.face(mat,[foot-aside*w,belly-aside*w*.66,belly+aside*w*.66,foot+aside*w])
            mesh.face(mat,[belly-aside*w*.66,tip,belly+aside*w*.66])

    for s,d,h in ((41.57,1.93,.23),(41.62,1.97,.16),(43.78,1.58,.18)):
        foot=point(s,d)
        head=foot+[-.046,h,.014]
        for axis in ((.0024,0,0),(0,0,.0024)):
            a=np.array(axis)
            mesh.face('shore_herb',[foot-a,foot+a,head+a*.44,head-a*.44])
        clast(head,.009,.007,.021,'shore_herb')


def oriented_wall(mesh,a,b,rear,openings):
    # In a local wall frame build real openings, reveals, mullions and arch heads.
    a,b=np.asarray(a),np.asarray(b)
    axis=b-a; axis[1]=0
    length=np.linalg.norm(axis)
    axis/=length
    inward=np.array([-axis[2],0,axis[0]])
    if np.dot(rear-a,inward)<0: inward=-inward
    sill=.55
    def p(s,y,depth=0): return a+axis*s+[0,y-a[1],0]+inward*depth
    def tile(points): mesh.face("shore_chapel",points)
    def rect(s0,s1,y0,y1,depth=0,mat="shore_chapel"):
        if s1-s0>1e-6 and y1-y0>1e-6:
            mesh.face(mat,[p(s0,y0,depth),p(s1,y0,depth),p(s1,y1,depth),p(s0,y1,depth)])
    top=min(a[1],b[1])
    current=0.
    for fraction,base,height,width,door in openings:
        center=length*fraction
        half=width*.5
        left,right=center-half,center+half
        rect(current,left,sill,top)
        rect(left,right,sill,base)
        line=base+height-half
        outline=[(left,base),(left,line)]
        for j in range(9):
            angle=math.pi*(1-j/8)
            outline.append((center+half*math.cos(angle),line+half*math.sin(angle)))
        outline.append((right,base))
        curve=outline[2:-1]
        for (x0,y0),(x1,y1) in zip(curve,curve[1:]):
            tile([p(x0,y0),p(x1,y1),p(x1,top),p(x0,top)])
        # Recess doors/windows and connect the exterior to the interior face.
        mat="shore_wood" if door else "shore_window"
        mesh.face(mat,[p(x,y,.08) for x,y in [outline[0],*curve,outline[-1]]])
        path=[outline[0],*curve,outline[-1],outline[0]]
        for (x0,y0),(x1,y1) in zip(path,path[1:]):
            mesh.face("shore_plinth",[p(x0,y0),p(x1,y1),p(x1,y1,.08),p(x0,y0,.08)])
        if not door:
            rect(center-.009,center+.009,base,line+.5*half,.071,"shore_wood")
            rect(left,right,line-.012,line+.009,.071,"shore_wood")
        current=right
    rect(current,length,sill,top)
    if abs(a[1]-b[1])>.0001:
        mesh.face("shore_chapel",[p(0,top),p(length,top),a if a[1]>top else b])
    rect(0,length,.38,min(1.35,top),-.008,"shore_plinth")


def chapel(mesh):
    # World positions are recovered from roof corners, never from wall imagery.
    def q(x,y,d): return np.array(world_at(x,y,89+.33*(d-89)))
    a,b=q(1676,618,91),q(1714,617,86)
    c,d=q(1742,609,90.5),q(1712,609,95.5)
    r,s=q(1697,593,92.7),q(1731,592,87.7)
    ctr=(a+b+c+d)*.25
    main=[(a,b,[(.40,2,.58,.18,False),(.72,1.58,.98,.30,True),(.90,2,.57,.16,False)]),
          (b,c,[(.66,1.92,.56,.22,False)]),
          (c,d,[(.24,2,.64,.22,False),(.72,2,.64,.22,False)]),
          (d,a,[(.5,1.85,.52,.21,False)])]
    for start,end,openings in main:
        oriented_wall(mesh,start,end,ctr,openings)
    for points in ([b,c,s],[d,a,r]):
        mesh.face("shore_chapel",points)
    roof1,roof2=[a,b,s,r],[r,s,c,d]
    for side in (roof1,roof2):
        mesh.face("shore_slate",side)
    for start,end in [(a,b),(b,s),(s,c),(c,d),(d,r),(r,a),(r,s)]:
        mesh.face("shore_shingles_edge",[start,end,end+[0,-.065,0],start+[0,-.065,0]])

    # Annex and entrance porch with all four walls, enclosed gables, both roof pitches.
    def wing(corners,ridge,door=False):
        aa,bb,cc,dd=corners
        rr,ss=ridge
        center=sum(corners)/4
        for i,(u,v) in enumerate(zip(corners,corners[1:]+corners[:1])):
            is_door=door and i==1
            height=min(u[1],v[1])
            openings=[(.50,max(.65,height-1.08),.88,.32,True)] if is_door else []
            if not is_door and np.linalg.norm(u-v)>.65:
                openings=[(.52,height-.65,.46,.16,False)]
            oriented_wall(mesh,u,v,center,openings)
        for tri in ([aa,dd,rr],[bb,cc,ss]): mesh.face("shore_chapel",tri)
        mesh.face("shore_slate",[aa,bb,ss,rr])
        mesh.face("shore_slate",[rr,ss,cc,dd])
    wing([q(1711,631,84.7),q(1725,632,82.8),q(1742,614,85.3),q(1730,613,87.2)],
         [q(1728,604,87.2),q(1742,607,85.3)],True)
    wing([q(1650,633,94),q(1678,633,91.8),q(1674,625,94.8),q(1647,625,97.3)],
         [q(1647,621,95),q(1674,621,92.7)])

    # A lean-to links the small vestry and nave. It continues through both
    # wall planes so that no daylight leaks through the junction from behind.
    link=[np.array(p) for p in [(43.7,2.44,-90.19),(44.85,2.48,-89.84),
                                 (45.21,2.72,-90.47),(44.0,2.69,-90.80)]]
    avg=sum(link)/4
    for u,v in zip(link,link[1:]+link[:1]): oriented_wall(mesh,u,v,avg,[])
    mesh.face("shore_slate",link)

    center=q(1728.7,609,91.2)
    rings=[(613,8.0),(600,7.4),(590,6.3),(588,12.0),(586,12.4),(582,6.1),
           (580.5,6.2),(580,9),(577.5,6.6),(576,5.0),(564,2.45),(555,1.05),
           (551,.49),(549,.44),(548,.78),(547,.51),(546.5,.13)]
    previous=None
    for k,(sy,radius) in enumerate(rings):
        cy=q(1728.7,sy,91.2)[1]
        radius*=.055
        ring=[center + [radius*math.cos(j*math.tau/8),cy-center[1],radius*math.sin(j*math.tau/8)]
              for j in range(8)]
        if previous is not None:
            mat="shore_slate" if k not in (1,2,14,15,16) else ("shore_brass" if k>=14 else "shore_chapel")
            for j in range(8):
                if k==2 and j%2==0:
                    mid=(previous[j]+previous[(j+1)%8]+ring[(j+1)%8]+ring[j])*.25
                    coord=[v*.54+mid*.46 for v in [previous[j],previous[(j+1)%8],ring[(j+1)%8],ring[j]]]
                    offset=([1,0,1]*(mid-center))/max(.1,np.linalg.norm((mid-center)[[0,2]]))*.003
                    mesh.face("shore_window",[v+offset for v in coord])
                mesh.face(mat,[previous[j],previous[(j+1)%8],ring[(j+1)%8],ring[j]])
        previous=ring
    mesh.face("shore_brass",previous)


def build(ctx):
    mesh=Mesh()
    materials=tiles(ctx)
    bank(ctx,mesh)
    chapel(mesh)
    return materials,mesh.save(ctx)
