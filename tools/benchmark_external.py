"""Reproducible full numerical-generation benchmark, excluding native CAE geometry."""
import json
import os
import sys
import time
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.generator import generate
from core.tessellation import Domain
from engine.controller import generate_external


def main():
    cases=[]
    domains=[('2D_100',Domain(polygon=[(0,0),(10,0),(10,6),(0,6)]),100,2),
             ('3D_27',Domain(bounds=((0,0,0),(3,3,3))),27,2),
             ('3D_64_size_only',Domain(bounds=((0,0,0),(4,4,4))),64,0)]
    for name,domain,count,iterations in domains:
        params={'count':count,'seed':42,'max_iterations':iterations,
                'size':{'type':'lognormal','mu':0,'sigma':0.25}}
        if iterations: params['morphology' if domain.dimension==2 else 'sphericity']={'type':'constant','value':0.82}
        started=time.perf_counter(); reference=generate(domain,**params); built_in=time.perf_counter()-started
        started=time.perf_counter(); native=generate_external(domain,params,sys.executable,
            jobs_root=os.path.abspath('examples/output')); external=time.perf_counter()-started
        assert reference['report']['valid'] and native['report']['valid']
        max_difference=max(abs(a['measure']-b['measure'])/a['measure'] for a,b in zip(reference['cells'],native['cells']))
        assert max_difference<1e-6,max_difference
        row={'case':name,'reference_seconds':built_in,'external_including_launch_and_validation_seconds':external,
             'speedup':built_in/external,'external_compute_seconds':native['report']['engine']['compute_seconds'],
             'max_relative_grain_measure_difference':max_difference,
             'reference_size_rms':reference['report']['size_relative_rms'],
             'external_size_rms':native['report']['size_relative_rms']}
        cases.append(row); print(json.dumps(row),flush=True)
    with open('examples/output/external_benchmark.json','w') as stream:
        json.dump({'status':'passed','cases':cases},stream,indent=2)


if __name__=='__main__': main()
