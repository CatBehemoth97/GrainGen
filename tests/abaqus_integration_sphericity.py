"""All sphericity distributions in native blocks, plus shape fitting before crop."""
import os
import sys
import json
import traceback
sys.path.insert(0,os.getcwd())
from abaqus import mdb
from abaqusConstants import THREE_D,DEFORMABLE_BODY
from voronoi_kernel import run

report={'status':'started','cases':[]}
try:
    model=mdb.Model(name='SphericityIntegration')
    empirical=os.path.abspath('examples/output/sphericity_observations.csv')
    with open(empirical,'w') as stream: stream.write('sphericity\n0.65\n0.75\n0.85\n')
    specs=[{'type':'constant','value':0.85},{'type':'uniform','low':0.65,'high':0.9},
           {'type':'truncated_normal','mean':0.8,'std':0.05,'low':0.6,'high':0.95},
           {'type':'lognormal','mu':-0.3,'sigma':0.2,'low':0.4,'high':0.95},
           {'type':'beta','a':8,'b':2,'low':0.5,'high':0.95},
           {'type':'weibull','shape':5,'scale':0.85,'low':0.4,'high':0.95},
           {'type':'empirical','path':empirical}]
    for i,spec in enumerate(specs+[specs[4],specs[0]]):
        cylinder=i==7
        name='Constant27' if i==8 else 'CylinderBeta' if cylinder else spec['type']
        sketch=model.ConstrainedSketch(name='profile',sheetSize=20)
        if cylinder: sketch.CircleByCenterPerimeter(center=(2,3),point1=(4,3))
        else: sketch.rectangle(point1=(0,0),point2=(3,3))
        part=model.Part(name=name,dimensionality=THREE_D,type=DEFORMABLE_BODY)
        part.BaseSolidExtrude(sketch=sketch,depth=3)
        del model.sketches['profile']
        result=run(model.name,name,mode='3D',count=27 if i==8 else 8,seed=42,max_iterations=2,
                   sphericity_json=json.dumps(spec),cleanup=True,
                   output_prefix=os.path.abspath('examples/output/sphericity_'+name))
        r=result['report']
        assert r['abaqus_status']=='partitioned_verified'
        assert result['sphericities'] and all(0<x<=1 for x in result['sphericities'])
        assert r['covering_sphericity_rms'] is not None
        if not cylinder:
            h=r['sphericity_rms_history']
            assert h[-1]<=h[0]+1e-10
            assert r['size_relative_rms']<=0.02
        else:
            assert r['sphericity_scope']=='simple_generation_domain_before_crop'
            assert r['post_crop_sphericity_refit'] is False
            assert all('covering_sphericity' in c and 'target_sphericity' in c for c in result['cells'])
        assert len(part.cells)==1
        assert not any(n.startswith('VPclean_') for n in model.parts[name+'_Voronoi'].sets.keys())
        r['case']=name; report['cases'].append(r)
    mdb.saveAs(pathName=os.path.abspath('examples/output/integration_sphericity.cae'))
    report['status']='passed'
except Exception:
    report['status']='failed'; report['error']=traceback.format_exc()
with open('examples/output/abaqus_integration_sphericity_report.json','w') as stream: json.dump(report,stream,indent=2)
