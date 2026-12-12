"""Native CAE partitions using external JSON jobs; run from repo or installed root."""
import os
import sys
import json
import traceback
sys.path.insert(0,os.getcwd())
from abaqus import mdb
from abaqusConstants import TWO_D_PLANAR,THREE_D,DEFORMABLE_BODY
from voronoi_kernel import run

report={'status':'started','cases':[]}
try:
    model=mdb.Model(name='ExternalEngineIntegration')
    for name,mode,count in [('Rectangle','2D',20),('Block','3D',27),('Cylinder','3D',12)]:
        sketch=model.ConstrainedSketch(name='profile',sheetSize=30)
        if name=='Cylinder': sketch.CircleByCenterPerimeter(center=(0,0),point1=(2,0))
        else: sketch.rectangle(point1=(0,0),point2=(4,3))
        part=model.Part(name=name,dimensionality=TWO_D_PLANAR if mode=='2D' else THREE_D,type=DEFORMABLE_BODY)
        if mode=='2D': part.BaseShell(sketch=sketch)
        else: part.BaseSolidExtrude(sketch=sketch,depth=3)
        del model.sketches['profile']
        results={}
        for engine in ('Built-in','External'):
            result=run(model.name,name,mode=mode,count=count,max_iterations=2,
                size_json=json.dumps({'type':'weibull','shape':4,'scale':1}),
                morphology_json=json.dumps({'type':'constant','value':0.82}) if mode=='2D' else '',
                sphericity_json=json.dumps({'type':'beta','a':8,'b':2,'low':0.4,'high':0.95}) if mode=='3D' else '',
                engine_mode=engine,output_prefix=os.path.abspath('examples/output/external_'+name+'_'+engine),
                cleanup=(name=='Cylinder'))
            r=result['report']
            assert r['abaqus_status']=='partitioned_verified',r
            assert r['valid'],r
            if engine=='External':
                assert r['transport_geometry_verified']
                assert r['engine']['pid']!=os.getpid()
                assert r['engine']['backend']=='native'
            results[engine]=result
            report['cases'].append({'name':name,'engine':engine,'report':r})
        a=results['Built-in']; b=results['External']
        assert len(a['cells'])==len(b['cells'])
        differences=[abs(x['measure']-y['measure'])/x['measure'] for x,y in zip(a['cells'],b['cells'])]
        assert max(differences)<1e-5,differences
        assert len(part.cells if mode=='3D' else part.faces)==1
    mdb.saveAs(pathName=os.path.abspath('examples/output/integration_external.cae'))
    report['status']='passed'
except Exception:
    report['status']='failed';report['error']=traceback.format_exc()
with open('examples/output/abaqus_integration_external_report.json','w') as stream: json.dump(report,stream,indent=2)
