"""Verify downloaded finals, preserve linear RGB as EXR, and make QA panels."""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import OpenEXR
from PIL import Image, ImageDraw

from render_cinematic import read_pfm, write_json


SHOTS = {
    'launch': (1024, (2020, 1340, 2660, 1710)),
    'rail': (512, (1670, 820, 2310, 1190)),
    'ice': (1024, (2250, 410, 2890, 780)),
}


def panel(images, labels, path):
    width,height=images[0].size
    result=Image.new('RGB',(width*len(images),height+25),'#161c28')
    draw=ImageDraw.Draw(result)
    for i,(picture,title) in enumerate(zip(images,labels)):
        result.paste(picture,(i*width,0))
        draw.text((i*width+10,height+5),title,fill='white')
    result.save(path)


def verify_hdr(base):
    pfm=base.with_suffix('.pfm')
    exr=base.with_suffix('.exr')
    started=time.monotonic()
    converted=not exr.exists()
    radiance=np.ascontiguousarray(read_pfm(pfm),dtype=np.float32) if pfm.is_file() else None
    if converted:
        if radiance is None:
            raise FileNotFoundError(f'No linear HDR source for {base}')
        with OpenEXR.File({'compression':OpenEXR.ZIP_COMPRESSION},{'RGB':radiance}) as image:
            image.write(str(exr))
    with OpenEXR.File(str(exr)) as image:
        data=image.channels()['RGB'].pixels
        if data.shape!=(2160,3840,3) or data.dtype!=np.float32 or not np.isfinite(data).all():
            raise ValueError(f'Invalid full-resolution linear RGB data in {exr}')
        if radiance is not None and not np.array_equal(radiance,data):
            raise ValueError(f'ZIP EXR round trip changed samples from {pfm}')
    return {'size':exr.stat().st_size,'converted_locally':converted,
            'verified_equal_to_linear_pfm':radiance is not None,
            'conversion_and_verification_seconds':time.monotonic()-started}


def finish(output):
    summary={}
    for name,(spp,region) in SHOTS.items():
        folder=output/name
        base=folder/f'final-{spp}spp'
        metadata=json.loads(base.with_suffix('.json').read_text(encoding='utf-8'))
        checkpoints=metadata['checkpoints']
        if metadata['actual_spp']!=spp or sum(row['job']['spp'] for row in checkpoints)!=spp:
            raise ValueError(f'Unexpected total samples for {name}')
        assert len({row['job']['seed'] for row in checkpoints})==len(checkpoints)
        final=Image.open(base.with_suffix('.png'))
        if final.size!=(3840,2160) or final.mode!='RGB':
            raise ValueError(f'Invalid full resolution PNG for {name}')
        overview=final.resize((1280,720),Image.Resampling.LANCZOS)
        overview.save(folder/'overview.png')
        detail=final.crop(region)
        detail.save(folder/'detail-100-percent.png')
        if spp>512:
            low=Image.open(folder/'final-512spp.png').crop(region)
            panel([low,detail],['512 spp / 100%','1024 spp / 100%'],folder/'sampling-detail.png')
        compare=folder/'comparison'
        on,off=(Image.open(compare/f'{side}.ppm') for side in ('on','off'))
        if on.size!=off.size or on.size!=(1280,720):
            raise ValueError(f'Invalid comparison dimensions for {name}')
        factor=on.width/final.width
        crop=tuple(round(value*factor) for value in region)
        panel([on.resize((640,360)),off.resize((640,360))],['Effect on','Effect off'],compare/'comparison.png')
        panel([on.crop(crop),off.crop(crop)],['Effect on / 100%','Effect off / 100%'],compare/'comparison-detail.png')
        sums={key:sum(row['timings'].get(key,0) for row in checkpoints)
              for key in sorted({key for row in checkpoints for key in row['timings']})}
        summary[name]={'actual_spp':spp,'resolution':[3840,2160],'seed_list':[row['job']['seed'] for row in checkpoints],
                       'seconds':sums,'render_wall_seconds':sum(row['wall_seconds'] for row in checkpoints),
                       'gpu_peak_total_mib':max((row['peak_gpu_total_mib'] or 0 for row in checkpoints),default=0),
                       'final_export_wall_seconds':metadata['wall_seconds'],
                       'estimate':json.loads((folder/'timing/estimate.json').read_text(encoding='utf-8'))['estimates'],
                       'local_hdr':verify_hdr(base)}
    write_json(output/'timing-summary.json',summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('delivery',type=Path)
    finish(parser.parse_args().delivery)
