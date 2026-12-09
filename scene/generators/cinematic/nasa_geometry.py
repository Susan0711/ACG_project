"""Convert the two official NASA models to material-grouped OBJ files with Blender."""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def geometry(assembly):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for original in bpy.context.scene.objects:
        if original.type not in {'MESH', 'CURVE', 'SURFACE'} or original.hide_render:
            continue
        obj = original.evaluated_get(depsgraph)
        if not assembly:
            bounds = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
            extents = [max(p[n] for p in bounds) - min(p[n] for p in bounds) for n in range(3)]
            if max(extents) < .24 or (max(extents) < .50 and len(obj.modifiers) == 0):
                continue
            if max(extents) > 125:
                continue
        mesh = obj.to_mesh()
        mesh.calc_loop_triangles()
        try:
            yield obj, mesh
        finally:
            obj.to_mesh_clear()


def sls_material(obj, mesh, triangle, center):
    slot = mesh.materials[triangle.material_index] if triangle.material_index < len(mesh.materials) else None
    label = (slot.name if slot is not None else '').lower()
    x, y, z = center
    if 5.6 < z < 64.15 and abs(x) < 4.68 and 3.70 < math.hypot(x, y) < 4.55:
        if 'line' not in label and 'burh' not in label:
            segment = min(4, int((z - 5.6) / 12))
            return f'foam-{segment}'
    if 'black' in label or 'nozzlebk' in label:
        return 'charcoal'
    if z < 4.4:
        return 'engine'
    if 'gold' in label or 'copper' in label:
        return 'foil'
    return 'shell'


def write_models(folder, prefix, assembly, scale, offset):
    handles = {}
    counts = {}
    geometry_bounds = [[math.inf] * 3, [-math.inf] * 3]
    try:
        for obj, mesh in geometry(assembly):
            source = [obj.matrix_world @ vertex.co for vertex in mesh.vertices]
            positions = [(p.x * scale + offset[0], p.z * scale + offset[1], -p.y * scale + offset[2]) for p in source]
            uv = mesh.uv_layers.active.data if assembly and mesh.uv_layers.active else None
            by_material = {}
            for triangle in mesh.loop_triangles:
                a, b, c = (source[i] for i in triangle.vertices)
                if (b-a).cross(c-a).length_squared < 1e-14:
                    continue
                if assembly:
                    material = 'railings' if triangle.material_index == 1 else 'tower'
                else:
                    material = sls_material(obj, mesh, triangle, (a+b+c)/3)
                by_material.setdefault(material, []).append(triangle)
            for material, triangles in by_material.items():
                if material not in handles:
                    handles[material] = (folder / f'{prefix}-{material}.obj').open('w', encoding='ascii', newline='\n')
                    counts[material] = 0
                stream = handles[material]
                vertex_ids = {}
                lines = []
                for triangle in triangles:
                    elements = []
                    for vertex, loop in zip(triangle.vertices, triangle.loops):
                        key = (vertex, loop) if uv is not None else vertex
                        if key not in vertex_ids:
                            point = positions[vertex]
                            counts[material] += 1
                            vertex_ids[key] = counts[material]
                            lines.append('v %.8g %.8g %.8g\n' % point)
                            if uv is not None:
                                lines.append('vt %.8g %.8g\n' % tuple(uv[loop].uv))
                            for i, coordinate in enumerate(point):
                                geometry_bounds[0][i] = min(geometry_bounds[0][i], coordinate)
                                geometry_bounds[1][i] = max(geometry_bounds[1][i], coordinate)
                        index = vertex_ids[key]
                        elements.append(f'{index}/{index}' if uv is not None else str(index))
                    lines.append('f ' + ' '.join(elements) + '\n')
                stream.writelines(lines)
    finally:
        for stream in handles.values():
            stream.close()
    return {'files': sorted(f'{prefix}-{material}.obj' for material in counts), 'bounds': geometry_bounds}


def deck_summary(folder):
    for obj, mesh in geometry(True):
        vertices = [obj.matrix_world @ v.co for v in mesh.vertices]
        for bottom, top in [(0, .3), (.3, .6), (.6, .9), (1, 1.5), (2, 2.48)]:
            points = [v for v in vertices if bottom <= v.z < top]
            if points:
                print('launcher slice', bottom, top, len(points), [(min(v[i] for v in points), max(v[i] for v in points)) for i in (0, 1)])
    for image in bpy.data.images:
        if image.name.startswith('mobilelauncher') and image.packed_file:
            path = folder / (image.name + '.png')
            image.filepath_raw = str(path)
            image.file_format = 'PNG'
            image.save()


if __name__ == '__main__':
    source, folder = (Path(arg) for arg in sys.argv[sys.argv.index('--') + 1:])
    folder.mkdir(parents=True, exist_ok=True)
    rocket = write_models(folder, 'sls', False, 1, (0, 0, 0))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(source / 'launcher.glb'))
    deck_summary(folder)
    launcher = write_models(folder, 'launcher', True, 50, (0, 0, 0))
    (folder / 'nasa.json').write_text(json.dumps({'rocket': rocket, 'launcher': launcher}, indent=2))
