"""Run: abaqus cae noGUI=tests/abaqus_integration.py from repository root."""
from __future__ import print_function
import os
import sys
import json
sys.path.insert(0,os.getcwd())
from abaqus import mdb
from abaqusConstants import TWO_D_PLANAR,THREE_D,DEFORMABLE_BODY
from voronoi_kernel import run


def make_polygon(model,name,points):
    sketch=model.ConstrainedSketch(name='profile',sheetSize=40)
    for a,b in zip(points,points[1:]+points[:1]): sketch.Line(point1=a,point2=b)
    p=model.Part(name=name,dimensionality=TWO_D_PLANAR,type=DEFORMABLE_BODY)
    p.BaseShell(sketch=sketch); del model.sketches['profile']
    return p


if __name__=='__main__':
    model=mdb.Model(name='VoronoiIntegration')
    summaries=[]
    for name,polygon in [('Rectangle',[(0,0),(10,0),(10,5),(0,5)]),('Polygon',[(0,0),(5,0),(6,3),(3,5),(0,3)]),('Concave',[(0,0),(4,0),(4,1),(1,1),(1,4),(0,4)])]:
        original=make_polygon(model,name,polygon)
        r=run(model.name,name,count=20 if name=='Rectangle' else 8,seed=42,max_iterations=2,output_prefix=os.path.abspath('examples/output/integration_'+name))
        assert r['report']['abaqus_status']=='partitioned_verified'
        assert len(original.faces)==1
        summaries.append(r['report'])
    r=run(model.name,'Rectangle',count=20,seed=42,max_iterations=2,
          size_json='{"type":"weibull","shape":3,"scale":1.5}',
          morphology_json='{"type":"weibull","shape":5,"scale":0.85,"low":0.4,"high":0.95}',
          output_prefix=os.path.abspath('examples/output/integration_Weibull'))
    assert r['report']['abaqus_status']=='partitioned_verified'
    assert r['report']['abaqus_face_count']==20
    summaries.append(r['report'])
    mdb.saveAs(pathName=os.path.abspath('examples/output/integration.cae'))
    with open('examples/output/abaqus_integration_report.json','w') as f: json.dump(summaries,f,indent=2)
    print('ABAQUS INTEGRATION PASSED')
