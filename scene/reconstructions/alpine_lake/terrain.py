"""Solid dolomite massifs, jointed cliffs, scree fans and wooded side valleys.

Survey outlines, broad land-cover boundaries and resolved joint relief from
the photograph. Model the enclosing geology, strata, talus blocks and mineral
grains in three dimensions. Material tiles are independent of the camera.
"""
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageFilter

from common import WIDTH, srgb_encode, water_depth, world_at, write_p3


@dataclass(frozen=True)
class Strip:
    name: str
    left: int
    right: int
    rows: int


STRIPS = (Strip('massif', 338, 1399, 166), Strip('west', -115, 682, 136),
          Strip('east', 963, 2070, 122))

# Surveyed overlap ridgelines where a nearer slope lies against limestone.
WEST_CREST = [(336,350),(343,373),(346,396),(354,398),(370,389),(379,396),
              (398,387),(411,387),(418,393),(433,397),(446,405),(462,424),
              (475,439),(484,426),(495,417),(506,403),(515,396),(522,401),
              (532,397),(537,406),(542,425),(546,436),(547,500),(552,520),
              (570,548),(604,587),(630,605),(659,623),(682,642)]
EAST_CREST = [(963,639),(975,610),(991,590),(1006,564),(1024,562),(1053,541),
              (1087,544),(1106,507),(1135,484),(1157,475),(1179,473),(1196,454),
              (1219,431),(1240,424),(1250,411),(1270,384),(1290,366),(1301,354),
              (1321,334),(1335,314),(1352,298),(1377,283),(1396,263)]
SHORE = [(-115,659),(0,652),(128,650),(247,648),(347,646),(438,646),
         (508,645),(587,642),(667,643),(748,640),(820,640),(898,638),
         (966,640),(1025,646),(1124,649),(1191,652),(1268,655),(1400,661),
         (1520,664),(1650,669),(1788,676),(1920,685),(2070,696)]


def curve(x, points):
    xp, fp = zip(*points)
    return np.interp(x, xp, fp)


# Mapped geological features: crest and foot positions of each buttress or
# glacial couloir, lateral width and signed protrusion (metres). Cross sections
# are independent of image luminance. Positive additions cut into the mountain.
RIBS = {
    'massif': [(571,324,493,476,46,-11),(655,252,596,417,39,-15),
               (722,267,640,517,32,14),(850,211,679,491,72,-13),
               (897,245,792,492,39,11),(945,172,859,387,66,-17),
               (1001,221,968,480,46,-25),(1009,339,1057,539,26,-13),
               (1067,238,1110,460,34,17),(1122,220,1190,424,44,-15),
               (1206,291,1288,398,57,10)],
    'west': [(25,110,124,454,39,-19),(100,184,214,506,19,18),
             (244,222,279,438,27,-28),(307,302,367,505,19,-15),
             (409,401,471,557,25,-16),(513,399,473,546,15,-13)],
    'east': [(1295,362,1179,554,37,-11),(1461,211,1370,493,37,12),
             (1622,104,1510,495,46,-15),(1776,20,1680,405,32,-22),
             (1850,12,1771,431,21,13),(1900,64,1864,355,27,-15)]}


def stone_structure(wx, wy, wz):
    # Tilted fault blocks alternate broad bedding planes with narrower ledges.
    tilt=.21+.10*np.sin(wx*.021+wz*.012)
    bed=wy*.51+wx*tilt-wz*.08+1.1*np.sin(wx*.051+wz*.029)
    layer=np.mod(bed/(2*np.pi),1.)
    ramp=np.where(layer<.76,layer/.76,(1-layer)/.24)-.5
    fracture=np.sin(wx*.20+wy*.083+wz*.13+1.07*np.sin(wy*.088-wx*.027))
    clefts=np.maximum(0.,1.-np.abs(fracture)*3.1)**2
    return 1.9*ramp+.47*np.sin(bed*1.76)-1.18*clefts+.25*np.sin(wx*.74+wy*.33+wz*.48)


def infer_fractures(photo,forest,skyline):
    """Infer the resolved relief of exposed rock from directional shading.

    This regularized gradient integration is intentionally band-limited. It
    works on uncoloured rock, removes albedo/exposure trends and solves only
    for surface displacement. The result goes into vertices, never a texture.
    """
    rgb=np.asarray(photo.crop((0,0,1920,704)),dtype=np.float32)/255
    lum=np.log(.04+(rgb**2.2)@np.array([.2126,.7152,.0722],dtype=np.float32))
    yy,xx=np.indices(lum.shape)
    rock=(~forest)&(yy>skyline[None,:]+4)&(yy<curve(xx,SHORE)-6)
    rock&=~((xx>1182)&(yy>560))
    # Even reflection padding gives the Fourier solve non-periodic boundaries.
    def padded(a): return np.pad(a,((54,54),(64,64)),mode='reflect')
    m=padded(rock.astype(float)); a=padded(lum)*m
    ky=2*np.pi*np.fft.fftfreq(m.shape[0])[:,None]
    kx=2*np.pi*np.fft.rfftfreq(m.shape[1])[None,:]
    k2=kx*kx+ky*ky
    fa=np.fft.rfft2(a); fm=np.fft.rfft2(m)
    def smooth_masked(radius):
        kernel=np.exp(-.5*radius*radius*k2)
        smooth=np.fft.irfft2(fa*kernel,s=m.shape,axes=(0,1))
        support=np.fft.irfft2(fm*kernel,s=m.shape,axes=(0,1))
        return smooth/np.maximum(support,.035),np.clip(support,0,1)
    fine,support=smooth_masked(2.6); coarse,_=smooth_masked(25)
    s=np.clip(fine-coarse,-.80,.80)*np.minimum(1,support*1.4)*m
    # u is the solar azimuth and elevation projected onto the survey camera.
    parallel=.883*kx-.469*ky; transverse=.469*kx+.883*ky
    response=1j*parallel/(parallel*parallel+.34*transverse**2+.033**2)
    delta=np.fft.irfft2(np.fft.rfft2(s)*response,s=m.shape,axes=(0,1))[54:-54,64:-64]
    scale=np.percentile(np.abs(delta[rock]),90)
    return (np.tanh(delta/max(scale,.01))*rock).astype(np.float32)


class TerrainSurface:
    def __init__(self, photo):
        r, g, b = np.asarray(photo.convert('RGB'))[:700].astype(np.int16).transpose(2, 0, 1)
        # The sky is blue and smooth. Read the first rock/needle from the top,
        # so blue-shaded rock lower in the basin cannot punch holes in a slope.
        sky = (b > 210) & (b-g > 33) & (b-r > 63)
        self.silhouette = np.argmax(~sky, axis=0).astype(float)
        # Classify land cover at ~22-pixel intervals. Store just the categorical
        # mask; the source colour never enters albedo, normals, UVs or heights.
        pixels=np.asarray(photo.crop((0,0,1920,704)),dtype=float)
        r,g,b=pixels.transpose(2,0,1)
        flag=((g>r*1.16)&(b<g*1.33)&(g<149)) | ((g>r*.87)&(b<g*.73)&(g<170))
        # Blue skylight dominates the shaded spruce belt below the east crest.
        # Classify vegetation separately from similarly blue but lighter limestone.
        yy,xx=np.ogrid[:r.shape[0],:r.shape[1]]
        belt=(xx>1430)&(xx<1730)&(yy>self.silhouette[None,:]+1)&(yy<292)
        dark_needles=belt&(r<52)&(g>1.34*r+3)&(g<100)&(b<1.85*g+7)&(b<144)
        smoothed=Image.fromarray(np.uint8(dark_needles)*255).filter(ImageFilter.GaussianBlur(5))
        self.east_spruces=np.asarray(smoothed,dtype=float)/255
        broad=Image.fromarray((flag*255).astype('uint8')).resize((87,32),Image.Resampling.BOX)
        self.woodland=np.asarray(broad.filter(ImageFilter.GaussianBlur(.62)),dtype=float)/255
        self.woodland[25:,53:]=.94  # Reconstruct under the building occlusion.
        self.fractures=infer_fractures(photo,flag,self.silhouette)
        # A detailed optical crest constrains only the summit edge. Keep the
        # tree-sized notches from extruding as vertical flutes down the massif.
        column=np.arange(-116,2072)
        kernel=np.hanning(111); kernel/=kernel.sum()
        self.smooth_top={}
        for st in STRIPS:
            profile=self.top(st.name,column)
            self.smooth_top[st.name]=np.convolve(np.pad(profile,55,mode='edge'),kernel,'valid')

    def cover(self,x,y):
        gx=np.clip(np.asarray(x)/1920*87-.5,0,85.999)
        gy=np.clip(np.asarray(y)/704*32-.5,0,30.999)
        i,j=gx.astype(int),gy.astype(int); a,b=gx-i,gy-j
        m=self.woodland
        return (1-b)*((1-a)*m[j,i]+a*m[j,i+1])+b*((1-a)*m[j+1,i]+a*m[j+1,i+1])

    def top(self, name, x):
        x = np.asarray(x, dtype=float)
        sky = np.interp(x, np.arange(WIDTH), self.silhouette)
        if name == 'west':
            ridge = np.where(x < 338, sky, curve(x, WEST_CREST))
            return np.where(x < 0, 57 + .83*x, ridge)
        if name == 'east':
            ridge = np.where(x > 1395, sky, curve(x, EAST_CREST))
            # The ridgeline leaves the photograph along the upper right edge.
            return np.where(x > 1724, -(x-1724)*.66, ridge)
        return np.where(x < 349, 352+(349-x)*.37,
                        np.where(x > 1391, 262+(x-1391)*.08, sky))

    def shore(self, name, x):
        shore = curve(x, SHORE)
        # Rear slope bases recessed into both side valleys.
        if name == 'massif':
            shore = np.minimum(shore, 643)
        return shore

    def bottom(self, name, x):
        shore = self.shore(name, x)
        if name != 'massif':
            return shore
        # Only a small skirt behind the forward ridge is needed for reflected
        # and slightly displaced camera rays. Trim the hidden back mountain.
        west = np.where(x < 682, self.top('west',x)+9, shore)
        east = np.where(x > 963, self.top('east',x)+9, shore)
        return np.maximum(self.top(name,x)+2.5, np.minimum(shore, np.minimum(west,east)))

    def depth(self, name, x, y):
        x, y = np.asarray(x), np.asarray(y)
        top=np.interp(x,np.arange(-116,2072),self.smooth_top[name]); foot=self.shore(name,x)
        t = np.clip((y-top)/np.maximum(foot-top, 1), 0, 1)
        base = water_depth(foot)
        if name == 'massif':
            crest = curve(x, [(285,465),(493,472),(652,450),(745,455),
                              (817,470),(913,448),(960,450),(1040,416),
                              (1150,439),(1270,481),(1505,452)])
            taper = .53
        elif name == 'west':
            crest = curve(x, [(-115,215),(85,269),(190,267),(270,302),(347,293),
                              (435,272),(541,300),(630,303),(682,291)])
            taper = .71
        else:
            crest = curve(x, [(963,283),(1070,268),(1200,283),(1395,321),
                              (1550,284),(1740,199),(1870,171),(2070,156)])
            taper = .83
        depth = base + (crest-base)*(1-t)**taper
        wx,wy,wz = world_at(x,y,depth)
        relief = stone_structure(wx,wy,wz)*(1.78 if name=='massif' else .76)
        for ax,ay,bx,by,width,amplitude in RIBS[name]:
            q = np.clip((y-ay)/(by-ay),0.,1.)
            middle = ax+(bx-ax)*q + .16*width*np.sin(2*np.pi*q)
            cross = (x-middle)/(width*(.74+.60*q))
            # One long planar flank and one short broken face form a rocky
            # spur. The terminating terrace interrupts it before the valley.
            wedge=np.maximum(0.,1-np.maximum(-cross/.76,cross/1.40))
            cutoff=np.clip((by+16-y)/max(18,.18*(by-ay)),0,1)*np.clip((y-ay+21)/35.,0,1)
            relief += amplitude*wedge*cutoff
        return depth + relief*np.sin(np.pi*t)**.60

    def depth_at(self, x, y):
        """Closest photographed terrain depth at a source-camera pixel, in metres."""
        candidates = [self.depth(s.name, x, y) for s in STRIPS
                      if s.left <= x <= s.right and self.top(s.name, x)-1 <= y <= self.bottom(s.name,x)+1]
        return float(min(candidates)) if candidates else None


# Linear diffuse reflectance. A mineral tile covers metres of surface; the
# same tile is reused on distant cliffs, rock columns, boulders and back slopes.
MATERIALS = {
    'limestone': ([.29,.304,.339], 8.5), 'dolomite': ([.535,.455,.361], 7.2),
    'bedded': ([.18,.205,.268], 7.0), 'talus': ([.404,.392,.367], 5.6),
    'meadow': ([.101,.137,.056], 4.8), 'forest': ([.026,.063,.041], 3.6),
    'scrub': ([.07,.107,.069], 5.2)}


def tile_noise(rng, size, frequency):
    raw = rng.standard_normal((size,size))
    ky,kx = np.meshgrid(np.fft.fftfreq(size)*size,np.fft.fftfreq(size)*size,indexing='ij')
    filt = np.exp(-(kx*kx+ky*ky)/(2*frequency**2))
    n = np.fft.ifft2(np.fft.fft2(raw)*filt).real
    return (n-n.mean())/max(n.std(),1e-8)


def material_tiles(ctx):
    rng = np.random.default_rng(11737)
    result = {}
    size=320
    y,x = np.mgrid[:size,:size]/size
    for name,(base,scale) in MATERIALS.items():
        macro = tile_noise(rng,size,3.5)
        granules = tile_noise(rng,size,22)
        grain = tile_noise(rng,size,84)
        if name in ('limestone','dolomite','bedded'):
            bedding=np.cos(2*np.pi*(6*y+x*2+.085*macro+.027*granules))
            pores=np.clip((granules+.32*grain-1.15)*1.9,0,1)
            variation=.071*macro+.052*granules+.038*grain-.10*pores-.09*np.maximum(bedding,0)**6
        elif name=='talus':
            chips=np.minimum(1.,np.abs(granules+.20*grain)*2.6)
            variation=.11*macro+.085*granules+.10*grain+.24*(chips-.7)
        else:
            variation=.19*macro+.19*granules+.11*grain
        color=np.asarray(base)*(1+variation[:,:,None])
        # Mineral impurities and needles produce a little independent hue drift.
        color[:,:,0]*=1+.024*granules
        color[:,:,2]*=1-.032*macro
        filename=f'terrain_tile_{name}.ppm'
        write_p3(ctx.assets/filename,np.rint(255*srgb_encode(np.clip(color,0,1))).astype('uint8'))
        result['terrain_'+name]={'type':'diffuse','texture':'assets/'+filename,'texture_filter':'mipmap'}
    return result


def normalize(values):
    return values/np.maximum(np.linalg.norm(values,axis=-1,keepdims=True),1e-10)


def grid_faces(rows,cols,back=False):
    a = (np.arange(rows-1)[:,None]*cols+np.arange(cols-1)[None,:]).ravel()
    b,c,d = a+1,a+cols,a+cols+1
    odd=((a//cols+a%cols)%2)!=0
    f1=np.stack((a,c,np.where(odd,b,d)),axis=1)
    f2=np.stack((np.where(odd,b,a),np.where(odd,c,d),np.where(odd,d,b)),axis=1)
    faces=np.vstack((f1,f2))
    return faces[:,::-1] if back else faces


class Mountain:
    def __init__(self):
        self.vertices=[]
        self.faces=[]
        self.kinds=[]
        self.count=0

    def add(self,vertices,faces,kinds):
        vertices=np.asarray(vertices,dtype=float).reshape(-1,3)
        faces=np.asarray(faces,dtype=int).reshape(-1,3)
        self.vertices.append(vertices)
        self.faces.append(faces+self.count)
        self.kinds.append(np.broadcast_to(kinds,(len(faces),)))
        self.count+=len(vertices)

    def save(self,ctx,zone):
        p=np.vstack(self.vertices); f=np.vstack(self.faces); kinds=np.concatenate(self.kinds)
        fn=np.cross(p[f[:,1]]-p[f[:,0]],p[f[:,2]]-p[f[:,0]])
        valid=np.linalg.norm(fn,axis=1)>1e-9
        f,kinds,fn=f[valid],kinds[valid],fn[valid]
        vn=np.zeros(p.shape)
        for k in range(3): np.add.at(vn,f[:,k],fn)
        vn=normalize(vn)
        objects=[]
        for name,(_,scale) in MATERIALS.items():
            selected=kinds==name
            if not np.any(selected): continue
            fullface=f[selected]
            old,inds=np.unique(fullface,return_inverse=True)
            inds=inds.reshape(-1,3); pos=p[old]; normals=vn[old]
            dominant=np.argmax(np.abs(fn[selected]),axis=1)
            # Each facet uses the two world coordinates spanning its major
            # tangent plane. Vertical beds retain a common elevation datum.
            x,y,z=pos.T
            uv=np.stack((np.stack((z,y+.085*x-.052*z),axis=1),
                         np.stack((x+.18*z,z-.12*x),axis=1),
                         np.stack((x,y+.085*x-.052*z),axis=1)),axis=0)/scale
            uv_ids=inds+len(old)*dominant[:,None]
            active,uv_inv=np.unique(uv_ids,return_inverse=True)
            uv_used=uv.reshape(-1,2)[active]
            uv_inv=uv_inv.reshape(-1,3)
            vertex_ids=inds+1
            records=np.stack((vertex_ids,uv_inv+1,vertex_ids),axis=2).reshape(-1,9)
            filename=f'terrain_{zone}_{name}.obj'
            with (ctx.assets/filename).open('w',encoding='ascii',newline='\n') as out:
                out.write(f'o {zone}_{name}\n')
                np.savetxt(out,pos,fmt='v %.7f %.7f %.7f')
                np.savetxt(out,uv_used,fmt='vt %.7f %.7f')
                np.savetxt(out,normals,fmt='vn %.7f %.7f %.7f')
                np.savetxt(out,records,fmt='f %d/%d/%d %d/%d/%d %d/%d/%d')
            objects.append({'mesh':'assets/'+filename,'position':[0,0,0],'material':'terrain_'+name})
        return objects


def geology(points,normals,zone):
    x,y,z=points.T
    layer=y+.105*x-.040*z + 3*np.sin(x*.045+z*.017)
    formation=np.sin(x*.051+z*.024)+.60*np.sin(layer*.095-z*.023)+.18*np.cos(layer*.48)
    if zone=='west':
        lith=np.where(formation>-.62,'dolomite','limestone')
        lith=np.where(formation<-.93,'bedded',lith)
    else:
        lith=np.where(formation>.64,'limestone','bedded')
        lith=np.where((formation>1.31)&(np.cos(layer*.16)>.15),'dolomite',lith)
    return lith


def side_shoulder(mountain,perimeter,zone,sign):
    """Loft the exposed mountain abutment outward into a spur and saddle.

    The first ring is the exact original front/back section. The remote tip
    disappears below its valley floor instead of presenting a planar end face.
    """
    width=139.0 if zone=='west' else 118.0
    q=perimeter.copy()
    center=q.mean(axis=0)
    bottom=-5.2
    zspan=max(np.ptp(q[:,2]),1.)
    depthphase=(q[:,2]-center[2])/zspan
    above=np.maximum(q[:,1]-bottom,0)
    high=np.clip(above/max(above.max(),1.),0.,1.)
    rings=[q]
    for t in np.linspace(0,1,33)[1:-1]:
        taper=t*t*(3-2*t)
        horn=1-taper**1.28
        # A broad first ledge continues the old crest, followed by an oblique
        # saddle, a smaller wooded knob and the submerged toe.
        roll=(6.8*np.exp(-((t-.18)/.15)**2)-5.7*np.exp(-((t-.53)/.12)**2)
              +8.4*np.exp(-((t-.70)/.14)**2))*np.sin(np.pi*t)
        chord=(1-t**2.2)**.90
        x=center[0]+(q[:,0]-center[0])*chord+sign*width*t + np.sin(np.pi*t)*3.4*np.sin(depthphase*5.2+.4)
        z=center[2]+(q[:,2]-center[2])*chord-18*t+6.1*np.sin(t*np.pi)*np.sin(4.2*depthphase+t*3.)
        y=bottom+above*horn+roll*high+.065*above*np.sin(np.pi*t)*np.cos(5.1*depthphase+t*5.6)
        y+=np.sin(np.pi*t)*high*stone_structure(x,y,z)*1.18
        rings.append(np.stack((x,y,z),axis=1))
    count=len(q); rings=np.asarray(rings); ring_count=len(rings)
    inds=np.arange(count); follow=(inds+1)%count
    a=(np.arange(ring_count-1)[:,None]*count+inds).ravel()
    b=(np.arange(ring_count-1)[:,None]*count+follow).ravel()
    f=np.concatenate((np.stack((a,b,a+count),axis=1),np.stack((b,b+count,a+count),axis=1)))
    tip=np.array([center[0]+sign*width, bottom-1, center[2]-18])
    verts=np.vstack((rings.reshape(-1,3),tip))
    tail=(ring_count-1)*count
    caps=np.stack((tail+inds,tail+follow,np.full(count,ring_count*count)),axis=1)
    f=np.vstack((f,caps))
    if sign>0: f=f[:,::-1]
    pts=verts[f].mean(axis=1)
    n=normalize(np.cross(verts[f[:,1]]-verts[f[:,0]],verts[f[:,2]]-verts[f[:,0]]))
    kinds=geology(pts,n,zone)
    plants=(np.abs(n[:,1])>.35)&(pts[:,1] < (53 if zone=='west' else 72)+5*np.sin(pts[:,0]*.097+pts[:,2]*.070))
    kinds=np.where(plants,np.where(pts[:,1]>36,'scrub','forest'),kinds)
    mountain.add(verts,f,kinds)


def build_solid(surface,strip):
    mountain=Mountain()
    spacing=2.6 if strip.name=='massif' else 3.25
    cols=int((strip.right-strip.left)/spacing)+1
    xs=np.linspace(strip.left,strip.right,cols)
    x,t=np.meshgrid(xs,np.linspace(0,1,strip.rows+1))
    top=surface.top(strip.name,x); foot=surface.bottom(strip.name,x)
    y=top+(foot-top)*t
    front=np.stack(world_at(x,y,surface.depth(strip.name,x,y)),axis=-1)
    # Offset the already shaped terrain along its three-dimensional local
    # normal, preserving summit and toe seam positions for the closed shell.
    outward=normalize(np.cross(np.gradient(front,axis=0),np.gradient(front,axis=1)))
    ix=np.clip(np.rint(x).astype(int),0,1919); iy=np.clip(np.rint(y).astype(int),0,703)
    solved=surface.fractures[iy,ix]*(1-surface.cover(x,y))
    displacement=solved*np.minimum(-front[:,:,2]*.012,5.4)*np.sin(np.pi*t)**.70
    front=front+outward*displacement[:,:,None]
    faces=grid_faces(*x.shape)
    points=front.reshape(-1,3); cent=points[faces].mean(axis=1)
    fn=normalize(np.cross(points[faces[:,1]]-points[faces[:,0]],points[faces[:,2]]-points[faces[:,0]]))
    px=x.ravel()[faces].mean(axis=1); py=y.ravel()[faces].mean(axis=1)
    cx,cy,cz=cent.T
    growth=surface.cover(px,py)+.12*np.sin(cx*.53+cz*.22)*np.cos(cy*.18-cz*.19)+.06*np.sin(cx*.98-cz*.61+cy*.65)
    growth-=.11*np.clip(.34-fn[:,1],0,1)
    if strip.name=='east':
        iy=np.clip(np.rint(py).astype(int),0,703)
        ix=np.clip(np.rint(px).astype(int),0,1919)
        growth=np.maximum(growth,surface.east_spruces[iy,ix])
    vegetation=growth>.39
    lith=geology(cent,fn,strip.name)
    # Talus rests on the lower, shallower benches of each valley.
    talus=((fn[:,1]>.31)&(cent[:,1]<43)&(~vegetation))
    if strip.name=='massif':
        talus |= (py>475)&(px>516)&(px<792)&(~vegetation)
    lith=np.where(talus,'talus',lith)
    lith=np.where(vegetation,'scrub',lith)
    lith=np.where(growth>.56,np.where((fn[:,1]>.66)&(cent[:,1]<27),'meadow','forest'),lith)
    mountain.add(front,faces,lith)

    # The summit polyline is common to both sides. Sweeping away from it
    # builds the lee shoulder, the backside couloirs and a wooded valley floor.
    bt=np.linspace(0,1,49)[:,None]
    crest=front[0]; cx,cy,cz=crest.T
    spread={'west':153,'massif':272,'east':189}[strip.name]
    breadth=spread*(.88+.115*np.sin(cx*.037)+.085*np.cos(cx*.067))
    dz=bt*breadth
    bx=cx*(1+.9*dz/np.maximum(-cz,1))+np.sin(bt*np.pi)*3.6*np.sin(cx*.039)
    bz=cz-dz
    smooth=bt*bt*(3-2*bt)
    shoulders=np.sin(np.pi*bt)*np.minimum(np.maximum(cy,0)*.15,18)
    shoulder_wave=(.6*np.cos(bx*.054+bz*.034)+.32*np.sin(bx*.104-bz*.041))
    by=cy*(1-smooth)-4.7*smooth+shoulders*shoulder_wave
    by+=1.55*np.sin(np.pi*bt)*stone_structure(bx,by,bz)
    back=np.stack((bx,by,bz),axis=-1)
    back[0]=front[0]
    bf=grid_faces(*back.shape[:2],back=True); bp=back.reshape(-1,3)
    bc=bp[bf].mean(axis=1)
    bn=normalize(np.cross(bp[bf[:,1]]-bp[bf[:,0]],bp[bf[:,2]]-bp[bf[:,0]]))
    tree_line={'massif':55,'west':43,'east':82}[strip.name]
    bk=geology(bc,bn,strip.name)
    bk=np.where((bn[:,1]>.48)&(bc[:,1]<tree_line),'meadow',bk)
    bk=np.where((bn[:,1]>.76)&(bc[:,1]>tree_line),'talus',bk)
    mountain.add(back,bf,bk)

    # A lateral abutment connects every front and back boundary segment. A
    # noncoplanar seed also preserves very short collinear cliff-top segments.
    for side in (0,-1):
        a=front[:,side]; b=back[:,side]
        perimeter=np.vstack((a,b[:0:-1])); count=len(perimeter)
        if (strip.name=='west' and side==0) or (strip.name=='east' and side==-1):
            side_shoulder(mountain,perimeter,strip.name,-1 if side==0 else 1)
            continue
        seed=(a[len(a)//2]+b[len(b)//2])*.5
        seed[0]+= -1.7 if side==0 else 1.7
        edges=np.vstack((perimeter,seed))
        indices=np.arange(count)
        endfaces=np.stack((indices,(indices+1)%count,np.full(count,count)),axis=1)
        endfaces=endfaces[:,::(1 if side==0 else -1)]
        mountain.add(edges,endfaces,'limestone')
    floor=np.stack((front[-1],back[-1]),axis=0)
    mountain.add(floor,grid_faces(2,cols),'talus')
    return mountain


def loose_stones(surface,strip,mountain,rng):
    """Free-standing joint blocks, pinnacles and talus stones in world space."""
    count={'massif':1250,'west':730,'east':480}[strip.name]
    xs=rng.uniform(strip.left,strip.right,count)
    tops=surface.top(strip.name,xs); bottoms=surface.bottom(strip.name,xs)
    ys=tops+(bottoms-tops)*rng.uniform(.06,.97,count)
    ds=surface.depth(strip.name,xs,ys)
    roots=np.stack(world_at(xs,ys,ds),axis=1)
    kinds=list(MATERIALS)[:3]
    for x,y,top,center,d in zip(xs,ys,tops,roots,ds):
        if surface.cover(x,y)>.41 and rng.random()<.94: continue
        peak = rng.random()<(.016 if strip.name=='massif' else .012) and y<540
        radius = rng.uniform(1.15,3.9) if peak else np.exp(rng.uniform(-1.65,.49))
        h = radius*(rng.uniform(2.0,3.8) if peak else rng.uniform(.55,1.50))
        h=min(h, .78*max(.1,y-top)*d/1470)
        if h<.09: continue
        n=int(rng.integers(5,9)); theta=np.arange(n)*2*np.pi/n+rng.uniform(0,6.28)
        radial=radius*rng.uniform(.84,1.18,n); dx=np.cos(theta)*radial; dz=np.sin(theta)*radial
        lobes=[]; lean=rng.uniform(-.23,.23,2)*h
        for t,width in [(-.24,1.08),(.22,1),(.76,.86),(1,.62)]:
            jitter=rng.uniform(.90,1.10,n)
            lobes.append(center+np.stack((dx*width*jitter+lean[0]*t,
                         h*(t+rng.uniform(-.045,.045,n)), dz*.78*width*jitter+lean[1]*t),axis=1))
        f=[]
        for j in range(3):
            for a in range(n):
                b=(a+1)%n; k=j*n
                f.extend([(k+a,k+n+a,k+b),(k+b,k+n+a,k+n+b)])
        for a in range(1,n-1): f.extend([(0,a+1,a),(3*n,3*n+a,3*n+a+1)])
        distribution=[.28,.64,.08] if strip.name=='west' else [.53,.07,.40]
        mountain.add(np.vstack(lobes),f,rng.choice(kinds,p=distribution))


def outcrops(surface,strip,mountain,rng):
    # Surveyed transects across tilted limestone beds. Every ledge is a
    # separate angular prism with a projecting lip, sidewall and broken ends.
    lines={'massif':[(571,385,.11,2),(668,319,-.30,4),(783,366,-.51,3),
                      (853,316,-.42,4),(918,274,-.34,3),(965,343,-.19,2),
                      (1048,336,.32,3),(1113,282,.16,3),(1205,326,-.35,2)],
           'west':[(89,211,.37,3),(224,308,.41,3),(321,396,.28,3),
                   (456,472,.44,2),(516,443,-.49,2)],
           'east':[(1756,156,-.29,3),(1831,278,-.52,3),(1884,113,-.31,2)]}
    for cx,cy,angle,series in lines[strip.name]:
        for i in range(series):
            mx=cx+rng.uniform(-8,8); my=cy+i*rng.uniform(6.,11.)
            half=rng.uniform(12,36)
            xs=np.array([mx-half,mx-half*.56,mx+half*.14,mx+half*.62,mx+half])
            ys=my+angle*(xs-mx)+rng.uniform(-1.4,1.4,5)
            d=surface.depth(strip.name,xs,ys)
            mid=np.stack(world_at(xs,ys,d),axis=1)
            thickness=rng.uniform(.32,.89); lip=rng.uniform(.95,2.4)
            rings=[]
            for j,(xw,yw,zw) in enumerate(mid):
                amount=lip*(.53+.47*np.sin(np.pi*j/4))
                rings.append([[xw,yw+thickness,zw-.8],[xw,yw+thickness*.75,zw+amount],
                              [xw,yw-thickness*.38,zw+amount*1.1],[xw,yw-thickness,zw-.8]])
            f=[]
            for j in range(4):
                for a in range(4):
                    b=(a+1)%4; k=j*4
                    f.extend([(k+a,k+4+a,k+b),(k+b,k+4+a,k+4+b)])
            f.extend([(0,1,2),(0,2,3),(16,18,17),(16,19,18)])
            mountain.add(rings,f,'dolomite' if strip.name=='west' else rng.choice(['bedded','limestone']))


def build(ctx):
    surface=TerrainSurface(ctx.photo)
    ctx.terrain_surface=surface
    materials=material_tiles(ctx)
    objects=[]
    rng=np.random.default_rng(978325)
    for strip in STRIPS:
        mountain=build_solid(surface,strip)
        outcrops(surface,strip,mountain,rng)
        loose_stones(surface,strip,mountain,rng)
        objects.extend(mountain.save(ctx,strip.name))
    return materials,objects


