"""GPU measurements, scene-bound sample checkpoints and linear image export."""
import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def read_pfm(path):
    with path.open('rb') as stream:
        channels=stream.readline().strip()
        width,height=map(int,stream.readline().split())
        scale=float(stream.readline())
        if channels != b'PF' or scale != -1.0:
            raise ValueError(f'Unexpected project PFM format in {path}')
        offset=stream.tell()
    expected=width*height*12+offset
    if path.stat().st_size!=expected:
        raise ValueError(f'Invalid PFM byte count in {path}')
    return np.memmap(path,dtype='<f4',mode='r',offset=offset,shape=(height,width,3))[::-1]


def file_hash(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def fingerprint(scene_path,tracer):
    model=json.loads(scene_path.read_text(encoding='utf-8'))
    files={scene_path.name}
    for obj in model['objects']:
        if 'mesh' in obj:
            files.add(obj['mesh'])
    for material in model['materials'].values():
        files.update(path for field,path in material.items()
                     if field in {'texture','opacity_map','normal_map','roughness_map'})
    files.update(light['map'] for light in model['lights'] if 'map' in light)
    return {'tracer_sha256':file_hash(tracer),'files':{name:file_hash(scene_path.parent/name) for name in sorted(files)}}


def write_json(destination,data):
    staged=destination.with_suffix('.tmp')
    staged.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    staged.replace(destination)


def run_one(tracer,scene_path,folder,seed,spp,width,height,depth,exposure,identity):
    folder.mkdir(parents=True,exist_ok=True)
    manifest=folder/'run.json'
    linear=folder/'result.pfm'
    job={'scene':str(scene_path),'identity':identity,'spp':spp,'seed':seed,
         'width':width,'height':height,'depth':depth,'exposure':exposure,'mode':'mis','bvh':'sah'}
    if manifest.exists():
        saved=json.loads(manifest.read_text(encoding='utf-8'))
        if saved['job']!=job or file_hash(linear)!=saved['linear_sha256']:
            raise RuntimeError(f'Checkpoint configuration or checksum mismatch in {folder}')
        return saved
    attempt=folder/f'attempt-{time.time_ns()}'
    attempt.mkdir()
    command=[str(tracer),'--scene',str(scene_path),'--backend','gpu','--width',str(width),
             '--height',str(height),'--spp',str(spp),'--seed',str(seed),'--depth',str(depth),
             '--exposure',str(exposure),'--mode','mis','--bvh','sah','--linear','result.pfm']
    metrics=attempt/'gpu-memory.csv'
    with metrics.open('w') as monitor:
        query=['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits','--loop-ms=150']
        sampler=subprocess.Popen(query,stdout=monitor,stderr=subprocess.DEVNULL) if shutil.which(query[0]) else None
        started=time.monotonic()
        try:
            with (attempt/'render.log').open('w') as log:
                result=subprocess.run(command,cwd=attempt,stdout=log,stderr=subprocess.STDOUT)
        finally:
            if sampler:
                sampler.terminate()
                sampler.wait()
    duration=time.monotonic()-started
    log=(attempt/'render.log').read_text(encoding='utf-8')
    if result.returncode!=0:
        raise RuntimeError(log)
    timings={key:float(value) for key,value in re.findall(r'(?m)^(\w+_seconds)=([\d.eE+\-]+)$',log)}
    if 'gpu_sampling_span_seconds' not in timings:
        raise RuntimeError(f'GPU sampling timing missing in {attempt}')
    read_pfm(attempt/'result.pfm')
    rows=[int(row) for row in metrics.read_text().splitlines() if row.isdigit()]
    record={'job':job,'command':command,'wall_seconds':duration,'timings':timings,
            'peak_gpu_total_mib':max(rows,default=None),'memory_samples':len(rows),
            'linear_sha256':file_hash(attempt/'result.pfm')}
    (attempt/'result.pfm').replace(linear)
    (attempt/'render.log').replace(folder/'render.log')
    (attempt/'path.ppm').replace(folder/'path.ppm')
    metrics.replace(folder/'gpu-memory.csv')
    attempt.rmdir()
    write_json(manifest,record)
    print(f'{folder.name}: {spp} spp, sampling {timings["gpu_sampling_span_seconds"]:.3f}s, wall {duration:.3f}s, peak {record["peak_gpu_total_mib"]} MiB',flush=True)
    return record


def measurement(args):
    identity=fingerprint(args.scene,args.tracer)
    records={name:run_one(args.tracer,args.scene,args.output/name,args.seed,spp,width,height,
                          args.depth,args.exposure,identity)
             for name,width,height,spp in [('720p-32',1280,720,32),('4k-8',3840,2160,8)]}
    estimates={}
    for name,record in records.items():
        job=record['job']
        ratio=3840*2160*args.target/(job['width']*job['height']*job['spp'])
        sampling=record['timings']['gpu_sampling_span_seconds']
        fixed=max(0.0,record['wall_seconds']-sampling)
        estimates[name]={'sampling_seconds':ratio*sampling,
                         'wall_seconds':ratio*sampling+math.ceil(args.target/args.chunk)*fixed}
    write_json(args.output/'estimate.json',{'target_spp':args.target,'estimates':estimates,'source':records})
    print(json.dumps(estimates),flush=True)


def production(args):
    identity=fingerprint(args.scene,args.tracer)
    if args.start < 0 or args.target <= args.start or args.start % args.chunk:
        raise ValueError('Production starts on a chunk boundary and has a larger target')
    for offset in range(args.start,args.target,args.chunk):
        spp=min(args.chunk,args.target-offset)
        run_one(args.tracer,args.scene,args.output/f'chunk-{offset:04}',args.seed+offset,spp,3840,2160,
                args.depth,args.exposure,identity)


def checkpoint_data(directory):
    reference=None
    records=[]
    for path in sorted(directory.glob('chunk-*/run.json')):
        record=json.loads(path.read_text(encoding='utf-8'))
        job=record['job']
        compatible={key:value for key,value in job.items() if key not in {'seed','spp'}}
        if reference is None:
            reference=compatible
        if reference!=compatible or any(job['seed']==past['job']['seed'] for _,past in records):
            raise ValueError(f'Incompatible samples in {path}')
        linear=path.with_name('result.pfm')
        if file_hash(linear)!=record['linear_sha256']:
            raise ValueError(f'Invalid checkpoint checksum {linear}')
        records.append((read_pfm(linear),record))
    if not records:
        raise ValueError(f'No complete checkpoints in {directory}')
    return records


def export(args):
    started=time.monotonic()
    records=checkpoint_data(args.output)
    total=sum(record['job']['spp'] for _,record in records)
    exposure=records[0][1]['job']['exposure']
    height,width,_=records[0][0].shape
    radiance=np.empty((height,width,3),dtype=np.float32)
    for y in range(0,height,96):
        rows=slice(y,y+96)
        linear=np.zeros(radiance[rows].shape,dtype=np.float64)
        for data,record in records:
            linear+=data[rows].astype(np.float64)*record['job']['spp']
        radiance[rows]=(linear/total).astype(np.float32)
    if not np.isfinite(radiance).all():
        raise ValueError('Non-finite HDR output')
    path=args.output/f'final-{total}spp'
    merge_seconds=time.monotonic()-started
    hdr_started=time.monotonic()
    try:
        import OpenEXR
    except ImportError:
        with path.with_suffix('.pfm').open('wb') as stream:
            stream.write(f'PF\n{width} {height}\n-1.0\n'.encode())
            radiance[::-1].astype('<f4').tofile(stream)
        hdr=path.with_suffix('.pfm')
    else:
        hdr=path.with_suffix('.exr')
        with OpenEXR.File({}, {'RGB':radiance}) as image:
            image.write(str(hdr))
    hdr_seconds=time.monotonic()-hdr_started
    display_started=time.monotonic()
    pixels=np.empty((height,width,3),dtype=np.uint8)
    for y in range(0,height,96):
        rows=slice(y,y+96)
        linear=np.maximum(0,radiance[rows]*exposure)
        mapped=linear/(1+linear)
        srgb=np.where(mapped<=.0031308,12.92*mapped,1.055*mapped**(1/2.4)-.055)
        pixels[rows]=np.floor(srgb*255+.5).astype(np.uint8)
    tone_seconds=time.monotonic()-display_started
    png_started=time.monotonic()
    Image.fromarray(pixels).save(path.with_suffix('.png'))
    write_json(path.with_suffix('.json'),{'actual_spp':total,'hdr':str(hdr),'image':str(path.with_suffix('.png')),
          'tone_mapping':'Reinhard channel-wise, then sRGB','denoised':False,'linear_merge_seconds':merge_seconds,
          'hdr_encoding_seconds':hdr_seconds,'display_tone_seconds':tone_seconds,
          'png_encoding_seconds':time.monotonic()-png_started,
          'wall_seconds':time.monotonic()-started,'checkpoints':[record for _,record in records]})
    print(f'{path}: {total} spp',flush=True)


def contact(args):
    prefixes=sorted({entry.name.rsplit('-shot-',1)[0] for entry in args.output.glob('*-shot-*') if entry.is_dir()})
    for prefix in prefixes:
        names=sorted(args.output.glob(f'{prefix}-shot-*'))
        if not names:
            continue
        canvas=Image.new('RGB',(960,202*math.ceil(len(names)/3)), '#131824')
        draw=ImageDraw.Draw(canvas)
        for i,folder in enumerate(names):
            picture=Image.open(folder/'path.ppm')
            x,y=i%3*320,i//3*202
            canvas.paste(picture.resize((320,180),Image.Resampling.LANCZOS),(x,y))
            draw.text((x+10,y+183),folder.name,fill='white')
            picture.save(folder/'preview.png')
        canvas.save(args.output/f'{prefix}-contact.png')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='action',required=True)
    for name in ('measurement','production','export','contact'):
        child=sub.add_parser(name)
        child.add_argument('output',type=lambda p: Path(p).resolve())
        if name in {'measurement','production'}:
            child.add_argument('--tracer',required=True,type=lambda p: Path(p).resolve())
            child.add_argument('--scene',required=True,type=lambda p: Path(p).resolve())
            child.add_argument('--target',required=True,type=int)
            child.add_argument('--start',type=int,default=0)
            child.add_argument('--chunk',type=int,choices=(64,128),default=128)
            child.add_argument('--seed',type=int,default=82001)
            child.add_argument('--depth',type=int,default=14)
            child.add_argument('--exposure',type=float,default=1)
    args=parser.parse_args()
    {'measurement':measurement,'production':production,'export':export,'contact':contact}[args.action](args)
