#include "gpu/kernels/stages.cuh"
#include "gpu/shading/shading_fp32.cuh"

namespace wf {
// A path owns its RNG. Generate its light samples in source order, even when a
// scene needs more lights than fit in one scratch buffer.
__global__ void light_samples(SceneView s,Frame f,const int* ids,Path* paths,const Vertex* vertices,
                              int first,int lights,int n,fp32::Ray* rays,ShadowTerm* terms) {
    const int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i>=n) return;
    const auto& v=vertices[i];
    auto& p=paths[ids[i]];
    for(int j=0;j<lights;++j) {
        const int k=j*n+i;
        rays[k]={{},{},0,1,0};
        terms[k]={};
        const bool volume=v.kind==EventKind::medium;
        if(!volume && (v.kind!=EventKind::surface || !v.material.has_continuous_bsdf())) continue;
        const auto l=sample_light(s,first+j,v.hit.position,p.rng);
        if(l.pdf<=0) continue;
        Evaluation eval{{1,1,1},1/(4*pi)};
        float cosine=eval.pdf;
        if(!volume) {
            eval=evaluate_bsdf(v.material,p.ray,v.hit,l.direction);
            cosine=fabsf(v.hit.normal.dot(l.direction));
            if(cosine==0 || (eval.value.x==0 && eval.value.y==0 && eval.value.z==0)) continue;
        }
        const float w=f.mode==SamplingMode::mis && !l.delta ? mis_weight(l.pdf,eval.pdf):1;
        float distance=l.distance;
        V d=l.direction,o=v.hit.position;
        if(!volume) {
            o=spawn_origin(o,v.hit.outward_normal,d);
            if(isfinite(distance)) {
                const V delta=d*distance+(v.hit.position-o);
                distance=sqrtf(delta.dot(delta));
                if(distance<=1e-5f) continue;
                d=delta*(1/distance);
            }
        }
        const float limit=isfinite(distance)?fminf(distance-1e-5f,nextafterf(distance,-CUDART_INF_F)):distance;
        rays[k]={o,d,p.ray.time,0,limit,1u << p.band};
        const auto fog=fog_segment(s.fog,rays[k],distance);
        V incident=l.radiance;
        if(s.fog.absorption.dot(s.fog.absorption)>0)
            incident=multiply(incident,absorption_transmittance(s.fog.absorption,absorption_segment_length(s.fog,rays[k],fog)));
        terms[k].weighted=multiply(eval.value,incident)*(cosine*w*expf(-fog.tau)/l.pdf);
    }
}
__global__ void resolve_shadows(Vertex* vertices,const ShadowTerm* terms,const float* transmission,
                                int lights,int n,Counts* counts) {
    const int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i>=n) return;
    V sum=vertices[i].direct;
    for(int j=0;j<lights;++j) {
        const int k=j*n+i;
        if(!(transmission[k]>=0 && transmission[k]<=1)) { atomicExch(&counts->error,3); return; }
        sum=sum+terms[k].weighted*transmission[k];
    }
    vertices[i].direct=sum;
}
} // namespace wf
