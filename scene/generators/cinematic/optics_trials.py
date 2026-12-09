"""Small project-native scenes for checking volume lighting and refraction."""
import argparse
from pathlib import Path

from common import Meshes, camera, emit, matte, point, scene, sky


def smoke(output):
    output.mkdir(parents=True, exist_ok=True)
    meshes = Meshes()
    meshes.box('ground', (0, -.22, 0), (32, .4, 30))
    meshes.box('steel', (1.8, 2, -.45), (.11, 4, .13))
    meshes.box('steel', (2.2, 2, -.45), (.11, 4, .13))
    for height in (.6, 1.45, 2.3, 3.15, 4):
        meshes.box('steel', (2, height, -.45), (.65, .08, .4))
    objects = meshes.write(output)
    materials = {'ground': matte((.07, .1, .15)), 'steel': matte((.4, .46, .52), .45)}
    ambient = sky(output, 'night.pfm', (.015, .023, .05), (.045, .075, .13), (.01, .012, .02))
    warm = point((3.1, 2.2, 1.5), (60, 30, 12))
    view = camera((5, 2.4, 13), (0, 1.4, 0), 42)
    puffs = [((-1.6, .75, .2), (3.9, 1.1, 2.2), .72), ((.35, 1.35, -.3), (2.8, 1.9, 1.4), .75),
             ((-1.3, 1.55, .8), (1.6, 1.2, 1.5), .85), ((.8, .85, 1), (2.4, .7, 1.25), .56),
             ((-.4, 2.05, -.7), (1.1, .95, .9), .65), ((-3, 1.24, -.65), (1.4, .75, 1.3), .38)]
    medium = {'min': [-10, 0, -8], 'max': [9, 6, 7], 'density': 0, 'albedo': .9,
              'puffs': [dict(center=c, radius=r, peak=p) for c, r, p in puffs]}
    scene(output, 'side-light-on', view, materials, objects, [ambient, warm], medium)
    scene(output, 'side-light-off', view, materials, objects, [ambient], medium)


def ruler(output):
    output.mkdir(parents=True, exist_ok=True)
    meshes = Meshes()
    meshes.polygon('water', (-7, 0, -7), (-7, 0, 7), (7, 0, 7), (7, 0, -7))
    meshes.beam('ruler', (-1.9, -2.7, -.5), (.6, 1.2, -.5), .10, sides=4)
    for i in range(14):
        proportion = i / 13
        x, y = -1.9 + 2.5 * proportion, -2.7 + 3.9 * proportion
        meshes.box('tick', (x + .10, y, -.35), (.30 if i % 3 == 0 else .17, .022, .024))
    for x, z, thickness in [(1.35, .15, .20), (2.3, -.05, 1.40)]:
        meshes.box('ice', (x, -1.15, z), (.68, 1.15, thickness))
        meshes.box('tick', (x, -1.15, -.9), (.42, .85, .025))
    meshes.box('floor', (0, -3.1, 0), (13, .1, 14))
    objects = meshes.write(output)
    materials = {'water': {'type': 'glass', 'ior': 1.333}, 'ice': {'type': 'glass', 'ior': 1.31},
                 'ruler': matte((.82, .32, .055)), 'tick': emit((.68, .78, .85)), 'floor': matte((.12, .18, .21))}
    ambient = sky(output, 'day.pfm', (.36, .53, .75), (.81, .9, 1), (.14, .18, .23))
    lights = [ambient, point((-5, 5, 6), (55, 50, 42)), point((2, -1, 4), (10, 14, 16))]
    view = camera((.5, 2.2, 7.5), (0, -.7, -.45), 53)
    medium = {'min': [-7, -5, -7], 'max': [7, 0, 7], 'density': 0, 'albedo': 0,
              'absorption_rgb': [.65, .23, .095]}
    scene(output, 'water-absorption-on', view, materials, objects, lights, medium)
    scene(output, 'water-absorption-off', view, materials, objects, lights)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    output = parser.parse_args().output
    smoke(output / 'smoke')
    ruler(output / 'ruler')
