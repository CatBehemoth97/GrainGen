"""Exact native cropping of a small covering structure to curved/concave Parts."""
import os
import sys
import json
import traceback
import builtins
sum=builtins.sum
sys.path.insert(0,os.getcwd())
from abaqus import mdb
from abaqusConstants import THREE_D,DEFORMABLE_BODY
import part
from voronoi_kernel import run


def make_shape(model,name,shape):
    sketch=model.ConstrainedSketch(name='profile',sheetSize=30)
    if shape in ('cylinder','tube'):
        sketch.CircleByCenterPerimeter(center=(2,3),point1=(4,3))
        if shape=='tube': sketch.CircleByCenterPerimeter(center=(2,3),point1=(3,3))
    else:
        points=[(0,0),(4,0),(4,1),(1,1),(1,4),(0,4)]
        for a,b in zip(points,points[1:]+points[:1]): sketch.Line(point1=a,point2=b)
    result=model.Part(name=name,dimensionality=THREE_D,type=DEFORMABLE_BODY)
    result.BaseSolidExtrude(sketch=sketch,depth=5)
    del model.sketches['profile']
    return result


report={'status':'started','cases':[]}
try:
    model=mdb.Model(name='VoronoiCropIntegration')
    for name,shape,count,spec in [
        ('Cylinder8','cylinder',8,{'type':'constant','value':1}),
        ('Cylinder27','cylinder',27,{'type':'constant','value':1}),
        ('CylinderWeibull','cylinder',8,{'type':'weibull','shape':3,'scale':1}),
        ('Tube','tube',12,{'type':'constant','value':1}),
        ('Concave','concave',12,{'type':'constant','value':1})]:
        source=make_shape(model,name,shape)
        volume=sum(c.getSize(printResults=False) for c in source.cells)
        source_faces=len(source.faces)
        result=run(model.name,name,mode='3D',count=count,seed=42,size_json=json.dumps(spec),
                   output_prefix=os.path.abspath('examples/output/crop3d_'+name))
        native=model.parts[name+'_Voronoi']
        r=result['report']
        assert r['abaqus_status']=='partitioned_verified',r
        assert abs(r['abaqus_total_volume']-volume)<volume*1e-6,r
        assert r['native_power_inequality_violations']==0
        assert r['actual_grain_count']==len(result['cells'])==len(native.sets)
        assert abs(sum(result['targets']['measures'])-volume)<volume*1e-9
        assert len(source.cells)==1 and len(source.faces)==source_faces
        assert not any(name.startswith('VPtmp_') for name in model.parts.keys())
        assert not any(name.startswith('VPtmp_') for name in model.rootAssembly.instances.keys())
        if shape in ('cylinder','tube'):
            curved=[]
            for f in native.faces:
                if len(f.getCells())!=1: continue
                try:
                    curve=f.getCurvature(point=f.pointOn[0])
                    nonzero=max(abs(curve['curvature1']),abs(curve['curvature2']))
                    if nonzero>1e-5: curved.append(nonzero)
                except Exception: pass
            assert curved,'Circular surface was lost'
            assert all(min(abs(k-0.5),abs(k-1))<1e-5 for k in curved),curved
        r['case']=name; report['cases'].append(r)
    mdb.saveAs(pathName=os.path.abspath('examples/output/integration_crop3d.cae'))
    report['status']='passed'
except Exception:
    report['status']='failed'; report['error']=traceback.format_exc()
with open('examples/output/abaqus_integration_crop3d_report.json','w') as stream: json.dump(report,stream,indent=2)
