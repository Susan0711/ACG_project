"""Build a curved masonry railway viaduct and valley in project scene format."""
import argparse
import math
from pathlib import Path

import numpy as np

from common import Meshes, camera, describe, emit, matte, point, scene, sky


def track(x, y=27, offset=0):
    slope = .0076 * (x + 20)
    normal = np.array([-slope, 0, 1]) / math.hypot(1, slope)
    return np.array([x, y, .0038 * (x + 20)**2 - 8]) + normal * offset


def extrude(mesh, material, xy, half_width):
    front = [track(x, y, half_width) for x, y in xy]
    back = [track(x, y, -half_width) for x, y in xy]
    mesh.polygon(material, *front)
    mesh.polygon(material, *reversed(back))
    for i in range(len(xy)):
        j = (i+1) % len(xy)
        mesh.polygon(material, front[j], front[i], back[i], back[j])


def viaduct(mesh, rng):
    for bay in range(9):
        center = -56 + 13*bay
        for segment in range(22):
            a, b = ((segment + delta) * math.pi / 22 for delta in (0, 1))
            inner = lambda t: (center + 5.7*math.cos(t), 18.5 + 5.85*math.sin(t))
            outer = lambda t: (center + 6.3*math.cos(t), 18.5 + 6.50*math.sin(t))
            extrude(mesh, f'stone-{rng.integers(1, 5)}', [inner(a), outer(a), outer(b), inner(b)], 2.8)
            p, q = outer(a), outer(b)
            extrude(mesh, 'stone-0', [q, p, (p[0], 26.3), (q[0], 26.3)], 2.58)
        for side in (-1, 1):
            x = center+side*6.37
            for j in range(8):
                y = -2.5 + 2.75*j
                angle = math.atan(.0076*(x+20))
                mesh.box(f'stone-{rng.integers(5)}', track(x, y), (1.68 + .06*(7-j), 2.77, 6.3), angle)
            extrude(mesh, 'stone-0', [(x-.55,17),(x+.55,17),(x+.55,26.3),(x-.55,26.3)], 2.63)
    for a in np.arange(-63, 62, 1.25):
        b = a + 1.25
        extrude(mesh, 'stone-2', [(a,25.85),(b,25.85),(b,26.65),(a,26.65)], 3.05)
        extrude(mesh, 'ballast', [(a,26.65),(b,26.65),(b,27.03),(a,27.03)], 2.22)
        for side in (-1, 1):
            mesh.beam('steel', track(a,27.18,side*.76), track(b,27.18,side*.76), .058, sides=4)
        for c in (a+.22, a+.92):
            mesh.box('ties', track(c,27.05), (.18,.12,2.33), math.atan(.0076*(c+20)))


def train(mesh):
    for car, position in enumerate((-5.0, 9.2, 23.4, 37.6, 51.8)):
        angle = math.atan(.0076*(position+20))
        direction = np.array([math.cos(angle), 0, math.sin(angle)])
        width = np.array([-math.sin(angle), 0, math.cos(angle)])
        for off, y, size, material in [
            (0,27.76,(13.2,.58,2.55),'bogie'), (0,29.23,(13.3,2.58,2.62),'red'),
            (0,30.61,(12.7,.34,2.44),'roof'), (0,30.85,(10.8,.23,1.92),'red-top'),
            (0,31.04,(3.1,.22,1.24),'roof'), (0,28.13,(13.35,.10,2.66),'silver'),
        ]:
            mesh.box(material, track(position,y)+direction*off, size, angle)
        for side in (-1,1):
            for j in range(7):
                center = track(position,29.57)+direction*(-5.07+j*1.62)+width*side*1.326
                mesh.box('window-frame', center, (1.34,1.14,.032), angle)
                mesh.box('window', center+width*side*.020, (1.21,.97,.025), angle)
                if (j+car) % 4 == 1:
                    mesh.box('warm-window', center+width*side*.035, (.84,.32,.009), angle)
            for axle_x in (-4.85,-3.70,3.70,4.85):
                center = track(position,27.49)+direction*axle_x+width*side*.76
                mesh.beam('wheel', center-width*.14, center+width*.14, .30, 16)
        if car < 4:
            mesh.box('bogie', track(position,28.28)+direction*7.0, (1.20,1.42,1.58), angle)
        if car == 0:
            for sign in (-1,1):
                mesh.box('headlight',track(position,28.8)-direction*6.67+width*sign*.83,(.07,.22,.37),angle)
            mesh.box('window',track(position,29.70)-direction*6.68,(.065,.88,1.74),angle)


def land(mesh, rng):
    def floor(x,z):
        ridge=math.exp(-((z+115)/60)**2)*(.63+.25*math.sin(x*.035)+.15*math.cos(x*.073))
        cliff=math.exp(-((x-104)/34)**2)*math.exp(-((z-32)/63)**2)
        left=math.exp(-((x+100)/43)**2)*math.exp(-((z-55)/110)**2)
        return -7 + 60*ridge + 57*cliff + 30*left + 2*math.sin(x*.12)*math.cos(z*.11)

    divisions=88
    xs,zs=np.linspace(-250,242,divisions),np.linspace(-230,206,divisions)
    grid=np.array([[(x,floor(x,z),z) for x in xs] for z in zs])
    for j in range(divisions-1):
        for i in range(divisions-1):
            size=grid[j:j+2,i:i+2]
            x,z=size[0,0,0],size[0,0,2]
            variation=math.sin(x*.075+z*.023)+.68*math.sin(x*.025-z*.098)
            material=f'terrain-{int(np.clip(np.floor(2+variation),0,3))}'
            mesh.polygon(material,size[0,0],size[1,0],size[1,1],size[0,1])
    for _ in range(315):
        x,z=rng.uniform(-155,149),rng.uniform(-155,74)
        y=floor(x,z)
        if -72<x<63 and abs(z-track(x)[2])<7.5:
            continue
        if x>54 and 10<z<33 and y>20:
            continue
        height=rng.uniform(3,13)
        for level in range(5):
            low = y + height*(.18+.13*level)
            radius=height*(.235-.032*level)
            mesh.beam(f'pine-{rng.integers(3)}',(x,low,z),(x,low+height*.32,z),radius,7,.035)
        mesh.beam('ties',(x,y-.07,z),(x,y+height*.52,z),height*.029,5)
    # Round masonry portal at the bridge's tangent, with a recessed dark interior.
    center = track(60.5, 27)
    slope = math.atan(.0076*80.5)
    direction = np.array([math.cos(slope),0,math.sin(slope)])
    across = np.array([-math.sin(slope),0,math.cos(slope)])
    def portal(distance,y,z):
        return center + direction*distance + across*z + np.array([0,y,0])
    for i in range(18):
        a,b=((i+j)*math.pi/18 for j in (0,1))
        ring=[portal(0,3+math.sin(t)*size,math.cos(t)*size) for t,size in [(a,2.35),(b,2.35),(b,3.15),(a,3.15)]]
        mesh.polygon(f'stone-{1+i%4}',*ring)
        mesh.polygon('tunnel',ring[0],ring[1],ring[1]+direction*12,ring[0]+direction*12)
        angles=(a,b)
        lip=[portal(.21,3+math.sin(t)*3.16,math.cos(t)*3.16) for t in angles]
        rim=[portal(4+2.1*math.sin(3*t),3+math.sin(t)*(10+1.7*math.sin(t*7)),
                    math.cos(t)*(8.3+1.7*math.cos(t*6))) for t in angles]
        outer=[portal(18+3*math.sin(t*4),3+math.sin(t)*(20+3*math.sin(t*5)),
                      math.cos(t)*(14+2.6*math.sin(t*6))) for t in angles]
        mesh.polygon(f'terrain-{i//6}',lip[0],lip[1],rim[1],rim[0])
        mesh.polygon('terrain-1',rim[0],rim[1],outer[1],outer[0])
    for sign in (-1,1):
        mesh.box('stone-1',portal(.04,1.45,sign*2.73),(.40,3.1,.76),slope)
        mesh.box('tunnel',portal(5,1.45,sign*2.31),(10,3.1,.19),slope)
        tiers=[(3, .21, 3.16), (1, 1.05, 3.35), (-2, 1.64, 4.1), (-5, 1.2, 4.8), (-10, 2.45, 6.8)]
        for row,((y1,a,w1),(y2,b,w2)) in enumerate(zip(tiers,tiers[1:])):
            left1,left2=portal(a,y1,sign*w1),portal(b,y2,sign*w2)
            mid1,mid2=portal(4+row*.92,y1,sign*(10-row*.58)),portal(4+(row+1)*.92,y2,sign*(10-(row+1)*.58))
            right1,right2=portal(18+row,y1,sign*14),portal(19+row,y2,sign*14)
            mesh.polygon(f'terrain-{row%4}',left1,left2,mid2,mid1)
            mesh.polygon(f'terrain-{(row+1)%4}',mid1,mid2,right2,right1)
    mesh.box('tunnel',portal(10,2.7,0),(.1,5.8,4.72),slope)


def generate(output):
    output.mkdir(parents=True,exist_ok=True)
    rng=np.random.default_rng(19831125)
    mesh=Meshes()
    viaduct(mesh,rng)
    train(mesh)
    land(mesh,rng)
    colors={'ballast':(.105,.097,.083),'ties':(.075,.048,.027),'steel':(.33,.34,.37),
            'bogie':(.02,.026,.035),'roof':(.25,.26,.27),'red':(.63,.022,.036),
            'red-top':(.50,.032,.039),'silver':(.67,.66,.61),'window-frame':(.026,.023,.022),
            'window':(.023,.063,.078),'wheel':(.048,.046,.049),'tunnel':(.025,.029,.027)}
    materials={key:matte(value,.27 if key in {'window','red','roof','steel'} else .71) for key,value in colors.items()}
    materials.update({'warm-window':emit((.18,.10,.047)), 'headlight':emit((3,2.15,1.2))})
    for i, shade in enumerate((.77,.93,1.13,1.02,.85)):
        materials[f'stone-{i}']=matte(tuple(shade*v for v in (.28,.259,.224)))
    for i, value in enumerate(((.105,.133,.125),(.119,.146,.134),(.102,.118,.113),(.129,.142,.135))):
        materials[f'terrain-{i}']=matte(value)
    for i, value in enumerate(((.023,.075,.063),(.029,.095,.069),(.033,.11,.086))):
        materials[f'pine-{i}']=matte(value)
    objects=mesh.write(output)
    ambient=sky(output,'morning.pfm',(.096,.18,.34),(.26,.40,.54),(.030,.047,.062),(.50,.28,.16),4.1,detail=True)
    sun=point((-100,74,85),(33100,17800,10100))
    medium={'type':'height_linear','min':[-162,-8,-110],'max':[158,22,118],
            'density':.024,'density_top':0,'albedo':.87,
            'puffs':[{'center':list(center),'radius':list(radius),'peak':peak} for center,radius,peak in
                     [((-48,13,4),(47,6,28),.020), ((9,10,21),(52,7,29),.027),
                      ((54,16,-22),(35,3.1,19),.023),((-4,16,-27),(44,4,20),.026)]]}
    variants=[((10,39,149),(11,23,1),47,'对岸平视，强调桥弧'),
              ((45,42,158),(13,24,0),42,'从隧道一侧斜看前车'),
              ((-58,38,159),(9,24,5),43,'从车头侧斜切桥弧'),
              ((16,27,147),(13,22,1),46,'从两墩间看远松林'),
              ((-30,44,168),(10,24,-3),40,'压缩山谷与桥面'),
              ((32,54,175),(19,27,9),40,'较高山肩，让列车离开崖面轮廓'),
              ((-111,44,134),(15,24,6),42,'向纵深看入隧道，列车和桥墩逐段后退'),
              ((-85,52,132),(14,22,4),46,'更宽的谷坡与露头，保留整列车和洞口'),
              ((-112,33,118),(11,20,3),44,'低机位看到谷底与拔高的桥墩')]
    for i,(position,target,fov,description) in enumerate(variants,1):
        view=camera(position,target,fov)
        scene(output,f'shot-{i:02}',view,materials,objects,[ambient,sun],medium)
        scene(output,f'clear-{i:02}',view,materials,objects,[ambient,sun])
    describe(output,[{'file':f'shot-{i:02}.json','description':v[-1],'horizontal_fov':v[-2]} for i,v in enumerate(variants,1)])


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    generate(parser.parse_args().output)
