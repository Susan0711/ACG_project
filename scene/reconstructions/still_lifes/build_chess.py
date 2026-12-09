"""Build the fallen ebony king, turned ivory pieces and double chess clock."""
from scene_tools import Camera, Scene, V, unit, turn
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path

def linear_scale(srgb,factor):
    rgb = np.asarray(srgb,dtype=float)/255
    lin = np.where(rgb<.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)*factor
    return np.clip(255*np.where(lin<.0031308,12.92*lin,1.055*lin**(1/2.4)-.055),0,255)

def wood(s,name,base,seed,strength=.24):
    rng=np.random.default_rng(seed);n=512
    def noise(w,h):
        a=rng.normal(size=(h,w)).astype("float32")
        return np.array(Image.fromarray(a).resize((n,n), Image.Resampling.BICUBIC))
    x,y=np.meshgrid(np.arange(n)/n,np.arange(n)/n)
    warp=.018*noise(5,5)+.009*np.sin(y*12)+.012*np.sin(4*y+x*7)
    rings=np.sin((x+warp+.035*np.sin(y*4))*120)+.4*np.sin((x+warp)*273)
    field=.28*rings+.42*noise(180,5)+.30*noise(50,9)+.14*noise(n,n)
    if name=="walnut":
        ribbons=np.sin(30*np.sqrt((x+.2*noise(5,4))**2+.10*(y-.45)**2)+3*noise(7,4))
        field=.72*field+.60*ribbons+.17*noise(9,8)
    s.texture(name,linear_scale(np.array(base)[None,None,:]*np.exp(strength*field[:,:,None]),.06))

def clock_face(s):
    n=512; img=Image.new("RGB",(n,n),(211,189,148)); d=ImageDraw.Draw(img)
    try: font=ImageFont.truetype("C:/Windows/Fonts/times.ttf",62)
    except OSError: font=ImageFont.load_default(size=62)
    c=(n-1)/2
    def p(a,r): return (c+r*math.sin(a),c-r*math.cos(a))
    for i in range(60):
        a=math.tau*i/60
        d.line([p(a,223 if i%5==0 else 237),p(a,245)],fill=(73,49,34),width=4 if i%5==0 else 2)
    for i in range(1,13):
        d.text(p(math.tau*i/12,187),str(i),font=font,fill=(74,51,36),anchor="mm")
    for a,r,w in [(math.tau*10.5/60,177,32),(math.tau*7.55/12,116,23)]: d.line([(c,c),p(a,r)],fill=(40,27,20),width=w)
    d.ellipse((c-13,c-13,c+13,c+13),fill=(44,28,17))
    s.texture("clock_dial",linear_scale(np.asarray(img),.06))

def rounded_case(s,center,width,height,depth):
    x,y,z=center; w=width/2;h=height/2;r=.29
    pts=[]
    for cx,cy,a0 in [(w-r,h-r,0),(-w+r,h-r,90),(-w+r,-h+r,180),(w-r,-h+r,270)]:
        for a in np.linspace(a0,a0+90,10):
            rad=math.radians(a);pts.append((cx+r*math.cos(rad),cy+r*math.sin(rad)))
    for facez in [z,z-depth]:
        s.face("clock_case","oxblood",[(x+u,y+v,facez) for u,v in pts],
               uv=[(u/3,v/3) for u,v in pts])
    for i,(a,b) in enumerate(pts):
        c,d=pts[(i+1)%len(pts)]
        s.face("clock_case","oxblood",[(x+a,y+b,z),(x+c,y+d,z),(x+c,y+d,z-depth),(x+a,y+b,z-depth)])

def disc(s,name,mat,center,r):
    x,y,z=center
    for i in range(96):
        a,b=math.tau*i/96,math.tau*(i+1)/96
        coords=[(0,0),(math.cos(a),math.sin(a)),(math.cos(b),math.sin(b))]
        s.face(name,mat,[(x+r*u,y+r*v,z) for u,v in coords],uv=[(.5+.498*u,.5+.498*v) for u,v in coords])

def clock(s,c):
    foot=c.floor(1190,454); depth=np.dot(foot-c.origin,c.fwd); factor=depth/c.focal
    W,H=494*factor,267*factor
    x=foot[0]; z=foot[2]; y=H/2
    rounded_case(s,[x,y,z],W,H,.76)
    for side in [-1,1]:
        cen=V([x+side*W*.248,H*.50,z+.025])
        rr=H*.344
        turn(s,"dial_bezels","brass",[(0,0),(0,rr*1.05),(.05,rr*1.07),(.105,rr*1.02),(.11,rr*.99)],cen,axis=(0,0,1),steps=96)
        disc(s,"dial_faces","clock_dial",cen+[0,0,.113],rr)
        pl=[(0,0),(0,.22),(.06,.24),(.10,.16),(.42,.13),(.49,.43),(.56,.46),(.62,.4),(.64,0)]
        turn(s,"clock_buttons","brass",pl,[cen[0],H,z-.27],steps=48)

def cross_finial(s,base,axis):
    axis=unit(axis); up=unit(V([0,1,0])-axis*axis[1]); side=unit(np.cross(axis,up))
    a0=3.45
    # Long axis of the cross follows the tilted spindle; side faces are bevelled.
    outline=[(0,-.115),(.23,-.105),(.22,-.335),(.43,-.325),(.42,-.10),(.67,-.13),
             (.70,.13),(.42,.11),(.43,.33),(.22,.33),(.23,.105),(0,.105)]
    def vert(t,h,d):return base+axis*(1.04*(a0+t))+up*h+side*d
    # Concave caps use a non-overlapping central bar plus the two arms.
    for d in [-.074,.074]:
        for corners in [[(0,-.108),(.70,-.124),(.70,.124),(0,.108)],
                        [(.22,.108),(.42,.108),(.43,.33),(.22,.33)],
                        [(.22,-.108),(.22,-.330),(.43,-.325),(.42,-.108)]]:
            s.face("king_cross","ebony",[vert(t,h,d) for t,h in corners],
                   uv=[(h+.5,t) for t,h in corners])
    for i,(t,h) in enumerate(outline):
        t2,h2=outline[(i+1)%len(outline)]
        s.face("king_cross_edge","ebony", [vert(t,h,-.074),vert(t2,h2,-.074),vert(t2,h2,.074),vert(t,h,.074)])

def horse(s,base,k):
    # Elliptical cross sections sculpt the neck, poll, cheeks and muzzle.
    def body(name,mat,sections):
        rows=np.arange(len(sections),dtype=float)
        def ring(i,u,normal=False):
            x,y,rx,rz=sections[int(i)]; a=math.tau*u
            if normal:
                d=V(sections[min(len(sections)-1,int(i)+1)])-V(sections[max(0,int(i)-1)])
                tangent=V([-rx*math.sin(a),0,rz*math.cos(a)])
                t=V([d[0]+d[2]*math.cos(a),d[1],d[3]*math.sin(a)])
                return unit(np.cross(t,tangent))
            return base+k*V([x+rx*math.cos(a),y,rz*math.sin(a)])
        s.rings(name,mat,ring,lambda i,u:ring(i,u,True),rows,56)
    body("knight_neck","ivory",[(0,1.02,.65,.43),(-.05,1.23,.66,.45),(-.14,1.47,.57,.40),
          (-.24,1.77,.50,.35),(-.32,2.06,.46,.32),(-.32,2.35,.43,.30),(-.25,2.65,.38,.26),
          (-.13,2.87,.30,.23),(-.02,3.02,.20,.16),(.03,3.07,.06,.05)])
    body("knight_face","ivory",[(.65,1.99,.09,.09),(.62,2.06,.20,.17),(.55,2.19,.28,.22),
          (.43,2.35,.41,.26),(.24,2.50,.44,.30),(.09,2.70,.37,.31),(-.02,2.86,.28,.25),(-.06,2.97,.13,.12)])
    for z in [-.16,.16]:
        pts=[(-.24,2.83,z-.085),(.06,2.85,z-.09),(.07,2.88,z+.09),(-.17,2.9,z+.08),(-.12,3.26,z+.02)]
        for j in range(4):s.face("knight_ears","ivory",[base+k*V(pts[i]) for i in (j,(j+1)%4,4)])
        s.ellipsoid("knight_eyes","iron",base+k*V([.20,2.70,2*z]),k*V([.045,.036,.016]),24,12)
    for j in range(12):
        y=1.36+j*.12; x=-.64-.115*math.sin((y-1.35)*2.2)
        p=lambda a,b,c: base+k*V([a,b,c])
        s.face("knight_mane","ivory",[p(x,y,-.14),p(x,y,.14),p(x-.11,y+.24,0)])

def make():
    c=Camera(2.25,8,7.2,1530,.078,7.48)
    s=Scene("fallen_king",c)
    wood(s,"maple",(187,146,103),43,.14);wood(s,"walnut",(93,57,38),53,.27)
    wood(s,"ebony",(58,47,39),67,.27);wood(s,"oxblood",(56,24,20),91,.16)
    s.diffuse("ivory",[.039,.03,.020]);s.diffuse("iron",[.0029,.0018,.0011]);s.diffuse("brass",[.030,.0172,.0068])
    s.diffuse("stage",[.00235,.00130,.00078]);s.diffuse("dark_back",[.00037,.00021,.00013])
    s.materials["lacquer"]=dict(type="mirror",color=[.068,.061,.056],opacity=.51)
    s.materials["board_polish"]=dict(type="mirror",color=[.20,.18,.17],opacity=.12)
    clock_face(s)
    s.box("table","stage",[-28,-.18,-31],[28,-.016,10])
    s.box("backdrop","dark_back",[-38,-.21,-32],[38,28,-31.98])
    angle=math.radians(-22)
    bx=V([math.cos(angle),0,-math.sin(angle)])
    bz=V([math.sin(angle),0,math.cos(angle)])
    center=V([.0,0,-3.7]); cell=2.42
    def sq(x,z):return center+bx*(x*cell)+bz*(z*cell)
    for i in range(-4,4):
        for j in range(-4,4):
            mat="maple" if (i+j)%2==0 else "walnut"
            pts=[sq(i,j),sq(i,j+1),sq(i+1,j+1),sq(i+1,j)]
            ox=(i*17+j*9)%13/13; oy=(i*11-j*19)%17/17
            s.face("inlaid_board",mat,pts,uv=[(ox,oy),(ox,oy+.82),(ox+1,oy+.82),(ox+1,oy)])
    s.face("board_finish","board_polish",[sq(x,z)+[0,.0011,0] for x,z in [(-4,-4),(-4,4),(4,4),(4,-4)]])
    base=V([.90,1.166,-.09]);axis=unit([-.758,-.154,.633])
    shape=[(0,0),(0,1.07),(.018,1.13),(.047,1.165),(.075,1.174),(.16,1.174),(.192,1.169),
      (.213,1.137),(.224,1.117),(.24,1.124),(.262,1.126),(.291,1.110),(.32,1.075),
      (.37,1.052),(.43,1.044),(.52,1.006),(.60,.95),(.685,.875),(.713,.857),(.735,.865),
      (.77,.865),(.804,.838),(.828,.811),(.90,.75),(1.03,.663),(1.21,.575),(1.42,.508),
      (1.63,.457),(1.85,.427),(2.00,.415),(2.11,.423),(2.16,.447),(2.18,.488),(2.20,.541),
      (2.23,.608),(2.27,.653),(2.32,.669),(2.36,.667),(2.405,.64),(2.45,.586),(2.48,.505),
      (2.51,.467),(2.54,.463),(2.56,.498),(2.59,.517),(2.63,.522),(2.665,.501),(2.686,.468),
      (2.72,.450),(2.79,.446),(2.92,.463),(3.04,.492),(3.15,.541),(3.23,.585),(3.28,.619),
      (3.32,.636),(3.36,.636),(3.391,.613),(3.413,.57),(3.42,.20),(3.432,.169),(3.474,.144),(3.50,0)]
    shape=[(t*1.04,r) for t,r in shape]
    turn(s,"king_turning","ebony",shape,base,axis,steps=120)
    turn(s,"king_varnish","lacquer",shape,base+axis*.0007,axis,steps=120,extra=.0019)
    cross_finial(s,base,axis)
    queen=c.floor(362,562);d=np.dot(queen-c.origin,c.fwd); k=d/13.82
    foot=[(0,0),(.01,1.02),(.045,1.09),(.17,1.10),(.21,1.06),(.26,1.01),(.30,1.035),
          (.36,1.045),(.40,1.01),(.46,.96),(.50,.99),(.54,1.01),(.63,.97),(.73,.87),
          (.85,.73),(1.00,.65),(1.06,.68),(1.12,.72),(1.21,.70),(1.25,.60)]
    qprofile=foot+[(1.34,.54),(1.55,.46),(1.82,.39),(2.08,.35),(2.34,.34),(2.57,.35),
       (2.64,.37),(2.67,.58),(2.70,.65),(2.77,.66),(2.82,.61),(2.85,.52),(2.89,.51),
       (2.93,.53),(2.98,.49),(3.00,.43),(3.08,.43),(3.12,.49),(3.18,.49),(3.22,.43)]
    turn(s,"queen_turning","ivory",np.array(qprofile)*k,queen,steps=96)
    def crown(t,u,n=False):
        a=math.tau*u; wave=(.5+.5*math.cos(a*9))**1.5
        r=(.425+.074*t+.18*t*t); h=(3.18+.68*t+.13*t**4*wave)
        if n:return unit([math.cos(a),-(.074+.36*t)/.68,math.sin(a)])
        return queen+k*V([r*math.cos(a),h,r*math.sin(a)])
    s.rings("queen_crown","ivory",crown,lambda t,u:crown(t,u,True),np.linspace(0,1,13),108)
    for j in range(9):
        a=math.tau*j/9
        s.ellipsoid("queen_pearls","ivory",queen+k*V([.637*math.cos(a),3.97,.637*math.sin(a)]),[k*.089]*3,24,12)
    turn(s,"queen_finial","ivory",np.array([(3.36,0),(3.36,.27),(3.59,.35),(3.78,.34),(3.91,.24),(4.02,.115),(4.06,.10)])*k,queen,steps=64)
    s.ellipsoid("queen_orb","ivory",queen+k*V([0,4.19,0]),[k*.205]*3,48,24)
    knight=c.floor(621,514); kd=np.dot(knight-c.origin,c.fwd)/15.6
    turn(s,"knight_foot","ivory",np.array([(t*.85,r*.83) for t,r in foot]+[(1.09,.61),(1.16,.62)])*kd,knight,steps=64)
    horse(s,knight,kd)
    bishop=c.floor(1456,567); bd=np.dot(bishop-c.origin,c.fwd)/14.2
    bp=[(t*.82,r*.87) for t,r in foot]+[(1.12,.45),(1.35,.36),(1.60,.32),(1.75,.32),(1.84,.35),
        (1.87,.48),(1.89,.565),(1.96,.59),(2.015,.55),(2.04,.45),(2.09,.42),(2.13,.465),(2.18,.45),
        (2.21,.37),(2.27,.36),(2.30,.408),(2.36,.46),(2.48,.513),(2.62,.53),(2.73,.51),
        (2.86,.45),(3.00,.36),(3.13,.245),(3.22,.17),(3.28,.12),(3.32,.105),(3.34,0)]
    def slit(i,u):
        t,r=bp[int(i)]; x=r*math.cos(math.tau*u)
        return t>2.64 and abs(x-(t-2.61)*.46+.14)<.068
    turn(s,"bishop_turning","ivory",np.array(bp)*bd,bishop,steps=112,skip=slit)
    inner=[(t,r*.78) for t,r in bp if t>2.4]
    turn(s,"bishop_slit","iron",np.array(inner)*bd,bishop,steps=64)
    s.ellipsoid("bishop_finial","ivory",bishop+bd*V([0,3.35,0]),[bd*.17]*3,40,20)
    clock(s,c)
    s.point([-6.8,6.8,-1.4],[2700,1390,560])
    s.point([-4.0,5.3,3.5],[370,270,195])
    s.point([-12,5.6,-6.9],[1140,593,225])
    s.point([2.6,4.4,5.0],[160,185,255])
    s.point([-7.6,6.4,-10.8],[520,342,200])
    s.point([3.5,4.0,-12.5],[155,96,52])
    for light in s.lights:
        light["intensity"]=(V(light["intensity"])*(.23/.06)).tolist()
    # Nested emitting rectangles reproduce the gradient at a diffused studio softbox.
    def graduated_card(name,center,aim,w,h,color):
        center=V(center); normal=unit(V(aim)-center); horizontal=unit(np.cross(normal,[0,1,0]))
        vertical=unit(np.cross(normal,horizontal))
        def corners(radius):
            return [center+horizontal*w*math.cos(t)*radius/2+vertical*h*math.sin(t)*radius/2 for t in np.arange(40)*math.tau/40]
        for j in range(28):
            inside=corners(j/28);outside=corners((j+1)/28)
            t=(j+.5)/28
            mat=f"{name}_{j:02d}"
            s.materials[mat]=dict(type="emissive",color=(V(color)*math.exp(-4.4*t*t)).tolist())
            for i in range(40):
                k=(i+1)%40
                s.face(name,mat,[inside[i],outside[i],outside[k],inside[k]])
    graduated_card("gold_softbox",[-3.8,8.6,-4.6],base,12.6,7.4,[114,57,19])
    graduated_card("cool_softbox",[2.4,4.6,6.9],base,9.7,4.5,[15,16,18])
    graduated_card("hair_light",[4.8,7.8,-5.4],base,2.4,5.3,[10,8,6])
    graduated_card("side_bounce",[-6.3,4.2,3.7],base,4.3,6.1,[35,15,4.5])
    # A light lacquer finish follows the smooth turned ivory surfaces as well.
    s.materials["ivory_glaze"]=dict(type="mirror",color=[.071,.061,.050],opacity=.31)
    for (name,mat),tris in list(s.mesh.items()):
        if mat!="ivory":continue
        for tri in tris:
            if all(n is not None for p,n,uv in tri):
                s.mesh[name+"_finish","ivory_glaze"].append([(p+.0016*n,n,uv) for p,n,uv in tri])
    s.save()

if __name__=="__main__":make()

