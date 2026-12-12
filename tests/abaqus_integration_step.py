"""Verify STEP bulk construction, shared interfaces, cropping and source preservation."""
import os
import sys
import json
import traceback
import builtins
sum=builtins.sum
sys.path.insert(0,os.getcwd())
from abaqus import mdb
from abaqusConstants import THREE_D,DEFORMABLE_BODY
from voronoi_kernel import run
report={'status':'started','cases':[]}
try:
    model=mdb.Model(name='StepIntegration')
    for name,count,cylinder,offset in [('Block8',8,False,False),('Offset27',27,False,True),('Cylinder27',27,True,False)]:
        sketch=model.ConstrainedSketch(name='profile',sheetSize=40)
        if cylinder:sketch.CircleByCenterPerimeter(center=(0,0),point1=(2,0))
        else:sketch.rectangle(point1=(-4,6) if offset else (0,0),point2=(-1,9) if offset else (3,3))
        source=model.Part(name=name,dimensionality=THREE_D,type=DEFORMABLE_BODY);source.BaseSolidExtrude(sketch=sketch,depth=3)
        del model.sketches['profile']
        pair=[]
        for method in ('Native','STEP'):
            result=run(model.name,name,mode='3D',count=count,max_iterations=1,
                sphericity_json='{"type":"constant","value":0.8}',geometry_backend=method,show_progress=False,
                output_prefix=os.path.abspath('examples/output/step_'+name+'_'+method))
            assert result['report']['abaqus_status']=='partitioned_verified'
            assert result['report']['valid']
            assert len(source.cells)==1
            assert not any(p.startswith(('VPtmp_','VPstep_')) for p in model.parts.keys())
            assert not any(p.startswith(('VPtmp_','VPstep_')) for p in model.rootAssembly.features.keys())
            pair.append(result);report['cases'].append({'case':name,'method':method,'report':result['report']})
        assert len(pair[0]['cells'])==len(pair[1]['cells'])
        for a,b in zip(pair[0]['cells'],pair[1]['cells']):assert abs(a['measure']-b['measure'])/a['measure']<1e-6
    mdb.saveAs(pathName=os.path.abspath('examples/output/integration_step.cae'))
    report['status']='passed'
except Exception:report['status']='failed';report['error']=traceback.format_exc()
with open('examples/output/abaqus_integration_step_report.json','w') as stream:json.dump(report,stream,indent=2)
