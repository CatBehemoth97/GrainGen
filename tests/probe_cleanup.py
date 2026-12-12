"""Native repair behavior, real short-edge removal and safe rejection probes."""
import os
import sys
import json
import traceback
sys.path.insert(0,os.getcwd())
from abaqus import mdb
from abaqusConstants import THREE_D,TWO_D_PLANAR,DEFORMABLE_BODY
import part
from core.tessellation import Domain
from core.generator import generate
from vp_abaqus.adapter3d import apply
from vp_abaqus.cleanup import clean

report={'status':'started'}
try:
    model=mdb.Model(name='CleanupProbe')
    sk=model.ConstrainedSketch(name='block',sheetSize=10)
    sk.rectangle(point1=(0,0),point2=(3,3))
    p=model.Part(name='ShortEdge',dimensionality=THREE_D,type=DEFORMABLE_BODY)
    p.BaseSolidExtrude(sketch=sk,depth=3)
    d=Domain(bounds=((0,0,0),(3,3,3)))
    result=generate(d,1,max_iterations=0)
    apply(model,p,d,result,True)
    p.PartitionEdgeByParam(edges=(p.edges[0],),parameter=0.0001)
    before=len(p.edges)
    r=clean(p,result,d.scale,minimum_edge=0.001,minimum_face=1e-10)
    report['short_edge']=r
    assert r['accepted_operations']>0,r
    assert len(p.edges)<before
    assert len(p.cells)==1
    assert abs(result['report']['generated_measure']-27)<1e-8
    flat=model.Part(name='FlatShortEdge',dimensionality=TWO_D_PLANAR,type=DEFORMABLE_BODY)
    flat.BaseShell(sketch=sk)
    from vp_abaqus.adapter2d import apply as apply2d
    d2=Domain(polygon=[(0,0),(3,0),(3,3),(0,3)])
    r2=generate(d2,1,max_iterations=0)
    apply2d(model,flat,d2,r2,True)
    flat.PartitionEdgeByParam(edges=(flat.edges[0],),parameter=0.0001)
    report['2d_short_edge']=clean(flat,r2,d2.scale,minimum_edge=0.001,minimum_face=1e-10)
    assert report['2d_short_edge']['after']['short_edges']==0
    assert len(flat.faces)==1
    flat.writeStepFile(fileName=os.path.abspath('examples/output/cleaned2d.step'))
    face=p.faces.findAt(coordinates=(1,1,0))
    tiny=model.ConstrainedSketch(name='tiny_face',sheetSize=10)
    tiny.Line(point1=(0,0.0005),point2=(0.0005,0))
    p.PartitionFaceBySketch(faces=p.faces[face.index:face.index+1],sketch=tiny)
    r=clean(p,result,d.scale,minimum_edge=0.001,minimum_face=1e-6)
    report['small_face']=r
    assert r['rolled_back_operations']>0,r
    assert r['before']['small_faces']>0,r
    assert r['after']['small_faces']==0,r
    assert len(p.cells)==1
    assert abs(result['report']['generated_measure']-27)<1e-8
    report['status']='passed'
    mdb.saveAs(pathName=os.path.abspath('examples/output/cleanup_probe.cae'))
except Exception:
    report['status']='failed'; report['error']=traceback.format_exc()
with open('examples/output/cleanup_probe_report.json','w') as stream: json.dump(report,stream,indent=2)
