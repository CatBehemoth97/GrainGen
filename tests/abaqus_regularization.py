"""Isolated CAE smoke test and like-for-like cohesive Explicit Data Checks."""
import os
import json
import sys
import traceback
import builtins
sys.path.insert(0,os.environ.get('GRAINGEN_TEST_ROOT',os.getcwd()))
from abaqus import mdb
from abaqusConstants import THREE_D,TWO_D_PLANAR,DEFORMABLE_BODY,TRACTION,TRACTION_SEPARATION
from voronoi_kernel import run
import part
import material
import section
import mesh

report={'status':'running','cases':[],
        'settings':dict(seed=42,engine='External',side=10.,sphericity_3d=.8,
                        legacy_face_quality_percent=1.,cube_mesh=dict(element='C3D4',size=1.,
                        deviation_factor=.1,min_size_factor=.1),bulk_E=30000.,bulk_nu=.25,
                        bulk_density=2.6e-9,interface_stiffness=[1.e5]*3,interface_density=2.6e-12,
                        time_measure='Abaqus/Explicit Data Check initial stable increment in model time units')}
def save():
    with open('result.json','w') as stream:
        json.dump(report,stream,indent=2)

try:
    model=mdb.Model(name='RegularizationTest')
    bulk=model.Material(name='Rock')
    bulk.Elastic(table=((30000.,.25),))
    bulk.Density(table=((2.6e-9,),))
    model.HomogeneousSolidSection(name='Bulk',material='Rock')
    interface=model.Material(name='Interface')
    interface.Elastic(type=TRACTION,table=((1.e5,1.e5,1.e5),))
    interface.Density(table=((2.6e-12,),))
    model.CohesiveSection(name='Joint',material='Interface',response=TRACTION_SEPARATION)
    for name in os.environ.get('GG_CASES','Cube,Rectangle,Tube,Step').split(','):
        dim='2D' if name=='Rectangle' else '3D'
        sketch=model.ConstrainedSketch(name=name,sheetSize=40)
        if name=='Tube':
            for radius in (5,2):
                sketch.CircleByCenterPerimeter(center=(0,0),point1=(radius,0))
        else:
            sketch.rectangle(point1=(0,0),point2=(10,10))
        source=model.Part(name=name,dimensionality=TWO_D_PLANAR if dim=='2D' else THREE_D,type=DEFORMABLE_BODY)
        if dim=='2D':source.BaseShell(sketch=sketch)
        else:source.BaseSolidExtrude(sketch=sketch,depth=10)
        for method in (['off','legacy','regularized'] if name=='Cube' else ['regularized']):
            enabled=method=='regularized'
            prefix=os.path.abspath(name+'_'+method)
            n=int(os.environ.get('GG_COUNT','20'))
            case={'part':name,'method':method,'enabled':enabled,'count':n}
            report['cases'].append(case)
            save()
            result=run(model.name,name,mode=dim,count=n,seed=42,show_progress=False,
                geometry_backend='STEP' if name=='Step' else 'Auto',output_prefix=prefix,
                morphology_json='',sphericity_json='{"type":"constant","value":0.8}' if dim=='3D' else '',
                regularization_json='{}' if enabled else '',face_quality=1. if method=='legacy' else 0.)
            r=result['report']
            assert r['valid'] and r['abaqus_status']=='partitioned_verified'
            case['min_edge']=r['minimum_edge_length']
            case['grains']=len(result['cells'])
            if enabled:
                reg=r['regularization']
                case['criteria']=reg['settings']
                case['before']=reg['before']
                case['after']=reg['after']
                case['cad_limits']=reg['cad_limits']
                case['collapses']=reg['collapsed_edges']
                case['max_change']=reg['max_measure_change_percent']
                case['repair']=reg['cad_repair']
                case['residuals']={k:reg['cad_after'][k] for k in ('short_edges','small_faces','narrow_faces','elongated_faces','unmeasured')}
                assert case['max_change']<=2.00001
                if name in ('Cube','Step'):
                    assert not case['residuals']['unmeasured'],reg['cad_after']
                if name=='Cube' and n==20:
                    assert reg['collapsed_edges']>0
                    assert reg['after']['min_edge']>reg['before']['min_edge']
            native=model.parts[r['grain_summary']['part']]
            assert len(source.elements)==0 and len(native.elements)==0
            assert len(native.sets.keys())==case['grains']
            if dim=='3D':
                case['volume']=native.getVolume(cells=native.cells[:],relativeAccuracy=1.e-9)
                assert abs(case['volume']-source.getVolume(cells=source.cells[:],relativeAccuracy=1.e-9))<1.e-3
            if name=='Cube':
                from abaqusConstants import FREE,TET,EXPLICIT,C3D4
                native.setMeshControls(regions=native.cells[:],technique=FREE,elemShape=TET)
                native.setElementType(regions=(native.cells[:],),elemTypes=(mesh.ElemType(elemCode=C3D4,elemLibrary=EXPLICIT),))
                native.seedPart(size=1.,deviationFactor=.1,minSizeFactor=.1)
                native.generateMesh()
                assert len(native.elements)>0 and builtins.all(len(c.getElements()) for c in native.cells)
                native.Set(name='BulkElems',elements=native.elements[:])
                native.SectionAssignment(region=native.sets['BulkElems'],sectionName='Bulk')
                q=run(model.name,native.name,workflow='Cohesive mesh',cohesive_section='Joint',
                      output_prefix=prefix,show_progress=False)['report']
                case['solid']=q['solid_elements']
                case['cohesive']=q['cohesive_elements']
                info=q['stable_time_increment']
                assert info['status']=='available',info
                case['initial']=info['initial']
                case['critical']=info['critical_elements'][0]
            save()
    report['status']='passed'
except Exception:
    report['status']='failed'
    report['error']=traceback.format_exc()
save()
