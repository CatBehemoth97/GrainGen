"""Run from repository root: abaqus cae noGUI=tests/abaqus_integration_3d.py"""
import os
import sys
import json
import traceback
sys.path.insert(0,os.getcwd())
from abaqus import mdb
from abaqusConstants import THREE_D,DEFORMABLE_BODY
from voronoi_kernel import run


def make_block(model,name,lo=(0,0),hi=(3,3),depth=3):
    sketch=model.ConstrainedSketch(name='block_profile',sheetSize=30)
    sketch.rectangle(point1=lo,point2=hi)
    block=model.Part(name=name,dimensionality=THREE_D,type=DEFORMABLE_BODY)
    block.BaseSolidExtrude(sketch=sketch,depth=depth)
    del model.sketches['block_profile']
    return block


report={'status':'started','cases':[]}
try:
    model=mdb.Model(name='Voronoi3DIntegration')
    for name,count,spec,copy,mesh in [
        ('One',1,{'type':'constant','value':1},True,False),
        ('Eight',8,{'type':'constant','value':1},True,False),
        ('TwentySeven',27,{'type':'constant','value':1},True,False),
        ('Lognormal',8,{'type':'lognormal','mu':0,'sigma':0.3},True,False),
        ('Weibull',8,{'type':'weibull','shape':3,'scale':1.5},True,False),
        ('InPlace',8,{'type':'constant','value':1},False,False),
        ('MeshTwo',2,{'type':'constant','value':1},True,True),
        ('OffsetBlock',8,{'type':'constant','value':1},True,False)]:
        original=make_block(model,name,(-2,3),(1,5),4) if name=='OffsetBlock' else make_block(model,name)
        result=run(model.name,name,mode='3D',create_copy=copy,count=count,seed=42,
                   size_json=json.dumps(spec),max_iterations=0,mesh=mesh,mesh_size=0.6,
                   output_prefix=os.path.abspath('examples/output/integration3d_'+name))
        r=result['report']
        assert r['abaqus_status']=='partitioned_verified',r
        assert r['abaqus_cell_count']==count,r
        assert r['abaqus_max_relative_volume_error']<1e-5,r
        native=model.parts[name+'_Voronoi'] if copy else original
        assert len(original.cells)==(1 if copy else count)
        assert len(native.sets)==count
        assert all(len(native.sets['Grain_%04d'%i].cells)==1 for i in range(1,count+1))
        assert (len(native.elements)>0)==mesh
        r['case']=name; r['mesh_elements']=len(native.elements)
        report['cases'].append(r)
    mdb.saveAs(pathName=os.path.abspath('examples/output/integration_3d.cae'))
    report['status']='passed'
except Exception:
    report['status']='failed'; report['error']=traceback.format_exc()
with open('examples/output/abaqus_integration_3d_report.json','w') as stream: json.dump(report,stream,indent=2)
