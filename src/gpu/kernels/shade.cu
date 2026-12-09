#include "gpu/kernels/stages.cuh"
#include "gpu/kernels/camera_path.cuh"
#include "accel/traversal.h"
#include "gpu/shading/shading_fp32.cuh"

namespace wf {
__global__ void classify(SceneView s,Frame f,const int* ids,Path* paths,const fp32::Hit* hits,
                         Vertex* vertices,int n,Counts* counts) {
    const int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i>=n) return;
    auto& p=paths[ids[i]];
    auto& v=vertices[i];
    v.kind=EventKind::ended; v.direct={};
    const auto hit=hits[i];
    const auto query=p.ray;
    auto local=query;
    local.origin=fp32::translate(query.origin,query.direction,p.advanced);
    const float distance=hit.object<0 ? CUDART_INF_F : fmaxf(0,hit.t-p.advanced);
    const auto fog=fog_segment(s.fog,local,distance);
    if(s.fog.absorption.dot(s.fog.absorption)>0)
        p.throughput=multiply(p.throughput,absorption_transmittance(s.fog.absorption,absorption_segment_length(s.fog,local,fog)));
    if(fog.tau>0) p.result=p.result+multiply(p.throughput,s.fog.emission)*(-expm1f(-fog.tau));
    const float collision=collision_distance(s.fog,local,fog,p.rng);
    const float speed=sqrtf(query.direction.dot(query.direction));
    if(isfinite(collision)) {
        v.hit.position=fp32::translate(local.origin,local.direction,collision);
        if(s.fog.glowing_puffs)
            p.result=p.result+multiply(p.throughput,puff_emission_at_collision(s.fog,v.hit.position));
        if(p.bounce==f.depth || s.fog.albedo==0) return;
        p.cone+=f.spread*collision*speed;
        p.throughput=p.throughput*s.fog.albedo;
        v.kind=EventKind::medium;
        return;
    }
    if(hit.object<0) {
        const auto env=background(s,query.direction);
        const float w=emission_weight(f.mode,p.previous_delta,s.env_width>0,p.previous_pdf,env.pdf);
        p.result=p.result+multiply(p.throughput,env.radiance)*w;
        return;
    }
    p.cone+=f.spread*distance*speed;
    const float alpha=fp32::surface_alpha(s.geo,query,hit,1u << p.band);
    if(!(alpha>=0 && alpha<=1)) { atomicExch(&counts->error,1); return; }
    if(alpha<1 && (alpha==0 || p.rng.next()>=alpha)) {
        if(++p.crossings>4096) { atomicExch(&counts->error,2); return; }
        p.advanced=hit.t+1e-7f;
        p.ray.minimum=fmaxf(p.advanced,nextafterf(hit.t,CUDART_INF_F));
        p.cone+=f.spread*1e-7f*speed;
        v.kind=EventKind::transparent;
        return;
    }
    const auto& o=s.objects[hit.object];
    v.hit=finish_surface(s,query,hit,p.cone);
    v.material=resolve_material(s,o.material,v.hit);
    if(v.material.kind==Kind::emissive) {
        if(v.hit.front_face) {
            const float pdf=o.light<0?0:area_pdf(s.areas[o.light],p.previous_position,v.hit.position);
            const float w=emission_weight(f.mode,p.previous_delta,o.light>=0,p.previous_pdf,pdf);
            p.result=p.result+multiply(p.throughput,v.material.color)*w;
        }
        return;
    }
    if(p.bounce<f.depth) v.kind=EventKind::surface;
}

__device__ bool advance(Path& p,const Vertex& v) {
    if(v.kind==EventKind::ended) return false;
    if(v.kind==EventKind::transparent) return true;
    p.result=p.result+multiply(p.throughput,v.direct);
    V direction,origin=v.hit.position;
    if(v.kind==EventKind::medium) {
        const float y=1-2*p.rng.next(),phi=2*pi*p.rng.next(),r=sqrtf((1-y)*(1+y));
        direction={r*cosf(phi),y,r*sinf(phi)};
        p.previous_pdf=1/(4*pi); p.previous_delta=false;
    } else {
        const Wavelength bands[]={Wavelength::red,Wavelength::green,Wavelength::blue};
        const auto scatter=sample_bsdf(v.material,p.ray,v.hit,p.rng,bands[p.band]);
        if(scatter.pdf<=0) return false;
        direction=scatter.direction;
        origin=spawn_origin(origin,v.hit.outward_normal,direction);
        p.throughput=multiply(p.throughput,scatter.weight);
        p.previous_pdf=scatter.pdf; p.previous_delta=scatter.delta;
    }
    p.previous_position=v.hit.position; p.advanced=0; p.ray={origin,direction,p.ray.time,0,CUDART_INF_F};
    if(p.bounce>=3) {
        const float survive=clamp(fmaxf(p.throughput.x,fmaxf(p.throughput.y,p.throughput.z)),0.05f,0.95f);
        if(p.rng.next()>=survive) return false;
        p.throughput=p.throughput*(1/survive);
    }
    ++p.bounce; return true;
}
__global__ void finish_paths(SceneView s,Frame f,uint64_t base,Path* paths,const Vertex* vertices,
                             const int* ids,int n,int* next,int* free_ids,Counts* counts,V* samples) {
    const int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i>=n) return;
    const int id=ids[i];
    auto& p=paths[id];
    bool alive=advance(p,vertices[i]);
    if(!finite(p.result) || !finite(p.throughput) || !finite(p.ray.direction)) {
        atomicExch(&counts->error,4); return;
    }
    if(!alive) {
        auto& rgb=samples[p.sample];
        if(!s.spectral) rgb=p.result;
        else {
            if(p.band==0) rgb.x=p.result.x;
            if(p.band==1) rgb.y=p.result.y;
            if(p.band==2) rgb.z=p.result.z;
            if(p.band<2) { p=camera_path(s,f,base,p.sample,p.band+1); alive=true; }
        }
    }
    if(alive) next[atomicAdd(&counts->live,1)]=id;
    else free_ids[CudaBVH::capacity-n+atomicAdd(&counts->dead,1)]=id;
}
} // namespace wf
