"""Model the separate spruce crowns that give the photographed forest its depth."""
import math
import os
import random

import numpy as np
from PIL import Image, ImageDraw

from common import HEIGHT, WIDTH, srgb_encode, world_at, write_p3


# Root regions in the original camera. Keeping the far limestone, buildings and
# water outside the planting polygons preserves their silhouettes and sightlines.
STANDS = [
    ([(0, 520), (96, 467), (151, 441), (242, 511), (350, 566), (501, 627),
      (506, 640), (291, 633), (232, 641), (0, 645)], 53, (13, 47)),
    ([(126, 253), (180, 223), (233, 208), (276, 225), (251, 269),
      (208, 282), (174, 270)], 15, (7, 17)),
    ([(355, 406), (418, 391), (471, 405), (488, 450), (393, 441)], 11, (7, 16)),
    ([(548, 609), (634, 575), (719, 582), (799, 603), (887, 600),
      (972, 607), (971, 635), (788, 638), (574, 638)], 72, (10, 26)),
    ([(993, 622), (1065, 570), (1207, 475), (1318, 400), (1400, 365),
      (1558, 407), (1647, 519), (1619, 609), (1238, 610), (1172, 640),
      (992, 642)], 91, (15, 43)),
    ([(1337, 371), (1480, 236), (1619, 111), (1709, 64), (1786, 84),
      (1715, 301), (1650, 423), (1509, 432)], 47, (9, 31)),
    ([(1742, 485), (1812, 310), (1919, 229), (1919, 687), (1864, 676),
      (1814, 621), (1757, 606)], 36, (21, 62)),
]


def choose_roots(photo, rng):
    rgb = np.asarray(photo).astype(float)
    r, g, b = rgb.transpose(2, 0, 1)
    needle_color = (g > 17) & (g > r * 0.96) & (g > b * 0.78) & (b < g * 1.13 + 12)
    roots = []
    for polygon, count, limits in STANDS:
        mask = Image.new('1', (WIDTH, HEIGHT))
        ImageDraw.Draw(mask).polygon(polygon, fill=1)
        ys, xs = np.where(np.asarray(mask) & needle_color)
        selected = []
        for _ in range(count * 28):
            if len(selected) >= count or not len(xs):
                break
            idx = rng.randrange(len(xs))
            x, y = int(xs[idx]), int(ys[idx])
            h = rng.uniform(*limits)
            # A tree belongs over an existing canopy of the same class. In
            # particular, do not transplant bright scree or sky onto a crown.
            if sum(needle_color[int(y - h * t), x] for t in (0.14, 0.32, 0.57, 0.79)) < 3:
                continue
            radius = rng.uniform(0.075, 0.16) * h
            if any(abs(x - xx) < (radius + rr) * 0.6 and abs(y - yy) < h * 0.31
                   for xx, yy, _, rr in selected):
                continue
            selected.append((x, y, h, radius))
        roots.extend(selected)
    return roots


def choose_crest_spruces(surface, photo, rng):
    """Trace small, genuinely green spikes on the two wooded sky boundaries."""
    ridge = surface.silhouette
    rgb = np.asarray(photo)
    roots = []
    for left, right, maximum in ((143, 269, 8), (1406, 1688, 20)):
        candidates = []
        for x in range(left, right):
            top = int(ridge[x])
            # Detrending locally allows detection on both the steep right rim
            # and the short, almost horizontal illuminated ledge to the left.
            prominence = (np.median(ridge[x-6:x-2])+np.median(ridge[x+3:x+7]))*0.5-top
            r, g, b = np.median(rgb[top+2:top+7, x-1:x+2], axis=(0, 1))
            # The backlit east rim is strongly blue in the photograph. The
            # nearby sunlit west rim has a substantially greener spectrum.
            canopy = (r*1.05 < g and b < g*1.12) if left < 1000 else (
                r < g*0.70 and b < g*1.92 and r+g+b < 365)
            if prominence > 1.5 and g > 21 and canopy:
                candidates.append((prominence, x, top))
        selected = []
        for prominence, x, top in sorted(candidates, reverse=True):
            if len(selected) >= maximum:
                break
            if any(abs(x - one[0]) < 6 for one in selected):
                continue
            h = max(7, min(19, prominence*1.3 + rng.uniform(5, 9)))
            selected.append((x, round(top+h), h, h*rng.uniform(0.080, 0.145)))
        roots.extend(selected)
    return roots


class Needles:
    def __init__(self):
        self.vertices = []
        self.uv = []
        self.normals = []
        self.faces = []

    def write(self, path):
        # A preview can keep reading the previous completed mesh while a new
        # set of planted crowns is being exported in the background.
        stage = path.with_name(f'{path.name}.{os.getpid()}.tmp')
        with stage.open('w', encoding='ascii', newline='\n') as out:
            out.write('o spruce_stands\n')
            for vertex in self.vertices:
                out.write('v %.7f %.7f %.7f\n' % vertex)
            for uv in self.uv:
                out.write('vt %.8f %.8f\n' % uv)
            for normal in self.normals:
                out.write('vn %.6f %.6f %.6f\n' % normal)
            for face in self.faces:
                out.write('f ' + ' '.join(f'{idx}/{idx}/{idx}' for idx in face) + '\n')
        stage.replace(path)


def build(ctx):
    from terrain import TerrainSurface

    surface = getattr(ctx, 'terrain_surface', None)
    if surface is None:
        surface = TerrainSurface(ctx.photo)
    rng = random.Random(172689)
    roots = choose_roots(ctx.photo, rng)
    roots.extend(choose_crest_spruces(surface, ctx.photo, rng))
    surveyed = []
    for x, y, hp, radius in roots:
        depth = surface.depth_at(x, y)
        if depth is None or not math.isfinite(depth) or depth <= 0:
            continue
        root = np.array(world_at(x, y, depth * .996))
        h = world_at(x, y-hp, depth * .996)[1] - root[1]
        w = world_at(x+radius, y, depth * .996)[0] - root[0]
        colour = ctx.photo.getpixel((round(x), round(y-hp*.38)))
        surveyed.append((root, h, w, colour))
    return model_valley_forest(ctx, surface, surveyed)

def visible_groves(ctx, surface, rng):
    """Use the photographed vegetation line to locate actual world-space roots."""
    from PIL import ImageFilter
    from terrain import STRIPS

    rgb = np.asarray(ctx.photo, dtype=float)
    filtered = np.asarray(ctx.photo.filter(ImageFilter.GaussianBlur(3)), dtype=float)
    r, g, b = filtered.transpose(2, 0, 1)
    green = (g > 21) & (r < g*1.01) & (b < g*1.17) & (b < 132)
    occluders = Image.new('1', (WIDTH,HEIGHT))
    draw = ImageDraw.Draw(occluders)
    draw.polygon([(1190,665),(1245,644),(1249,619),(1652,617),(1828,672),
                  (1796,701),(1794,794),(1461,821),(1199,774)], fill=1)
    draw.polygon([(1343,622),(1352,578),(1365,575),(1355,630)], fill=1)
    draw.polygon([(1631,629),(1675,611),(1694,588),(1718,585),(1727,539),
                  (1736,584),(1745,604),(1741,658),(1630,652)], fill=1)
    blocked = np.asarray(occluders)
    ys, xs = np.nonzero(green[:685] & ~blocked[:685])
    order = np.random.default_rng(459702).permutation(len(xs))
    accepted = []
    occupied = {}
    for idx in order:
        if len(accepted) >= 1630:
            break
        x, y = int(xs[idx]), int(ys[idx])
        depth = surface.depth_at(x, y)
        if depth is None:
            continue
        # At the back of the basin these are young larches, with thinner crowns.
        central = 480 < x < 997 and y > 536
        height_px = rng.triangular(7, 20, 11) if central else rng.triangular(7, 35, 14)
        scale = min(1.1, max(.56, 230/depth))
        height_px *= scale
        width_px = height_px * rng.uniform(.066, .13)
        # A distinct all-around crown should sit over vegetation, not a pale
        # landslide or sky. Let crest accents be handled by the surveyed spruces.
        if y-height_px < 0 or sum(green[int(y-t*height_px),x] for t in (.2,.55,.85)) < 2:
            continue
        if y - height_px < surface.silhouette[x]+1:
            continue
        bin_x, bin_y = x//12, y//13
        nearby = [p for j in range(bin_y-1,bin_y+2) for i in range(bin_x-1,bin_x+2)
                  for p in occupied.get((i,j),())]
        if any(abs(x-o[0]) < (width_px+o[2])*0.78 and abs(y-o[1]) < height_px*.36 for o in nearby):
            continue
        occupied.setdefault((bin_x,bin_y),[]).append((x,y,width_px))
        root = np.asarray(world_at(x,y,depth))
        h = world_at(x,y-height_px,depth)[1] - root[1]
        rad = world_at(x+width_px,y,depth)[0] - root[0]
        root[1] -= h*.10
        if root[1] < -.18:
            continue
        col = .78*filtered[max(0,round(y-height_px*.39)),x]+.22*rgb[y,x]
        if not central:
            col[0] = min(col[0], col[1]*.90)
        accepted.append((root,h,rad,col))

    # Fill out layered mature stands on the lower slopes. Roots behind the
    # actual boat-house roof and chapel lie on the far hillside and remain
    # available from an oblique camera. Their roof pixels never supply a colour.
    yy,xx = np.indices((686,WIDTH))
    east_line = np.interp(xx, [968,1030,1100,1200,1290,1440,1560,1740,1919],
                              [618,568,530,463,402,340,316,292,243])
    west_line = np.interp(xx, [0,105,155,225,310,420,550,625],
                             [463,443,431,474,515,549,599,625])
    far_line = np.interp(xx, [540,626,708,810,890,995], [608,575,569,590,591,604])
    terrain_forest = (green[:686] | blocked[:686]) & (yy<surface.shore('east',xx)+2)
    stands = [(terrain_forest & (xx>=968) & (yy>=east_line), 1810, 'east'),
              (terrain_forest & (xx>=540) & (xx<978) & (yy>=far_line), 620, 'bay'),
              (terrain_forest & (xx<=624) & (yy>=west_line), 595, 'west')]
    for mask, population, region in stands:
        zone_y,zone_x=np.nonzero(mask)
        taken=0
        # Thin marginal trees and mature crowns occur in loose, overlapping
        # clumps. Dense patches alternate with small clearings within a slope.
        for idx in np.random.default_rng(4735+population).permutation(len(zone_y)):
            if taken >= population:
                break
            x,y=int(zone_x[idx]),int(zone_y[idx])
            depth=surface.depth_at(x,y)
            if depth is None or (blocked[y,x] and depth<48):
                continue
            opening=(math.sin(x*.027+y*.064)+.67*math.sin(x*.047-y*.039)
                     +.36*math.cos(x*.061+y*.017))
            if opening>1.13 and rng.random()<.81:
                continue
            if region=='bay':
                hp=rng.triangular(11,34,22)
            else:
                hp=rng.triangular(18,52,34)*max(.72,min(1.12, 256/depth))
            if y-hp < surface.silhouette[x]+1:
                continue
            if not blocked[y,x] and sum(terrain_forest[max(0,int(y-t*hp)),x] for t in (.19,.47,.78))<2:
                continue
            wp=hp*rng.triangular(.12,.265,.19)
            # Root spacing also considers the older growth from the first pass.
            # These are 3D stands; crowns in different rows can overlap in projection.
            bx,by=x//12,y//13
            close=(other for j in range(by-1,by+2) for i in range(bx-1,bx+2)
                   for other in occupied.get((i,j),()))
            if any(abs(x-o[0])<(wp+o[2])*.36 and abs(y-o[1])<hp*.18 for o in close):
                continue
            root=np.asarray(world_at(x,y,depth))
            h=world_at(x,y-hp,depth)[1]-root[1]
            rad=world_at(x+wp,y,depth)[0]-root[0]
            if root[1]<-.10:
                continue
            root[1]-=h*.055
            if region=='bay':
                # Sunlit alpine larches form a narrow yellow-green belt at
                # the distant landing, interspersed with juvenile spruces.
                col=(132,154,46) if rng.random()<.65 else (76,110,46)
            elif blocked[y,x]:
                col=(22,56,53)
            else:
                col=filtered[max(0,int(y-hp*.37)),x]
            occupied.setdefault((bx,by),[]).append((x,y,wp))
            accepted.append((root,h,rad,col))
            taken+=1

    # Out-of-frame stands on the two approaches form tall parallax landmarks.
    # Trees here remain fully modelled in side views and reflected views.
    for strip in STRIPS:
        if strip.name == 'massif':
            continue
        for _ in range(155):
            x = rng.uniform(strip.left+3,-10) if strip.name=='west' else rng.uniform(1934,strip.right-3)
            top, floor = surface.top(strip.name,x),surface.bottom(strip.name,x)
            t = rng.uniform(.35, .98)
            y = top + t*(floor-top)
            depth = float(surface.depth(strip.name,x,y))
            root = np.asarray(world_at(x,y,depth))
            h = rng.uniform(1.9, 6.2)*(1-.21*t)
            shade = rng.uniform(.72, 1.24)
            col = np.array([25,55,52])*shade
            accepted.append((root,h,h*rng.uniform(.112,.20),col))
    return accepted


def read_triangles(path):
    vertices, faces = [], []
    with path.open(encoding='ascii') as stream:
        for row in stream:
            if row.startswith('v '):
                vertices.append(tuple(map(float,row.split()[1:4])))
            elif row.startswith('f '):
                faces.append(tuple(int(v.split('/')[0])-1 for v in row.split()[1:4]))
    return np.asarray(vertices)[np.asarray(faces,dtype=int)]


def east_crest_grove(directory,surface):
    from common import C,S,FOCAL,CAMERA_HEIGHT
    path=directory/'terrain_east_forest.obj'
    if not path.is_file(): return []
    tri=read_triangles(path)
    if not len(tri): return []
    x,y,z=tri.mean(axis=1).T
    y=y-CAMERA_HEIGHT
    forward=-y*S-z*C
    u=np.rint(960+FOCAL*x/forward).astype(int).clip(0,1919)
    v=np.rint(640-FOCAL*(y*C-z*S)/forward).astype(int).clip(0,703)
    area=np.abs(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])[:,1])
    weight=area*np.maximum(0,surface.east_spruces[v,u]-.50)
    if not np.any(weight): return []
    rng=np.random.default_rng(71128)
    trees=[]
    for face in rng.choice(len(tri),235,p=weight/weight.sum()):
        a,b,c=tri[face]
        t=math.sqrt(rng.random())
        root=(1-t)*a+t*b+t*rng.random()*(c-b)
        h=rng.uniform(2.1,5.7)
        trees.append((root,h,h*rng.uniform(.14,.22),(18,57,61)))
    return trees


def backside_groves(directory, rng):
    """Distribute roots by *area* on the rolling shoulder behind each ridge."""
    out = []
    for path in sorted(directory.glob('terrain_*_meadow.obj')):
        tri=read_triangles(path)
        if not len(tri):
            continue
        normal = np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]); area = np.linalg.norm(normal,axis=1)
        centers = tri.mean(axis=1)
        facing = np.abs(normal[:,1])/np.maximum(area,1e-10)
        weights = area*np.clip((facing-.30)/.55,0,1) * (centers[:,1] > .1)
        if not np.any(weights):
            continue
        cdf = np.cumsum(weights)
        count = 280 if 'massif' in path.name else 470
        for _ in range(count):
            i = min(len(tri)-1, int(np.searchsorted(cdf,cdf[-1]*rng.random())))
            u,v=rng.random(),rng.random()
            if u+v>1:
                u,v=1-u,1-v
            root = tri[i,0]*(1-u-v)+tri[i,1]*u+tri[i,2]*v
            h = rng.triangular(2.4,8.8,4.4)
            root[1] -= .12
            # Beyond the basin ridge the photograph contains no colour samples.
            # Blend two locally plausible families of mountain spruce and larch.
            tint = np.array([34,61,48])*(1+.12*math.sin(root[0]*.045+root[2]*.021))
            tint *= rng.uniform(.78,1.41)
            out.append((root,h,h*rng.uniform(.105,.195),tint))
    return out


def needle_swatches(trees):
    # Six families of *linear* daylight albedos. The photographic colour guides
    # tree species only. Lighting and shadow are evaluated again from every view.
    palette=np.array([(.014,.046,.028),(.021,.061,.037),(.029,.069,.044),
                      (.035,.079,.029),(.074,.131,.029),(.125,.180,.030)])
    gen=np.random.default_rng(43981)
    ids=[]
    for _,_,_,col in trees:
        r,g,b=col
        if g>54 and b < .70*g:
            family=5 if r > .80*g and g>105 else 4
        elif b < .84*g:
            family=3
        elif b > .95*g:
            family=gen.choice((0,1,2))
        else:
            family=gen.choice((0,1,3))
        ids.append(family*8+gen.integers(8))
    w,h=34,52
    yy,xx=np.mgrid[0:h,0:w]; atlas=np.zeros((8*h,8*w,3),dtype=np.uint8)
    for i in range(64):
        color=palette[min(5,i//8)]*(.73+.074*(i%8))
        phase=gen.uniform(0,6.3)
        # UV is local relative to a whorl; broken downward chevrons and short
        # longitudinal streaks stay attached to the foliage when the camera moves.
        ribs=np.cos((yy*.70+np.abs(xx-w/2)*.71)+phase+.56*np.sin(xx*.78+phase))
        fibers=gen.normal(0,.057,(h,w))+np.sin(xx*2.7-yy*.80)*.038
        v=(.96+.084*ribs+fibers+.045*np.cos(yy*.23+phase))[:,:,None]
        atlas[(i//8)*h:(i//8+1)*h,(i%8)*w:(i%8+1)*w]=np.rint(255*srgb_encode(color*v)).astype('uint8')
    return atlas,ids


def spray_opacity():
    """Linear coverage of a single feather-shaped, needled branchlet in each cell."""
    rng=np.random.default_rng(964003)
    w,h=34,52
    x,y=np.meshgrid(np.linspace(-1,1,w),np.linspace(0,1,h))
    result=np.zeros((8*h,8*w),dtype=np.uint8)
    for i in range(64):
        spine=.055*np.sin(y*8+rng.uniform(0,6.28))
        distance=np.abs(x-spine)
        width=.12+.85*np.sin(math.pi*np.clip((y+.06)/1.12,0,1))**.64
        needles=np.cos(y*109+distance*18+rng.uniform(0,6.28)+.48*np.sin(x*17))
        edge=width*(.79+.16*needles+.07*rng.uniform(-1,1,(h,w)))
        cover=np.clip((edge-distance)*14+.5,0,1)
        result[(i//8)*h:(i//8+1)*h,(i%8)*w:(i%8+1)*w]=np.uint8(np.rint(255*cover))
    return np.repeat(result[:,:,None],3,axis=2)


def model_valley_forest(ctx, surface, surveyed):
    rng=random.Random(6819774)
    valley=visible_groves(ctx,surface,rng)
    back=backside_groves(ctx.assets,rng)
    trees=surveyed+valley+back
    needle_image,pal_ids=needle_swatches(trees)
    east=east_crest_grove(ctx.assets,surface)
    _,east_ids=needle_swatches(east)
    east_start=len(trees)
    trees.extend(east)
    pal_ids.extend(east_ids)
    canopy=Needles(); trunks=Needles(); sprays=Needles()

    def add(mesh, p, n, uv):
        mesh.vertices.append(p); mesh.uv.append(uv); mesh.normals.append(n)
        return len(mesh.vertices)

    for tree_index,((base,h,r,_), idx) in enumerate(zip(trees,pal_ids)):
        x,y,z=base; idx=int(idx)
        phase=rng.uniform(0,math.tau)
        lean_x,lean_z=r*rng.uniform(-.25,.25),r*rng.uniform(-.25,.25)
        detailed=tree_index<len(surveyed) or tree_index>=east_start
        layers=rng.randrange(5,7) if detailed else (4 if (-z < 160 or rng.random() < .2) else 3)
        levels=[]
        for high,rmul in ((-.05,.070),(.29,.062),(.73,.026)):
            ring=[]
            for j in range(5):
                ang=phase+math.tau*j/5; ca,sa=math.cos(ang),math.sin(ang)
                ring.append(add(trunks,(x+ca*r*rmul+lean_x*high,y+high*h,z+sa*r*rmul+lean_z*high),
                                (ca,.04,sa),(.04+.92*(.5+.5*ca),min(.97,max(.02,high+.06)))))
            levels.append(ring)
        for lo,hi in zip(levels,levels[1:]):
            for j in range(5):
                k=(j+1)%5
                trunks.faces.extend([(lo[j],hi[j],lo[k]),(lo[k],hi[j],hi[k])])

        for layer in range(layers):
            low=.15+.73*layer/layers
            high=min(1.,low+1.62/layers) if layer < layers-1 else 1.
            phi=phase+2.4*layer
            boughs=rng.randrange(6,9) if detailed else (rng.randrange(4,7) if -z>160 else rng.randrange(5,8))
            def tile_uv(u,v):
                return ((idx%8+.035+.93*u)/8,1-(idx//8+.025+.95*v)/8)
            apex=add(canopy,(x+lean_x*high,y+h*high,z+lean_z*high),(0,1,0),tile_uv(.5,.04))
            ring=[]
            for j in range(2*boughs):
                a=phi+math.pi*(j+rng.uniform(-.16,.16))/boughs; ca,sa=math.cos(a),math.sin(a)
                inner=j%2
                level=low+rng.uniform(.035,.082) if inner else low+rng.uniform(-.054,.028)
                rad=r*(1.-low)**.77*(rng.uniform(.35,.66) if inner else rng.uniform(.82,1.17))
                if detailed:
                    # The core accounts for interior foliage. Its outer profile
                    # is broken up by separate, drooping, all-around sprays.
                    rad*=.52
                ring.append(add(canopy,(x+lean_x*level+rad*ca,y+h*level,z+lean_z*level+rad*sa),
                                (.61*ca,.79,.61*sa),tile_uv(.5+.46*ca,.68 if inner else .99)))
            for j in range(len(ring)):
                canopy.faces.append((apex,ring[(j+1)%len(ring)],ring[j]))

            if detailed:
                for j in range(boughs):
                    angle=phi+math.tau*(j+rng.uniform(-.18,.18))/boughs
                    ca,sa=math.cos(angle),math.sin(angle)
                    length=r*(1-low)**.77*rng.uniform(.88,1.36)
                    half_width=length*rng.uniform(.26,.43)
                    rise=min(.15, .89-low)*rng.uniform(.72,1.12)
                    drop=rng.uniform(.013,.053)
                    def spray_vertex(radius,side,level,u,v):
                        point=(x+lean_x*level+ca*length*radius-sa*half_width*side,
                               y+h*level,z+lean_z*level+sa*length*radius+ca*half_width*side)
                        norm=(ca*.34-sa*side*.29,.88,sa*.34+ca*side*.29)
                        return add(sprays,point,norm,tile_uv(u,v))
                    stem=spray_vertex(.06,0,low+rise,.50,.04)
                    left=spray_vertex(.50,-1,low+.026,.03,.54)
                    keel=spray_vertex(.54,0,low+.060,.50,.57)
                    right=spray_vertex(.55,1,low+.018,.97,.55)
                    end=spray_vertex(1.05,0,low-drop,.50,.98)
                    sprays.faces.extend([(stem,keel,left),(stem,right,keel),
                                         (keel,end,left),(keel,right,end)])

    canopy.write(ctx.assets/'forest_world_needles.obj'); trunks.write(ctx.assets/'forest_world_bark.obj')
    sprays.write(ctx.assets/'forest_world_sprays.obj')
    ntex='assets/forest_whorls.ppm'
    write_p3(ctx.assets/'forest_whorls.ppm',needle_image)
    yy,xx=np.mgrid[0:96,0:48]; gen=np.random.default_rng(39211)
    furrows=np.sin(xx*1.53+yy*.030+.6*np.cos(yy*.07))*.15+gen.normal(0,.085,(96,48))
    bark=np.clip(np.array([.049,.029,.018])[None,None,:]*(1+furrows[:,:,None]),0,1)
    btex='assets/forest_trunks.ppm'
    write_p3(ctx.assets/'forest_trunks.ppm',np.rint(255*srgb_encode(bark)).astype('uint8'))
    mats={k:{'type':'diffuse','texture':v,'texture_filter':'bilinear'} for k,v in
          [('spruce_world_whorls',ntex),('spruce_world_trunks',btex)]}
    write_p3(ctx.assets/'forest_spray_coverage.ppm',spray_opacity())
    mats['spruce_needle_sprays']={'type':'diffuse','texture':ntex,'texture_filter':'bilinear',
                                  'opacity_map':'assets/forest_spray_coverage.ppm'}
    meshes=[{'mesh':'assets/forest_world_needles.obj','position':[0,0,0],'material':'spruce_world_whorls'},
            {'mesh':'assets/forest_world_bark.obj','position':[0,0,0],'material':'spruce_world_trunks'},
            {'mesh':'assets/forest_world_sprays.obj','position':[0,0,0],'material':'spruce_needle_sprays'}]
    print(f'  Forest: {len(surveyed)} surveyed, {len(valley)} approach and slope trees, '
          f'{len(back)} back-slope and {len(east)} east-crest trees; '
          f'{len(canopy.faces)+len(trunks.faces)+len(sprays.faces)} triangles', flush=True)
    return mats,meshes
