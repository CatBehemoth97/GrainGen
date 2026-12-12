"""Real CAE mesh insertion, preserved sets/sections and generated Voronoi meshes."""
import os
import sys
import json
import traceback
sys.path.insert(0,os.getcwd())
from abaqus import mdb
from abaqusConstants import TWO_D_PLANAR,THREE_D,DEFORMABLE_BODY,TRACTION_SEPARATION,TRACTION,GEOMETRY
from voronoi_kernel import run
report={'status':'started','cases':[]}
try:
    model=mdb.Model(name='CohesiveIntegration')
    material=model.Material(name='Solid');material.Elastic(table=((1000.,.25),))
    model.HomogeneousSolidSection(name='SolidSection',material='Solid')
    interface=model.Material(name='Interface');interface.Elastic(type=TRACTION,table=((10000.,10000.,10000.),))
    model.CohesiveSection(name='InterfaceSection',material='Interface',response=TRACTION_SEPARATION)
    model.CohesiveSection(name='InvalidZeroThickness',material='Interface',response=TRACTION_SEPARATION,initialThicknessType=GEOMETRY)
    for name,mode,count in [('Planar','2D',3),('Solid','3D',3)]:
        sketch=model.ConstrainedSketch(name='profile',sheetSize=20);sketch.rectangle(point1=(0,0),point2=(3,2))
        source=model.Part(name=name,dimensionality=TWO_D_PLANAR if mode=='2D' else THREE_D,type=DEFORMABLE_BODY)
        if mode=='2D':source.BaseShell(sketch=sketch)
        else:source.BaseSolidExtrude(sketch=sketch,depth=2)
        del model.sketches['profile']
        result=run(model.name,name,mode=mode,count=count,max_iterations=0,morphology_json='',mesh=True,mesh_size=.7,
            cohesive=True,cohesive_section='InterfaceSection',show_progress=False,
            output_prefix=os.path.abspath('examples/output/cohesive_'+name))
        r=result['report']['cohesive_mesh'];assert r['status']=='cohesive_mesh_verified',r
        assert r['cohesive_elements']>0 and r['coincident_pair_errors']==0
        native=model.parts[name+'_Voronoi'];original_nodes=len(native.nodes);original_elements=len(native.elements)
        node_labels=tuple(n.label for n in native.nodes if abs(n.coordinates[0])<1e-8)
        native.SetFromNodeLabels(name='LEFT',nodeLabels=node_labels)
        native.Set(name='BULK_REGION',elements=native.elements[:]);native.SectionAssignment(region=native.sets['BULK_REGION'],sectionName='SolidSection')
        if name=='Planar':
            incomplete=run(model.name,native.name,workflow='Cohesive mesh',
                cohesive_section='InterfaceSection',show_progress=False)
            check=incomplete['report']['stable_time_increment']
            assert check['status']=='unavailable' and 'density' in check['reason'],check
            material.Density(table=((1.,),))
            interface.Density(table=((.01,),))
        second=run(model.name,native.name,workflow='Cohesive mesh',cohesive_scope='All internal faces',
            cohesive_section='InterfaceSection',show_progress=False,output_prefix=os.path.abspath('examples/output/cohesive_all_'+name))
        q=second['report'];assert q['solid_section_assignments_transferred']==1,q
        check=q['stable_time_increment']
        assert check['status']=='available' and check['initial']>0,check
        assert check['critical_elements'][0]['type'].startswith('COH'),check
        assert not any(key.startswith('GGcheck_') for key in list(mdb.models.keys())+list(mdb.jobs.keys()))
        assert len(native.nodes)==original_nodes and len(native.elements)==original_elements
        assert q['cohesive_elements']>=r['cohesive_elements']
        assert 'LEFT' in q['node_sets_preserved']
        mesh_part=model.parts[q['result_part']]
        assert len(mesh_part.sectionAssignments)==2
        before=set(model.parts.keys())
        try:run(model.name,native.name,workflow='Cohesive mesh',cohesive_section='InvalidZeroThickness',show_progress=False)
        except ValueError as error:assert 'thickness' in str(error)
        else:raise AssertionError('Geometric constitutive thickness should be rejected')
        assert set(model.parts.keys())==before
        assert not any(k.startswith('VPmesh_') for k in mdb.models.keys())
        report['cases'].append({'case':name,'intergranular':r,'all_internal':q})
    mdb.saveAs(pathName=os.path.abspath('examples/output/integration_cohesive.cae'))
    report['status']='passed'
except Exception:report['status']='failed';report['error']=traceback.format_exc()
with open('examples/output/abaqus_integration_cohesive_report.json','w') as stream:json.dump(report,stream,indent=2)
