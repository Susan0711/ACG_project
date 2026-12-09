"""Build the red-stripe, cobalt cylinder and hollow optical-glass still life."""
from scene_tools import Camera, Scene, V, unit, turn
import numpy as np
import math

def clip(poly, evaluate):
    result=[]
    for a,b in zip(poly,poly[1:]+poly[:1]):
        va,vb=evaluate(*a),evaluate(*b)
        if va>=0: result.append(a)
        if (va>=0)!=(vb>=0):
            t=va/(va-vb)
            result.append((a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])))
    return result

def reflectance(srgb,factor):
    rgb = np.asarray(srgb, dtype=float)/255
    lin = np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)*factor
    return np.clip(255*np.where(lin<.0031308,12.92*lin,1.055*lin**(1/2.4)-.055),0,255)

def pigment(scene,name,base,amount,seed):
    rng=np.random.default_rng(seed)
    detail=rng.normal(0,1,(320,320,1))
    scene.texture(name,reflectance(np.array(base)[None,None,:]*(1+amount*detail),.22))

def caustic_floor(s,center,r):
    # Precompute the transmitted irradiance of a narrow left-hand beam on the floor.
    # Four Snell interfaces bound the glass and air cavity. Deposit exiting photons
    # on the horizontal receiver, then use that illumination with the blue pigment.
    direction=unit([.68,-.76,.18])
    u=unit(np.cross(direction,[0,1,0])); v=unit(np.cross(direction,u))
    step=np.linspace(-1.25,1.25,440)
    U,W=np.meshgrid(step,step);U=U.ravel();W=W.ravel()
    O=V(center)-direction*4+U[:,None]*u+W[:,None]*v
    D=np.broadcast_to(direction,O.shape).copy();good=np.ones(len(O),bool)
    weights=np.exp(-.5*((U/.47)**2+(W/.23)**2))
    cavity=V(center)+[0,-.105,0]
    for side,ctr,radii,eta in [(1,center,[r,r,r],1/1.49),(1,cavity,[1.54,1.54,1.405],1.49),
                             (-1,cavity,[1.54,1.54,1.405],1/1.49),(-1,center,[r,r,r],1.49)]:
        radii=V(radii);Q=O-V(ctr)
        a=np.sum((D/radii)**2,axis=1);b=np.sum(Q*D/radii**2,axis=1)
        det=b*b-a*(np.sum((Q/radii)**2,axis=1)-1);good&=det>=0
        t=(-b-side*np.sqrt(np.maximum(det,0)))/a;O+=D*t[:,None]
        normal=(O-ctr)/radii**2*side;normal/=np.linalg.norm(normal,axis=1)[:,None]
        cos=-np.sum(D*normal,axis=1);k=1-eta**2*(1-cos*cos);good&=k>=0
        D=eta*D+(eta*cos-np.sqrt(np.maximum(k,0)))[:,None]*normal
        O+=1e-6*D
    good&=D[:,1]<-.01
    hits=O[good]-D[good]*(O[good,1]/D[good,1])[:,None]
    x0,x1,z0,z1=-1.55,5.0,-5.5,3.2
    n=448
    density,_,_=np.histogram2d(hits[:,2],hits[:,0],bins=n,range=((z0,z1),(x0,x1)),weights=weights[good])
    freq=np.fft.fftfreq(n);fx,fz=np.meshgrid(freq,freq)
    smooth=np.fft.ifft2(np.fft.fft2(density)*np.exp(-2*np.pi**2*6.5**2*(fx*fx+fz*fz))).real
    gain=1+np.maximum(0,smooth/smooth.max())*2.8
    rng=np.random.default_rng(47)
    base=np.array([153,185,213])[None,None,:]*(1+.021*rng.normal(size=(n,n,1)))
    # A warm paper sweep immediately behind the globe keeps the lower transmission
    # neutral. Its feathered edge is hidden by the silhouette from the hero camera.
    xx,zz=np.meshgrid(np.linspace(x0,x1,n),np.linspace(z1,z0,n))
    fade=np.clip((-.54-zz)/1.7,0,1)
    mix=np.exp(-((xx-.77)/1.10)**4)*fade*fade*(3-2*fade)
    base=base*(1-mix[:,:,None])+np.array([235,217,188])*mix[:,:,None]
    scaled=reflectance(base,.22*(1+.50*mix[:,:,None])*gain[::-1,:,None])
    s.texture("blue_caustic_receiver",scaled)
    def paving(a,b,c,d,mat,uv):
        s.face("studio_floor",mat,[(a,0,c),(a,0,d),(b,0,d),(b,0,c)],uv=uv)
    for a,b,c,d in [(-30,x0,-20,18),(x1,30,-20,18),(x0,x1,-20,z0),(x0,x1,z1,18)]:
        paving(a,b,c,d,"powder_blue",[(a/2,c/2),(a/2,d/2),(b/2,d/2),(b/2,c/2)])
    paving(x0,x1,z0,z1,"blue_caustic_receiver",[(0,0),(0,.99999),(.99999,.99999),(.99999,0)])

def glass_seam(s,cam,ctr,radius):
    # A fine polished seam where the two blown hemispheres meet.
    axis=unit(cam.origin-ctr);dist=np.linalg.norm(cam.origin-ctr)
    e=unit(np.cross([0,1,0],axis)); k=unit(np.cross(axis,e))
    center=ctr+axis*radius**2/dist
    big=radius*math.sqrt(1-(radius/dist)**2)-.024
    def n(t,u):return (e*math.cos(t)+k*math.sin(t))*math.cos(2*math.pi*u)+axis*math.sin(2*math.pi*u)
    def p(t,u):return center+big*(e*math.cos(t)+k*math.sin(t))+.020*n(t,u)
    s.materials["glass_edge"]=dict(type="emissive",color=[.43,.53,.57])
    s.rings("fused_edge","glass_edge",p,n,np.linspace(0,math.tau,241),12)
    def lip(t,u):
        return center+axis*.035+(big+.021)*(e*math.cos(t)+k*math.sin(t))+.011*n(t,u)
    s.materials["pale_edge"]=dict(type="emissive",color=[.48,.52,.53])
    s.rings("polished_lip","pale_edge",lip,n,np.linspace(0,math.tau,241),10)

def make():
    cam=Camera(2.57,8.2,5.7,1550)
    s=Scene("glass_study",cam)
    pigment(s,"powder_blue",(153,185,213),.025,5)
    pigment(s,"ultramarine",(11,32,117),.03,7)
    pigment(s,"ivory",(228,209,189),.014,13)
    pigment(s,"vermilion",(238,28,7),.018,17)
    s.diffuse("paper_edge",[.083,.072,.060])
    s.materials["studio_wall"]=dict(type="emissive",color=[.188,.163,.139])
    s.diffuse("blue_block",[.075,.115,.155])
    s.materials["crystal"]=dict(type="glass",ior=1.49)
    l=cam.floor(150,647);r=cam.floor(1435,742)
    side=unit(r-l);norm=unit(np.cross(side,[0,1,0]))
    at=lambda x,y:cam.plane(x,y,norm,l)
    panel=[(365,-1550),(1602,-1550),(1435,742),(150,647)]
    # The two boundaries are modelled as a printed ribbon on a backlit panel.
    # Outside the optical shell the stripe continues in straight segments.
    left=[(-2000,-2188),(210,0),(598,384),(662,460),(716,517),(787,584),(889,650),(946,675),(1026,705),(1130,757),(2600,2160)]
    right=[(-2000,-2082),(436,0),(718,241),(758,286),(789,327),(838,375),(889,432),(1004,522),(1093,583),(1153,580),(1223,536),(1431,715),(2600,1715)]
    for col,base in [("paper",(5.9,3.8,2.5)),("ink",(6.0,.052,.009))]:
        for j in range(12):
            factor=.83+.22*(1-j/11)
            s.materials[f"{col}_{j}"]=dict(type="emissive",color=(V(base)*factor).tolist())
    cuts=sorted(set([-2000,2600,*[v[0] for v in left],*[v[0] for v in right],*range(-90,1650,130)]))
    for x0,x1 in zip(cuts,cuts[1:]):
        slab=clip(clip(panel,lambda x,y:x-x0),lambda x,y:x1-x)
        if len(slab)<3:continue
        lh=lambda x:np.interp(x,*zip(*left))
        rh=lambda x:np.interp(x,*zip(*right))
        for ink,poly in [("paper",clip(slab,lambda x,y:y-lh(x))),
                         ("ink",clip(clip(slab,lambda x,y:lh(x)-y),lambda x,y:y-rh(x))),
                         ("paper",clip(slab,lambda x,y:rh(x)-y))]:
            if len(poly)<3:continue
            pts=[at(x,y) for x,y in poly]
            if np.dot(np.cross(pts[1]-pts[0],pts[2]-pts[0]),norm)<0:pts.reverse()
            j=int(np.clip(((x0+x1)/2)/1500*11,0,11))
            s.face("striped_panel",f"{ink}_{j}",pts)
    planepts=[at(x,y) for x,y in panel]
    back=[v-.12*norm for v in planepts]
    for i,v in enumerate(planepts):
        s.face("panel_edge","paper_edge",[v,planepts[(i+1)%4],back[(i+1)%4],back[i]])
    s.face("panel_back","ivory",back)
    s.face("cyclorama","studio_wall",[(-30,0,-12),(30,0,-12),(30,14,-12),(-30,14,-12)])

    s.materials["warm_sweep"]=dict(type="emissive",color=[4.15,2.85,2.18])
    s.face("left_sweep","warm_sweep",[(l[0]-18,0,l[2]-.16),(l[0]+3,0,l[2]-.16),(l[0]+3,16,l[2]-.16),(l[0]-18,16,l[2]-.16)])
    pos=cam.floor(297,807); depth=np.dot(pos-cam.origin,cam.fwd)
    rad=118*depth/1550
    axis_top=cam.plane(289,495,[0,0,1],pos)[1]
    shape=[(0,0),(0,rad*.98),(.013,rad),(.027,rad),(axis_top-.01,rad),
           (axis_top,rad*.995),(axis_top,rad*.97),(axis_top,0)]
    turn(s,"cobalt_cylinder","ultramarine",shape,pos,steps=128)
    pigment(s,"ultramarine_cap",(44,54,133),.022,31)
    key=("cobalt_cylinder","ultramarine")
    side_tris=[]; top_tris=[]
    for tri in s.mesh[key]:
        (top_tris if min(v[0][1] for v in tri)>axis_top-.006 else side_tris).append(tri)
    s.mesh[key]=side_tris;s.mesh["cobalt_top","ultramarine_cap"]=top_tris
    # The low block continues off the left edge, as in the reference composition.
    corner=cam.floor(149,711)
    s.box("pastel_block","blue_block",corner+[-3.1,0,0],corner+[0,1.10,2.6])

    center=V([.655,1.72,-.065]); radius=1.72
    caustic_floor(s,center,radius)
    glass_seam(s,cam,center,radius)
    s.ellipsoid("optical_shell","crystal",center,[radius]*3,steps=132,levels=68)
    s.ellipsoid("air_cavity","crystal",V(center)+[0,-.105,0],[1.54,1.54,1.405],steps=132,levels=68,inside=True)
    s.materials["smoke_film"]=dict(type="diffuse",color=[.0005,.0006,.00065],opacity=.18)
    s.ellipsoid("neutral_inner_coating","smoke_film",V(center)+[0,-.105,0],[1.52,1.52,1.38],steps=100,levels=50)
    # A bank of rear-left lamps and a restrained front fill light the opaque subjects.
    for x,y,z,weight in [(-8.3,7.3,-3.5,.30),(-7.65,7.0,-3.2,.24),(-8.85,7.6,-3.85,.22),(-8.1,8.05,-3.2,.24)]:
        s.point([x,y,z],(V([5700,6000,6950])*weight).tolist())
    s.point([-4.0,5.3,5.7],[960,1080,1340])
    s.point([4.5,4.7,4.6],[155,187,240])
    # Project the ends of a vertical stripbox through the law of reflection. This
    # locates the physical lamp in the left studio wing, outside the camera frame.
    s.materials["strip_light"]=dict(type="emissive",color=[61,64,68])
    boxcorners=[]
    for px,py in [(699,310),(716,308),(670,456),(657,458)]:
        D=unit(cam.ray(px,py));OC=cam.origin-center
        b=np.dot(OC,D); t=-b-math.sqrt(b*b-np.dot(OC,OC)+radius**2)
        P=cam.origin+t*D; normal=unit(P-center); reflected=D-2*np.dot(D,normal)*normal
        boxcorners.append(P+reflected*((-6.6-P[0])/reflected[0]))
    if np.dot(np.cross(boxcorners[1]-boxcorners[0],boxcorners[2]-boxcorners[0]),center-boxcorners[0])<0:
        boxcorners.reverse()
    s.face("vertical_stripbox","strip_light",boxcorners)
    s.point([5.3,4.5,-5.0],[390,427,500])
    s.save()

if __name__=="__main__": make()

