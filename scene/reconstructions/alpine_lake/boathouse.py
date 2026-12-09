"""Surveyed timber boathouse. Reference-image coordinates are in the 1920 x 1280 master."""
from math import cos, radians, sin, tan

import numpy as np
from PIL import Image

from common import srgb_encode, world_at, write_p3


EYE = np.array([0., 2.8, 0.])
FOCAL = 640 / tan(radians(47 / 2))
TILT = np.arctan(15 / FOCAL)
UP = np.array([0., 1., 0.])


def unit(v):
    return v / np.linalg.norm(v)


def project(p):
    x, y, z = p - EYE
    distance = -sin(TILT) * y - cos(TILT) * z
    return (960 + FOCAL * x / distance,
            640 - FOCAL * (cos(TILT) * y - sin(TILT) * z) / distance)


def ray_at(x, y):
    return np.asarray(world_at(x, y, 1.0)) - EYE


def intersect_plane(pixel, point, normal):
    ray = ray_at(*pixel)
    return EYE + ray * (np.dot(point - EYE, normal) / np.dot(ray, normal))


def at_height(pixel, height):
    return intersect_plane(pixel, np.array([0., height, 0.]), UP)


class Part:
    """UVs are local to the timber, glazing or roof; the camera is only used for surveying."""
    def __init__(self, name, color, swatch=None, scale=(1.28,.39), vertical=False, glass=False):
        self.name, self.color, self.swatch = name, color, swatch
        self.scale, self.vertical, self.glass = scale, vertical, glass
        self.tris = []
        self.uvs = []
        self.axes = None
        self.offset = (0., 0.)

    def tri(self, a, b, c):
        normal = np.cross(b-a,c-a)
        if np.linalg.norm(normal) > 1.e-9:
            self.tris.append((a, b, c))
            if self.swatch:
                if self.axes:
                    u, v = self.axes
                elif abs(unit(normal)[1]) > .85:
                    u, v = np.array([1.,0.,0.]), np.array([0.,0.,1.])
                else:
                    u, v = unit(np.cross(UP,normal)), UP
                if self.vertical:
                    u, v = v, u
                self.uvs.extend([(np.dot(p,u)/self.scale[0] + self.offset[0],
                                  np.dot(p,v)/self.scale[1] + self.offset[1]) for p in (a,b,c)])

    def quad(self, a, b, c, d):
        self.tri(a, b, c)
        self.tri(a, c, d)

    def save(self, ctx):
        pts = [p for tri in self.tris for p in tri]
        name = 'house_' + self.name
        materials = {'type': 'diffuse', 'color': self.color}
        faces = np.arange(len(pts)).reshape(-1, 3) + 1
        if self.swatch:
            # Rectangles are small pieces of uninterrupted wood/stone. Mirror-periodic tiling
            # removes edge seams; retaining only luminance removes the photograph's color cast.
            patch = ctx.photo.crop(self.swatch).convert('L').resize((128,48),Image.Resampling.LANCZOS)
            block = np.asarray(patch, dtype=float)
            rgb = np.block([[block, block[:,::-1]],[block[::-1],block[::-1,::-1]]])
            yy,xx=np.indices(rgb.shape)
            p=xx/rgb.shape[1]*2*np.pi
            q=yy/rgb.shape[0]*2*np.pi
            fibres=q*21+.70*np.sin(p+q)+.36*np.cos(2*p-q)
            long_grain=.90+.105*np.sin(fibres)+.073*np.cos(2.3*q*10+.34*np.cos(p))
            density = (.54+.46*np.clip((rgb+6)/(np.median(rgb)+6), .28,2.3)**1.20)*long_grain
            radiance = np.clip(density[:,:,None]*np.array(self.color),0,1)
            write_p3(ctx.assets/(name+'.ppm'),np.rint(255*srgb_encode(radiance)).astype(np.uint8))
            materials = {'type':'diffuse','texture':f'assets/{name}.ppm','texture_filter':'mipmap'}
        if self.glass:
            materials = {'type':'principled','color':self.color,'metallic':.14,'roughness':.22}
        with (ctx.assets / (name + '.obj')).open('w', encoding='ascii') as mesh:
            mesh.write('o ' + name + '\n')
            for x, y, z in pts:
                mesh.write(f'v {x:.7f} {y:.7f} {z:.7f}\n')
            if self.swatch:
                for u,v in self.uvs:
                    mesh.write(f'vt {u:.8f} {v:.8f}\n')
            for a, b, c in faces:
                if self.swatch:
                    mesh.write(f'f {a}/{a} {b}/{b} {c}/{c}\n')
                else:
                    mesh.write(f'f {a} {b} {c}\n')
        return name, materials, {'mesh': f'assets/{name}.obj', 'position': [0, 0, 0], 'material': name}


def quad_grid(part, a, b, c, d, nx=8, ny=4):
    """Subdivide for perspective-correct camera registration of the source texels."""
    grid = []
    for j in range(ny + 1):
        v = j / ny
        grid.append([((1 - u) * a + u * b) * (1 - v) + ((1 - u) * d + u * c) * v
                     for u in np.linspace(0, 1, nx + 1)])
    for j in range(ny):
        for i in range(nx):
            part.quad(grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i])


def spar(part, a, b, radius, sides=6):
    axis = unit(b - a)
    side = np.cross(axis, UP if abs(axis[1]) < .96 else np.array([0., 0., 1.]))
    side = unit(side) * radius
    cross = np.cross(axis, side)
    ring = [side * cos(t) + cross * sin(t) for t in np.linspace(0, 2*np.pi, sides, endpoint=False)]
    for off, nxt in zip(ring, ring[1:] + ring[:1]):
        part.quad(a + off, a + nxt, b + nxt, b + off)
        part.tri(a, a + nxt, a + off)
        part.tri(b, b + off, b + nxt)


def field_scan(a,b,top,windows):
    """Convert a surveyed silhouette and window rectangles to distances on one vertical wall."""
    axis=unit(b-a)
    n=unit(np.cross(axis,UP))
    point=lambda x,y: intersect_plane((x,y),a,n)
    local=lambda p: (float(np.dot(p-a,axis)),p[1])
    ceiling=[local(point(x,y)) for x,y in top]
    ceiling[0]=(0.,ceiling[0][1])
    ceiling[-1]=(np.linalg.norm(b-a),ceiling[-1][1])
    openings=[]
    for x0,x1,y0,y1 in windows:
        i,h=local(point(x0,y1))
        j,k=local(point(x1,y0))
        openings.append((i,j,h,k,'window'))
    return point,ceiling,openings


def lap_wall(a,b,center,ceiling,openings,palette,frame,pane,shutter,split=None):
    """Individually modeled lap siding, wall openings, recessed sashes, sills and timber trim."""
    axis=unit(b-a)
    n=unit(np.cross(axis,UP))
    if np.dot(n,center-(a+b)/2)>0:
        n=-n
    def pos(x,h,d=.0):
        return a+axis*x+UP*(h-a[1])+n*d
    def ceiling_h(x):
        return np.interp(x,[p[0] for p in ceiling],[p[1] for p in ceiling])
    def rect(part,x0,x1,y0,y1,depth):
        part.quad(pos(x0,y0,depth),pos(x1,y0,depth),pos(x1,y1,depth),pos(x0,y1,depth))
    def frame_box(part,x0,x1,h0,h1,d0,d1):
        ring=[pos(x0,h0,d0),pos(x1,h0,d0),pos(x1,h1,d0),pos(x0,h1,d0)]
        front=[v+n*(d1-d0) for v in ring]
        part.quad(*front)
        for i in range(4):
            part.quad(ring[i],ring[(i+1)%4],front[(i+1)%4],front[i])
    pitch=.096
    span=np.linalg.norm(b-a)
    for row,base in enumerate(np.arange(a[1],max(y for _,y in ceiling),pitch)):
        rowtop=base+pitch
        cuts={0.,span,*[x for x,y in ceiling]}
        cuts.update([t for o in openings for t in o[:2]])
        cuts.update(np.arange(.65+(row%3)*.84,span,2.65))
        if split: cuts.add(split[0])
        cuts=sorted(x for x in cuts if 0<=x<=span)
        for start,end in zip(cuts,cuts[1:]):
            if end-start<.0001:continue
            xmid=(start+end)/2
            aperture=next((o for o in openings if o[0]<xmid<o[1]),None)
            bands=[(base,rowtop)]
            if aperture and aperture[2]<rowtop and aperture[3]>base:
                bands=[(base,min(rowtop,aperture[2])),(max(base,aperture[3]),rowtop)]
            pool=split[1] if split and xmid>split[0] else palette
            index=(row*5+int((xmid+row%3*.84)/2.65))%len(pool)
            mat=pool[index]
            mat.offset=(row*.237%1, row*.417%1)
            for low,high in bands:
                if high-low<.0003:continue
                x0,x1=start,end
                h0,h1=ceiling_h(x0),ceiling_h(x1)
                if max(h0,h1)<=low+.0001:continue
                if min(h0,h1)<low:
                    cross=x0+(x1-x0)*(low-h0)/(h1-h0)
                    if h0<low: x0,h0=cross,low
                    else: x1,h1=cross,low
                h0,h1=min(high,h0),min(high,h1)
                # A 13 mm bevel at the downward edge casts a shadow on the board below.
                z=lambda h:.003+.012*(1-(h-base)/pitch)
                mat.quad(pos(x0,low,z(low)),pos(x1,low,z(low)),
                         pos(x1,h1,z(h1)),pos(x0,h0,z(h0)))
                mat.quad(pos(x0,low,.001),pos(x1,low,.001),pos(x1,low,z(low)),pos(x0,low,z(low)))
                if abs(low-base)<.00001 and min(h0,h1)>low+.005:
                    frame.quad(pos(x0,low,z(low)+.0004),pos(x1,low,z(low)+.0004),
                               pos(x1,low+.004,z(low+.004)+.0004),pos(x0,low+.004,z(low+.004)+.0004))
    for x0,x1,h0,h1,kind in openings:
        width=x1-x0
        if kind=='door':
            step=width/8
            for j in range(8):
                frame_box(shutter,x0+j*step,x0+(j+1)*step-.003,h0,h1,-.072,-.059)
            frame_box(frame,x0,x1,h0+.13,h0+.20,-.061,-.036)
            frame_box(frame,x0,x1,h1-.23,h1-.16,-.061,-.036)
            handle=x1-.085
            frame_box(frame,handle-.035,handle+.036,h0+.66,h0+.683,-.056,-.018)
            for hinge in (h0+.17,h1-.195):
                frame_box(frame,x0+.015,x0+.137,hinge-.012,hinge+.012,-.032,-.018)
        else:
            rect(pane,x0,x1,h0,h1,-.078)
            if width>.21:
                frame_box(frame,(x0+x1)/2-.008,(x0+x1)/2+.008,h0,h1,-.074,-.052)
            frame_box(frame,x0,x1,(h0+h1)/2-.007,(h0+h1)/2+.007,-.074,-.052)
        rim=.022 if width<.28 else .033
        frame_box(frame,x0-rim,x0,h0-rim,h1+rim,-.078,.036)
        frame_box(frame,x1,x1+rim,h0-rim,h1+rim,-.078,.036)
        frame_box(frame,x0-rim,x1+rim,h1,h1+rim,-.078,.036)
        frame_box(frame,x0-rim*1.5,x1+rim*1.5,h0-rim,h0,-.078,.058)
        if width>.24 and kind=='window':
            for xs in (x0-width*.40-rim,x1+rim):
                for j in range(3):
                    w=width*.4/3
                    frame_box(shutter,xs+j*w,xs+(j+1)*w-.001,h0,h1,.020,.036)
    for x in (.018,span-.019):
        frame_box(frame,x-.018,x+.018,a[1]-.025,ceiling_h(x),.019,.047)


def shingle_slope(roof_parts,felt,ridge0,ridge1,eave0,eave1,rng):
    across=unit(ridge1-ridge0)
    down=unit(eave0-ridge0)
    normal=unit(np.cross(across,down))
    if normal[1]<0:normal=-normal
    def surface(u,v,n):
        return (1-v)*((1-u)*ridge0+u*ridge1)+v*((1-u)*eave0+u*eave1)+normal*n
    felt.quad(ridge0,ridge1,eave1,eave0)
    rows=max(2,round(np.linalg.norm(eave0-ridge0)/.18))
    cols=max(3,round(np.linalg.norm(ridge1-ridge0)/.19))
    for row in range(rows):
        for j in range(-1,cols):
            u0=(j+(row%2)*.50)/cols
            u1=min(1,u0+1/cols-.00035)
            u0=max(0,u0)
            if u1-u0<.0003:continue
            v0=row/rows
            v1=min(1,(row+1)/rows+rng.uniform(-.08,.08)/rows)
            mat=roof_parts[rng.integers(len(roof_parts))]
            mat.axes=(across,down)
            mat.offset=(rng.random(),rng.random())
            a,b,c,d=surface(u0,v0,.001),surface(u1,v0,.001),surface(u1,v1,.017),surface(u0,v1,.017)
            mat.quad(a,b,c,d)
            felt.quad(c,d,d-normal*.014,c-normal*.014)
            mat.quad(a,d,d-normal*.014,a-normal*.001)


def deck(part, underside, rail, posts, top, handrails):
    a,b,c,d=top
    count=max(3,round(np.linalg.norm(b-a)/.145))
    for i in range(count):
        x=(i+.010)/count
        y=(i+.986)/count
        ring=[(1-x)*a+x*b,(1-y)*a+y*b,(1-y)*d+y*c,(1-x)*d+x*c]
        part.axes=(unit(ring[3]-ring[0]),unit(b-a))
        part.offset=(i*.443%1,i*.389%1)
        part.quad(*ring)
        for j in (1,3):
            p,q=ring[j],ring[(j+1)%4]
            part.quad(p,q,q-UP*.030,p-UP*.030)
    part.axes=None
    down = UP * .10
    underside.quad(*(p - down for p in top))
    for i in range(4):
        a, b = top[i], top[(i+1)%4]
        quad_grid(part, a, b, b - down, a - down, 7, 1)
    for start, end, count in handrails:
        a, b = top[start], top[end]
        for t in np.linspace(0, 1, count):
            p = a + t * (b-a)
            spar(posts, p - UP*1.08, p + UP*.02, .047, 7)
            spar(rail, p, p + UP*.46, .021, 4)
        for yoff in (.25, .45):
            spar(rail, a + UP*yoff, b + UP*yoff, .019, 5)


def boat(parts, a, b, beam):
    """Open rowing boat lofted across eleven ribs, with gunwales and transverse benches."""
    hull, liner, timber = parts
    direction = unit(b - a)
    width_axis = unit(np.cross(direction, UP))
    sections = []
    for t in np.linspace(0, 1, 12):
        halfwidth = beam * (.026 + .974 * sin(np.pi*t)**.67) / 2
        origin = (1-t)*a + t*b + UP * (.075 * abs(2*t - 1)**2)
        sections.append([origin - width_axis*halfwidth,
                         origin - width_axis*halfwidth*.76 - UP*.100,
                         origin - UP*.20,
                         origin + width_axis*halfwidth*.76 - UP*.100,
                         origin + width_axis*halfwidth])
    for j, (a, b) in enumerate(zip(sections[:-1],sections[1:])):
        for i in range(4):
            hull.quad(a[i], b[i], b[i+1], a[i+1])
        liner.quad(a[1] + UP*.014, b[1] + UP*.014, b[3] + UP*.014, a[3] + UP*.014)
        for i in (0,4):
            spar(timber, a[i] + UP*.004, b[i] + UP*.004, .012, 5)
        if j in (3,6,8):
            liner.quad(a[0], a[4], a[4] + direction*.10, a[0] + direction*.10)


def build(ctx):
    rng=np.random.default_rng(9820)
    red_grain=(1280,743,1323,754)
    brown_grain=(1535,748,1594,759)
    faded_grain=(1411,743,1457,754)
    shingle_grain=(1462,646,1514,652)
    red=[Part('gable'+str(i),[r,r*.35,r*.28],red_grain) for i,r in enumerate([.30,.34,.38])]
    umber=[Part('window_wall'+str(i),[r,r*.29,r*.115],brown_grain)
           for i,r in enumerate([.160,.197,.241,.302])]
    faded=[Part('silvered_planks'+str(i),[r,r*.92,r*.90],faded_grain) for i,r in enumerate([.071,.089])]
    rear_siding=[Part('rear_siding'+str(i),[r,r*.57,r*.31],brown_grain) for i,r in enumerate([.064,.076,.089])]
    shingles=[Part('shingle_roof'+str(i),[r,r*1.15,r*1.37],shingle_grain,(.28,.22)) for i,r in enumerate([.23,.265,.300,.340,.380])]
    gable,side=red[1],umber[1]
    boards = Part('decks',[.093,.083,.077],faded_grain)
    trim = Part('trim',[.054,.033,.019],brown_grain)
    rust = Part('chimney_iron',[.105,.042,.018])
    piles = Part('pile_grain',[.030,.027,.024],faded_grain,(.86,.30),vertical=True)
    dark = Part('aged_timber',[.018,.013,.010],brown_grain)
    smoked = Part('smoked_wood',[.006,.005,.004],brown_grain)
    tar = Part('tarred_boarding',[.0029,.0049,.0039],faded_grain,vertical=True)
    panes=Part('window_panes',[.005,.013,.018],glass=True)
    frame=Part('window_frames',[.044,.026,.014],brown_grain,(.72,.18))
    zinc = Part('rail', [.0088, .021, .031])
    ochre = Part('ochre_hulls', [.029, .0082, .0044])
    walnut = Part('walnut_hulls', [.017, .0070, .0040])
    benches = Part('boat_benches', [.017, .0080, .0040])
    # The near corner is fixed by the floor and its reflection, whose midpoint is the waterline.
    floor = .73
    left, near, right = [at_height(pixel, floor) for pixel in [(1202, 767), (1470, 816), (1796, 773)]]
    back = left + right - near
    center=(left+right)/2
    rear,front_edge,front_holes = field_scan(left,near,[(1202,662),(1270,639),(1470,691)],
                                              [(1248,1269,690,721),(1337,1361,674,735)])
    wall,side_edge,side_holes = field_scan(near,right,[(1470,692),(1796,679)],
                  [(1483,1498,704,730),(1531,1546,702,728),(1579,1592,702,725),
                   (1606,1618,702,724),(1635,1646,701,722),(1677,1688,700,720),
                   (1710,1720,699,719),(1760,1769,698,715)])
    grey_start=np.dot(rear(1385,731)-left,unit(near-left))
    lap_wall(left,near,center,front_edge,front_holes,red,frame,panes,gable,split=(grey_start,faded))
    lap_wall(near,right,center,side_edge,side_holes,umber,frame,panes,side)
    # Full-height boarding and configurable, open recesses on the two rear elevations.
    left_eave = rear(1202,662)
    near_eave = rear(1470,691)
    right_eave = wall(1796,679)
    back_eave = back + UP*(left_eave[1]-floor)
    ell=np.linalg.norm(near-right)
    gwidth=np.linalg.norm(near-left)
    back_windows=[(s,s+.48,1.33,1.99,'window') for s in (1.04,3.25,5.68)]
    lap_wall(left,back,center,[(0,left_eave[1]),(ell,back_eave[1])],back_windows,
             rear_siding,frame,panes,rear_siding[0])
    rear_peak=(front_edge[1][0],front_edge[1][1])
    end_doors=[(.71,1.44,.734,2.08,'door'),(2.10,2.67,1.30,1.96,'window'),(3.90,4.31,1.36,1.94,'window')]
    lap_wall(back,right,center,[(0,back_eave[1]),rear_peak,(gwidth,right_eave[1])],
             end_doors,rear_siding,frame,panes,rear_siding[1])
    smoked.quad(left, near, right, back)
    # Eaves are measured in the image. The ridge and far eave retain the slope of the timber roof.
    depth_ridge = -rear(1255,637)[2] - .20
    depth_near = -near[2] - .22
    depth_right = -right[2] + .22
    rr0 = np.array(world_at(1252, 619, depth_ridge))
    e0 = np.array(world_at(1486, 679, depth_near))
    e1 = np.array(world_at(1829, 670, depth_right))
    # The far ridge varies slightly in height, as seen in the surviving roof line.
    rr1 = np.array(world_at(1560, 620, depth_ridge + (depth_right-depth_near)))
    roof_n = unit(np.cross(e0-rr0, rr1-rr0))
    rear0 = np.array(world_at(1187, 659, -left[2]+.25))
    rear1 = rear0 + (rr1-rr0)
    shingle_slope(shingles,smoked,rr0,rr1,e0,e1,rng)
    shingle_slope(shingles,smoked,rr0,rr1,rear0,rear1,rng)
    spar(trim,rr0+.020*UP,rr1+.020*UP,.036,6)
    down = UP * .092
    for a, b in [(rr0,e0),(e0,e1),(rear0,rr0),(rr1,e1),(rear1,rr1),(rear0,rear1)]:
        quad_grid(trim, a, b, b-down, a-down, 10, 1)
    # Soffits close the wedge between the overhanging shingles and the inset walls.
    gable_peak = rear(1270, 639)
    dark.quad(e0-down, rr0-down, gable_peak, near_eave)
    dark.quad(rr0-down, rear0-down, left_eave, gable_peak)
    dark.quad(e0-down, e1-down, right_eave, near_eave)
    dark.quad(rear0-down, rear1-down, back_eave, left_eave)
    end_peak=back+unit(right-back)*rear_peak[0]+UP*(rear_peak[1]-floor)
    dark.quad(rr1-down,e1-down,right_eave,end_peak)
    dark.quad(rear1-down,rr1-down,end_peak,back_eave)
    # Fascia and piles follow the measured spacing, including the open near corner.
    for a,b,material in [(left,near,gable),(near,right,side),(right,back,dark),(back,left,dark)]:
        quad_grid(material, a + UP*.005, b + UP*.005, b - UP*.063, a - UP*.063, 10, 1)
    for a,b,projected_x in [(left,near,[1205,1294,1407]),(near,right,[1498,1596,1720,1775])]:
        x0,y0 = project(a)
        x1,y1 = project(b)
        for x in projected_x:
            floor_y = y0 +(y1-y0)*(x-x0)/(x1-x0)
            p = at_height((x,floor_y),floor)
            spar(piles, p-UP*.98, p+UP*.005, .066, 9)
            if x in (1407,1720):
                brace_end = p + unit(b-a)*.48
                spar(piles, p-UP*.54, brace_end,.035,5)
    for a,b in [(left,back),(back,right)]:
        for f in (.06,.36,.66,.96):
            p=(1-f)*a+f*b
            spar(piles,p-UP*.97,p,.065,8)
    # A narrow maintenance gallery serves the door on the rear gable.
    forward=unit(np.cross(unit(right-back),UP))
    if np.dot(forward,center-back)>0:forward=-forward
    g0,g1=back-forward*.026,right-forward*.026
    walkway=[g0,g1,g1+forward*.80,g0+forward*.80]
    deck(boards,dark,zinc,piles,[p+UP*.05 for p in walkway],[(2,3,6),(3,0,2)])
    # The shadowed slip extends behind the piles into the water: its dark, damp boarding
    # blocks the sunlit distant bank underneath the enclosed part of the boathouse.
    footprint = [left, near, right, back]
    center = sum(footprint) / 4
    inset = [center+(q-center)*.87 - UP*.08 for q in footprint]
    for edge,(a,b) in enumerate(zip(inset,inset[1:]+inset[:1])):
        count=max(5,round(np.linalg.norm(b-a)/.16))
        for j in range(count):
            s=(j+.009)/count
            t=(j+.991)/count
            if edge>=2 and (.22<s<.41 or .62<s<.83):continue
            p,q=(1-s)*a+s*b,(1-t)*a+t*b
            inner=unit(center-(p+q)/2)*.024
            tar.offset=(j*.329%1,j*.289%1)
            tar.quad(p,q,q-UP*.88+inner,p-UP*.88+inner)
            tar.quad(q,q+inner,q-UP*.88+2*inner,q-UP*.88+inner)
    for t in (.32,.68):
        start=(1-t)*left+t*near
        end=(1-t)*back+t*right
        a=.17*end+.83*start+UP*(.17-floor)
        b=.86*end+.14*start+UP*(.17-floor)
        boat((walnut,smoked,dark),a,b,.62)
    for t in (.20,.52,.83):
        a = (1-t)*left+t*near - UP*.135
        b = (1-t)*back+t*right - UP*.135
        spar(smoked,a,b,.090,4)
    for t in np.linspace(.1,.9,9):
        p = (1-t)*near+t*right
        spar(dark, p-UP*.055, p+unit(near-left)*.14-UP*.055, .038, 4)
    # Both walkways are independent closed decks. Front and outer handrail members stay open.
    deck(boards,dark,zinc,dark,[at_height(p,.78) for p in [(1090,742),(1205,762),(1204,738),(1147,730)]],
         [(0,1,4),(3,0,3),(2,3,2)])
    deck(boards,dark,zinc,dark,[at_height(p,.78) for p in [(1795,772),(1932,792),(1943,768),(1797,751)]],
         [(0,1,3),(3,2,4)])
    # Anchor the chimney shoe to the pitched plane, and build the flue and its rain cap independently.
    chimney = intersect_plane((1350,636),rr0,roof_n)
    chimney_top = np.array(world_at(1359,581,-chimney[2]))
    spar(rust,chimney,chimney_top,.057,9)
    spar(rust,chimney_top-UP*.013,chimney_top+UP*.023,.084,9)
    tip = chimney_top+UP*.063
    base = chimney_top + UP*.022
    for i in range(8):
        t, s = 2*np.pi*i/8, 2*np.pi*(i+1)/8
        rust.tri(tip,base+np.array([cos(t)*.095,0,sin(t)*.095]),
                 base+np.array([cos(s)*.095,0,sin(s)*.095]))
    # Rowboats sit below the walkways, each at its own depth and mooring angle.
    for materials,p,q,beam,level in [
        ((ochre,benches,dark),(1060,764),(1138,762),.43,.18),
        ((walnut,benches,dark),(1140,784),(1191,799),.61,.19),
        ((walnut,smoked,dark),(1748,814),(1885,804),.60,.16),
        ((ochre,benches,dark),(1860,835),(1936,821),.58,.17)
    ]:
        boat(materials,at_height(p,level),at_height(q,level),beam)
    mats, objects = {}, []
    for part in [*red,*umber,*faded,*rear_siding,*shingles,boards,trim,rust,piles,dark,smoked,tar,panes,frame,zinc,ochre,walnut,benches]:
        name, mat, obj = part.save(ctx)
        mats[name] = mat
        objects.append(obj)
    return mats, objects
