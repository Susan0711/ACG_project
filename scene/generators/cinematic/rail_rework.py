"""Steep, forested gorge with a recessed tunnel and textured masonry."""
import argparse
import math
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import zoom

from common import Meshes, camera, describe, emit, matte, point, scene, sky
from launch_scene import texture
from rail_scene import track, train, viaduct


class TexturedMeshes(Meshes):
    def write(self, output):
        objects=super().write(output)
        for material,vertices in self.vertices.items():
            if not material.startswith(('stone-','cliff','scree')):
                continue
            points=np.asarray(vertices)
            faces=np.asarray(self.faces[material])-1
            triangles=points[faces]
            major=np.argmax(np.abs(np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])),axis=1)
            width,height=(3.8,2.5) if material.startswith('stone') else (17,21)
            uv=np.empty((len(faces),3,2))
            for axis,(u,v) in enumerate(((2,1),(0,2),(0,1))):
                mask=major==axis
                uv[mask,:,0]=triangles[mask,:,u]/width
                uv[mask,:,1]=triangles[mask,:,v]/height
            with (output/f'meshes/{material}.obj').open('w',encoding='ascii',newline='\n') as stream:
                np.savetxt(stream,points,fmt='v %.9g %.9g %.9g')
                np.savetxt(stream,uv.reshape(-1,2),fmt='vt %.9g %.9g')
                for n,tri in enumerate(faces+1):
                    stream.write('f '+' '.join(f'{i}/{3*n+j+1}' for j,i in enumerate(tri))+'\n')
        return objects


def surface_textures(output,rng,rock):
    size=384
    yy,xx=np.mgrid[0:size,0:size]/size
    base=np.zeros((size,size))
    for res,weight in [(6,.50),(13,.28),(31,.17),(64,.08),(192,.035)]:
        noise=rng.random((res,res))
        base+=(zoom(noise,size/res,order=1,mode='wrap')[:size,:size]-.5)*weight
    fine=rng.normal(0,.04,base.shape)
    rows=np.floor((yy+.010*base)*7)
    column=(xx*6+rows*.5+base*.18)%1
    row=((yy+.010*base)*7)%1
    joints=(np.minimum(row,1-row)<.043)|(np.minimum(column,1-column)<.032)
    blocks=np.sin(rows*3.23+np.floor(xx*6+rows*.5)*8.17)
    grey=.59+.28*base+.055*blocks-fine*.3
    grey[joints]*=.66
    masonry=np.stack((grey*1.045,grey,grey*.926),axis=-1)
    texture(output/'masonry.ppm',Image.fromarray(np.uint8(np.clip(masonry,0,1)*255)))
    if rock is not None and rock.is_file():
        original=Image.open(rock).convert('RGB').resize((512,512),Image.Resampling.LANCZOS)
        texture(output/'cliff.ppm',original)
    else:
        layers=.42+.30*(base+fine)+.085*np.sin(18*math.pi*(yy+.12*xx+.18*base))
        layers[np.cos(2*math.pi*(xx*7+yy*.65+base))>.935]*=.73
        tint=np.stack((layers*1.055,layers*1.02,layers*.95),axis=-1)
        texture(output/'cliff.ppm',Image.fromarray(np.uint8(np.clip(tint,0,1)*255)))


def portal(mesh):
    origin=track(60,27)
    slope=math.atan(.0076*80)
    direction=np.array([math.cos(slope),0,math.sin(slope)])
    across=np.array([-math.sin(slope),0,math.cos(slope)])
    def local(u,y,z):
        return origin+[0,y,0]+direction*u+across*z
    for i in range(24):
        a,b=((i+j)*math.pi/24 for j in (0,1))
        inner=[local(0,3.05+2.34*math.sin(t),2.34*math.cos(t)) for t in (a,b)]
        outer=[local(-.08,3.05+3.18*math.sin(t),3.18*math.cos(t)) for t in (a,b)]
        rear=[local(13,3.05+2.34*math.sin(t),2.34*math.cos(t)) for t in (a,b)]
        mesh.polygon(f'stone-{i%5}',inner[0],inner[1],outer[1],outer[0])
        mesh.polygon('tunnel',inner[0],rear[0],rear[1],inner[1])
        finish=[local(1+2*math.sin(t),5.5+4.9*math.sin(t),5.75*math.cos(t)) for t in (a,b)]
        mesh.polygon('cliff',outer[0],outer[1],finish[1],finish[0])
    for sign in (-1,1):
        mesh.box('stone-2',local(0,1.53,sign*2.74),(.6,3.06,.80),slope)
        mesh.box('tunnel',local(6,1.53,sign*2.43),(12,3.06,.19),slope)
        mesh.polygon('cliff',local(0,3.05,sign*3.12),local(0,-1,sign*3.12),
                     local(2,-4,sign*5.65),local(2,5.5,sign*5.75))
    mesh.box('tunnel',local(12,2.75,0),(.4,5.5,4.85),slope)


def gorge(mesh,rng):
    z_grid=np.linspace(-185,189,104)
    y_grid=np.linspace(-46,89,69)
    forest=[]
    for side in (-1,1):
        def wall(y,z):
            height=(y+46)/135
            ridge=math.sin(z*.045+side)+.47*math.sin(z*.119+side*1.9)+.23*math.cos(z*.25-y*.21)
            inward=(1-height)*(-9+6*math.cos(z*.054+side))
            x=side*(68+inward+ridge*6+6.7*math.sin(7.3*height+z*.034)+2.2*math.cos(y*.37+z*.13))
            if side==1:
                fade=math.exp(-((y-30)/21)**2-((z-track(60)[2])/19)**2)
                x=x*(1-fade)+61.5*fade
            return x
        p=np.array([[(wall(y,z),y+.50*math.sin(z*.75+y*.62),z) for z in z_grid] for y in y_grid])
        for iy in range(len(y_grid)-1):
            for iz in range(len(z_grid)-1):
                y,z=y_grid[iy],z_grid[iz]
                if side==1 and 25<y<37 and abs(z-track(60)[2])<5.3:
                    continue
                q=p[iy:iy+2,iz:iz+2]
                quad=(q[0,0],q[0,1],q[1,1],q[1,0])
                mesh.polygon('cliff',*(quad if side==1 else quad[::-1]))
                shelf=(p[iy+1,iz,0]-p[iy,iz,0])*side
                if shelf>.76 and y>-1 and rng.random()<.19:
                    forest.append((q[1,0][0]-side*.35,y-1.0,z,rng.uniform(3.5,11.4)))
        for iz in range(len(z_grid)-1):
            a,b=p[-1,iz],p[-1,iz+1]
            def outer(pt):
                return pt[0]+side*74,pt[1]+18+8*math.sin(pt[2]*.07),pt[2]
            mesh.polygon('scree',a,b,outer(b),outer(a))
    def bend(z):
        return 9*math.sin(z*.026)+7*math.cos(z*.056)
    for z,z_next in zip(z_grid,z_grid[1:]):
        for x1,x2,material in [(-75,-2.45,'scree'),(-2.45,2.45,'river'),(2.45,75,'scree')]:
            y=-44.7+(.16 if material=='scree' else 0)
            mesh.polygon(material, (bend(z)+x1,y,z),(bend(z_next)+x1,y,z_next),
                         (bend(z_next)+x2,y,z_next),(bend(z)+x2,y,z))
    for _ in range(1170):
        z,x=rng.uniform(-168,131),rng.uniform(-61,60)
        if abs(x-bend(z))>=4.6:
            forest.append((x,-44.75,z,rng.uniform(4,18)))
    x_back,z_back=np.linspace(-80,90,55),np.linspace(-219,-71,58)
    def ridge(x,z):
        taper=math.exp(-((z+169)/54)**2)
        return -43.5+taper*(83+31*math.sin(x*.044+.2)+12*math.sin(x*.105-z*.063)+5*math.cos(z*.22+x*.045))
    for k in range(len(z_back)-1):
        a,b=z_back[k:k+2]
        for l,r in zip(x_back,x_back[1:]):
            mesh.polygon('back-ridge',(l,ridge(l,a),a),(l,ridge(l,b),b),(r,ridge(r,b),b),(r,ridge(r,a),a))
    for _ in range(530):
        x,z=rng.uniform(-70,71),rng.uniform(-214,-75)
        forest.append((x,ridge(x,z)-.15,z,rng.uniform(5,15)))
    return forest


def conifers(mesh,forest,rng):
    for x,y,z,height in forest:
        root=np.array([x,y,z])
        mesh.beam('bark',root,root+[.045*height,height,0],.019*height,5,.0025*height)
        phase=rng.uniform(0,math.tau)
        material=f'needles-{rng.integers(3)}'
        for layer in range(8):
            fraction=.22+layer*.093
            origin=root+[.043*fraction*height,fraction*height,0]
            radius=height*(.245-.205*fraction)*rng.uniform(.70,1.27)
            for branch in range(5):
                angle=phase+branch*math.tau/5+layer*.88+rng.uniform(-.30,.30)
                direction=np.array([math.cos(angle),0,math.sin(angle)])
                across=np.array([-direction[2],0,direction[0]])
                tip=origin+direction*radius*rng.uniform(.74,1.18)+[0,-.09*radius,0]
                mid=origin+.56*radius*direction
                mesh.polygon(material,origin+[0,.11*radius,0],mid+across*.37*radius,
                             tip,mid-across*.31*radius)
                mesh.polygon(material,origin+[0,.31*radius,0],mid+[0,-.30*radius,0],tip)


def run(output,rock=None):
    output.mkdir(parents=True,exist_ok=True)
    rng=np.random.default_rng(867203)
    mesh=TexturedMeshes()
    viaduct(mesh,rng)
    for bay in range(10):
        x=-62.38+13*bay
        angle=math.atan(.0076*(x+20))
        for j in range(12):
            y=-42.4+j*3.37
            mesh.box(f'stone-{j%5}',track(x,y),(2.26-.035*j,3.38,6.5),angle)
    train(mesh)
    conifers(mesh,gorge(mesh,rng),rng)
    portal(mesh)
    surface_textures(output,rng,rock)
    bridge={'type':'principled','texture':'masonry.ppm','texture_filter':'mipmap','roughness':.82}
    cliff={'type':'principled','texture':'cliff.ppm','texture_filter':'mipmap','roughness':.86}
    colors={'ballast':(.107,.095,.081),'ties':(.075,.048,.027),'steel':(.33,.34,.37),
            'bogie':(.02,.026,.035),'roof':(.34,.34,.34),'red':(.71,.018,.029),
            'red-top':(.55,.028,.033),'silver':(.77,.75,.70),'window-frame':(.026,.023,.022),
            'window':(.025,.066,.081),'wheel':(.048,.046,.049),'tunnel':(.014,.018,.023),
            'bark':(.066,.046,.033),'needles-0':(.045,.099,.051),'needles-1':(.025,.073,.049),
            'needles-2':(.057,.117,.071),'river':(.10,.21,.22),'back-ridge':(.093,.151,.141)}
    materials={key:matte(value,.23 if key in {'window','red','roof','steel','river'} else .73)
               for key,value in colors.items()}
    materials.update({f'stone-{i}':bridge for i in range(5)})
    materials.update({'cliff':cliff,'scree':cliff,'headlight':emit((3,2.15,1.2)),'warm-window':emit((.19,.12,.065))})
    ambient=sky(output,'gorge-dawn.pfm',(.17,.32,.55),(.45,.55,.63),(.04,.072,.079),(.52,.30,.15),4.55,detail=True)
    lights=[ambient,point((-89,126,131),(82000,55000,34000)),point((29,103,-85),(5100,8100,12800))]
    medium={'type':'height_linear','min':[-101,-50,-132],'max':[105,23,160],'density':.031,'density_top':0,
            'albedo':.91,'puffs':[dict(center=c,radius=r,peak=p) for c,r,p in
                        [((-24,-2,30),(47,14,51),.016),((27,-10,60),(48,20,39),.025),
                         ((-6,5,-22),(42,9,37),.011),((20,-6,-61),(37,18,36),.016)]]}
    views=[((-38,61,127),(7,11,2),51,'俯看峡谷和河床'),
           ((-88,49,112),(10,14,0),48,'沿桥看向崖洞和云中的桥墩'),
           ((-53,42,142),(4,7,1),45,'远一点，保留完整下潜的高墩'),
           ((3,54,142),(7,13,1),48,'对岸车顶稍高机位，雾谷入画'),
           ((-65,31,139),(10,8,0),47,'较低山肩拍拱洞纵深'),
           ((-42,68,140),(5,10,0),51,'抬高视线保留险壁和河道')]
    objects=mesh.write(output)
    for i,(position,target,fov,label) in enumerate(views,1):
        view=camera(position,target,fov)
        scene(output,f'shot-{i:02}',view,materials,objects,lights,medium)
        scene(output,f'clear-{i:02}',view,materials,objects,lights)
    describe(output,[{'file':f'shot-{i:02}.json','description':s[-1],'horizontal_fov':s[-2]}
                     for i,s in enumerate(views,1)])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('--rock',type=Path)
    args=parser.parse_args()
    run(args.output,args.rock)
