"""Run OpenCascade in the external Python, never import it in CAE."""
import os
import subprocess
import tempfile
import time
from engine.controller import python_executable,ROOT
from engine.protocol import write_json,read_json


def build_geometry(domain,result,python_path='',timeout=3600,progress=None):
    folder=result['report'].get('engine',{}).get('job_directory') or tempfile.mkdtemp(prefix='voronoi_cad_')
    incoming=os.path.join(folder,'geometry_input.json');step=os.path.join(folder,'structure.step')
    write_json(incoming,{'cells':result['cells']})
    command=[python_executable(python_path),'-I',os.path.join(ROOT,'engine','cad.py'),
        '--input',incoming,'--output',step,'--tolerance',str(domain.tol*5)]
    if progress:command+=['--progress',progress.path]
    environment={k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONHOME','PYTHONPATH')}
    started=time.perf_counter()
    try:
        with open(os.path.join(folder,'cad.log'),'w',encoding='utf-8') as log:
            subprocess.run(command,env=environment,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=timeout,check=True)
        info=read_json(step+'.json')
    except (subprocess.SubprocessError,OSError) as error:
        raise RuntimeError('External CAD construction failed: %s. Details: %s'%(error,os.path.join(folder,'cad.log')))
    if info['solid_count']!=len(result['cells']):raise ValueError('External CAD grain count mismatch')
    info['bridge_seconds']=time.perf_counter()-started
    result['report']['external_geometry']=info
    return info
