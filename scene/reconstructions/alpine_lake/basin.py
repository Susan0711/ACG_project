"""World-space terrain, spruce stands and scree beyond the surveyed frontal massif.

The inner ring follows the lakeshore in metres. The outer rings form saddles,
forested shoulders and layered outcrops on the west, south and east of the lake.
"""
import math
import numpy as np

from common import srgb_encode, write_p3


def noise(x, z, seed=0):
    i, j = np.floor(x), np.floor(z)
    a, b = x-i, z-j
    a, b = a*a*(3-2*a), b*b*(3-2*b)
    def corner(u, v):
        t = np.sin(u*127.1+v*311.7+seed*17.7)*43758.5453
        return (t-np.floor(t))*2-1
    return ((1-b)*((1-a)*corner(i,j)+a*corner(i+1,j))
            + b*((1-a)*corner(i,j+1)+a*corner(i+1,j+1)))


def smooth(a, b, x):
    t = np.clip((x-a)/(b-a), 0, 1)
    return t*t*(3-2*t)


CENTER_Z = -85
# Surveyed shoreline continued around the unseen part of the lake, (X, Z) in metres.
RIM = np.array([(-119,-194),(-112,-155),(-98,-129),(-83,-98),(-65,-65),
                (-49,-37),(-32,-16),(-22,-6),(-10,-3),(0,-6.3),(6,-9),
                (18,-17),(27,-28),(39,-59),(42,-87),(55,-118),(63,-170),
                (57,-212),(42,-254),(13,-279),(-33,-275),(-65,-246),(-98,-228)])
RIM_A = np.arctan2(RIM[:,1]-CENTER_Z,RIM[:,0])
RIM_R = np.hypot(RIM[:,0],RIM[:,1]-CENTER_Z)


def ground(angle, away):
    inner = np.interp(angle, RIM_A, RIM_R, period=2*np.pi)
    r = inner + away
    x, z = np.cos(angle)*r, CENTER_Z+np.sin(angle)*r
    broad = noise(x/89,z/89,11)
    ribs = 1-np.abs(noise(x/23+noise(x/56,z/56),z/48,9))
    # Two traversable terraces, a secondary saddle, and eroded high cliffs behind.
    rise = np.maximum(away,0)
    front_chain = 116*np.exp(-((rise-177-44*broad)/83)**2)
    back_chain = 182*np.exp(-((rise-428-70*broad)/116)**2)
    foot = .018*rise + 15*smooth(16,107,rise)
    ridges = (front_chain + back_chain)*(1+.37*np.sin(3*angle+1.2)+.34*broad)
    summit = smooth(30,140,rise)*(17*ribs+18*broad+4*noise(x/8,z/12,4))
    height = foot + smooth(5,80,rise)*ridges + summit
    height += smooth(0,28,rise)*(2*noise(x/13,z/15,8)+.6*noise(x/4,z/4,18))
    # The submerged lip must descend *under* the continuous lakebed. Keeping
    # two almost parallel shells here produces an artificial stripe through the water.
    height += np.minimum(away,0)*1.75-.24
    # The observed northern slopes have their own meshes. Set their foundation
    # below the water and let the unsurveyed ring rise outside the photographed arc.
    angular = np.abs(x)/np.maximum(1,-z)
    north = (1-smooth(.65,1.05,angular))*smooth(15,64,-z)
    height = height*(1-north) - north*2.0
    # Give the chapel-side bank a shallow natural landing before the rock rises.
    return np.stack(np.broadcast_arrays(x,height,z),axis=-1)


def make_tiles(ctx):
    n=224
    yy, xx = np.mgrid[:n,:n]/n
    rng=np.random.default_rng(6934)
    def tile_noise(cells):
        # Periodic interpolation keeps the boundary continuous in world UV space.
        a=rng.uniform(-1,1,(cells,cells))
        xf,yf=xx*cells,yy*cells
        i,j=xf.astype(int),yf.astype(int)
        u,v=xf-i,yf-j
        u,v=u*u*(3-2*u),v*v*(3-2*v)
        return ((1-v)*((1-u)*a[j%cells,i%cells]+u*a[j%cells,(i+1)%cells])
                +v*((1-u)*a[(j+1)%cells,i%cells]+u*a[(j+1)%cells,(i+1)%cells]))
    grain=tile_noise(74); stain=tile_noise(7)
    seam=np.exp(-np.square(np.sin(2*np.pi*(yy*5+xx+.18*tile_noise(3)))/.15))
    palette={
        "limestone":([.43,.43,.43], 1+.21*stain+.15*grain-.30*seam),
        "weathered":([.29,.28,.255], 1+.28*stain+.18*grain-.23*seam),
        "talus":([.24,.245,.24], 1+.23*stain+.32*grain),
        "meadow":([.071,.102,.039],1+.29*stain+.28*grain),
        "understory":([.033,.056,.032],1+.32*stain+.21*grain),
    }
    mats={}
    for name,(hue,gain) in palette.items():
        key="basin_"+name
        tex=key+".ppm"
        rgb=np.clip(gain[:,:,None]*np.array(hue),0,1)
        write_p3(ctx.assets/tex, np.rint(255*srgb_encode(rgb)).astype('uint8'))
        mats[key]={"type":"diffuse","texture":"assets/"+tex,"texture_filter":"mipmap"}
    return mats


def obj_record(name):
    return {"mesh":f"assets/{name}.obj","material":name,"position":[0,0,0]}


def terrain(ctx):
    mats=make_tiles(ctx)
    angles=np.linspace(-np.pi,np.pi,507,endpoint=False)
    rng=np.random.default_rng(5941)
    distances=np.r_[[-7,-3,-1,0,1,2.4,4.3,7],np.linspace(10,110,39),
                    np.linspace(114,290,44),np.linspace(296,620,50)]
    t,d=np.meshgrid(angles,distances)
    t += rng.uniform(-.22,.22,t.shape)*(2*np.pi/len(angles))
    d += rng.uniform(-.16,.16,d.shape)*np.gradient(distances)[:,None]
    p=ground(t,d)
    dp=np.gradient(p,axis=0)
    dt=np.roll(p,-1,axis=1)-np.roll(p,1,axis=1)
    normals=np.cross(dt,dp)
    normals/=np.maximum(1.e-10,np.linalg.norm(normals,axis=-1,keepdims=True))
    normals*=np.where(normals[:,:,1:2]<0,-1,1)
    ids=np.arange(t.size).reshape(t.shape)
    a,b=ids[:-1],np.roll(ids,-1,axis=1)[:-1]
    c,e=ids[1:],np.roll(ids,-1,axis=1)[1:]
    faces=np.concatenate([np.stack([a,b,c],axis=-1).reshape(-1,3),
                          np.stack([b,e,c],axis=-1).reshape(-1,3)])
    pts=p.reshape(-1,3); ns=normals.reshape(-1,3)
    ctr=pts[faces].mean(axis=1)
    up=ns[faces,1].mean(axis=1)
    x,h,z=ctr.T
    visible=(h>-.95)&~((z<-65)&(np.abs(x)<(-z*.59)))
    ledge=noise(x/16,z/19,7)
    keys=list(mats)
    label=np.full(len(faces),4)
    label[(up>.70)&((h<3)|(ledge>.05))]=3
    label[(up<.72)|(h>70+28*ledge)]=2
    label[(up<.57)|(h>112+19*ledge)]=1
    label[(up<.42)|(h>136+23*ledge)]=0
    objs=[]
    for idx,key in enumerate(keys):
        f=faces[(label==idx)&visible]
        if not len(f): continue
        used, remap=np.unique(f,return_inverse=True)
        fv=remap.reshape(-1,3)+1
        vertices=pts[used]
        if idx<2:
            uv=np.column_stack(((vertices[:,0]*.83+vertices[:,2]*.49)/5,
                                (vertices[:,1]+.085*vertices[:,0]-.09*vertices[:,2])/4.5))
        else:
            uv=vertices[:,[0,2]]/4.0
        with (ctx.assets/(key+".obj")).open("w",encoding="ascii",newline="\n") as out:
            np.savetxt(out,vertices,fmt="v %.4f %.4f %.4f")
            np.savetxt(out,uv,fmt="vt %.5f %.5f")
            np.savetxt(out,ns[used],fmt="vn %.5f %.5f %.5f")
            for i,j,k in fv:
                out.write(f"f {i}/{i}/{i} {j}/{j}/{j} {k}/{k}/{k}\n")
        objs.append(obj_record(key))
    return mats,objs


def woods(ctx):
    rng=np.random.default_rng(89247)
    n=14000
    a=rng.uniform(-np.pi,np.pi,n)
    away=rng.uniform(3,235,n)
    pts=ground(a,away)
    x,y,z=pts.T
    hue=noise(x/27,z/28,7)
    open_shore=(away<13)&(z>-40)&(x>-24)
    keep=(y>.1)&(y<100+29*hue)&(hue>-.49)&~open_shore
    keep &= ((z>-10)|(np.abs(x)>np.maximum(0,-z)*.91)) & (away>9)
    choose=np.flatnonzero(keep)
    choose=rng.choice(choose,min(2100,len(choose)),replace=False)
    from conifers import write_stands
    trees = []
    def plant(point, offset, height, species):
        distance = np.hypot(point[0]-5, point[2]+17)
        detail = 2 if offset<32 or distance<76 else (1 if offset<95 or distance<134 else 0)
        if height<4.5:
            detail = max(0,detail-1)
        trees.append((point,height,rng.uniform(.84,1.17),species,detail,
                      int(rng.integers(10)),rng.uniform(0,math.tau)))

    for k in choose:
        species = int(rng.choice(3,p=(.45,.46,.09)))
        height = rng.uniform(6.5,16.2)*(1-.24*min(1,y[k]/120))
        plant(pts[k],away[k],height,species)
        # Small groups of regeneration fill some gaps along sheltered forest margins.
        if rng.random()<.39:
            for _ in range(int(rng.integers(1,4))):
                distance = away[k]+rng.uniform(-5,6)
                angle = a[k]+rng.uniform(-.052,.052)
                point = ground(angle,distance)
                if distance<10 or point[1]<.2 or (distance<13 and point[2]>-40 and point[0]>-24):
                    continue
                plant(point,distance,height*rng.uniform(.19,.55),species)
    return write_stands(ctx,trees)


def build(ctx):
    materials,objects=terrain(ctx)
    m,o=woods(ctx)
    materials.update(m); objects.extend(o)
    return materials,objects
