"""The same geometry, with cameras placed in metres in the world coordinate system."""
import copy
import json
import numpy as np


CAMERAS = {
    "east_bank": {"position":[21.0,4.6,-16.0], "target":[-19,20,-213], "fov_degrees":50},
    "on_water": {"position":[14.0,3.3,-37.0], "target":[7.3,2.9,-18.5], "fov_degrees":51},
}


def write(root,scene):
    def save(stem, data):
        (root/(stem+".json")).write_text(json.dumps(data, indent=2)+"\n",encoding="utf-8")
    save("alpine_lake",scene)
    for name,camera in CAMERAS.items():
        save("alpine_lake_"+name,dict(scene,camera=camera))
    clay=copy.deepcopy(scene)
    for key in clay["materials"]:
        v=.19 if key in ('lake_water','lake_bottom') else .43
        clay["materials"][key]={"type":"diffuse","color":[v,v,v]}
    with (root/"assets"/"clay_sky.pfm").open("wb") as f:
        f.write(b"PF\n8 4\n-1.0\n")
        a=np.zeros((4,8,3),dtype="<f4")
        a[:]=np.array([.15,.36,.90,.78], dtype="<f4")[:,None,None]
        f.write(a.tobytes())
    clay["lights"][0]={"type":"environment","map":"assets/clay_sky.pfm"}
    for light in clay["lights"][1:]:
        if light['type']=='point':
            level=float(np.mean(light['intensity']))*.68
            light['intensity']=[level]*3
    save("alpine_lake_clay",clay)
