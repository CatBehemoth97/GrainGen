"""Opening tests in Abaqus/Standard for COH2D4, COH3D6 and COH3D8."""
import os
import sys
import json
import traceback
import math
import builtins
import time
sum=builtins.sum
root=os.environ.get('VORONOI_SOURCE_ROOT',os.getcwd());sys.path.insert(0,root)
from abaqus import mdb
import part as part_module
from abaqusConstants import TRACTION,TRACTION_SEPARATION,OFF,COMPLETED
from vp_abaqus.cohesive import apply
from odbAccess import openOdb
folder=os.path.join(root,'examples','output','cohesive_solver');os.makedirs(folder,exist_ok=True);os.chdir(folder)
report={'status':'started','cases':[]}
try:
    for kind in ('CPE4','C3D4','C3D8'):
        if kind=='CPE4':
            nodes={1:(0,0,0),2:(1,0,0),3:(2,0,0),4:(0,1,0),5:(1,1,0),6:(2,1,0)}
            conn=[(1,2,5,4),(2,3,6,5)];axis=0;lower=0;upper=2;load=.001;sign=1
        elif kind=='C3D4':
            nodes={1:(0,0,0),2:(1,0,0),3:(0,1,0),4:(0,0,1),5:(0,0,-1)}
            conn=[(1,2,3,4),(1,3,2,5)];axis=2;lower=1;upper=-1;load=-.001;sign=-1
        else:
            nodes={};i=1
            for z in (0,1,2):
                for y in (0,1):
                    for x in (0,1):nodes[i]=(x,y,z);i+=1
            conn=[(1,2,4,3,5,6,8,7),(5,6,8,7,9,10,12,11)];axis=2;lower=0;upper=2;load=.001;sign=1
        path=os.path.join(folder,'source_'+kind+'.inp')
        with open(path,'w') as f:
            f.write('*Part, name=Specimen\n*Node\n')
            for label,p in sorted(nodes.items()):f.write('%d,%g,%g,%g\n'%((label,)+p))
            f.write('*Element, type='+kind+'\n')
            for i,c in enumerate(conn):f.write('%d,%s\n'%(i+1,','.join(str(n) for n in c)))
            f.write('*End Part\n')
        model=mdb.ModelFromInputFile(name='Opening_'+kind,inputFileName=path);source=model.parts['SPECIMEN']
        bulk=model.Material(name='Bulk');bulk.Elastic(table=((1000.,0.),))
        model.HomogeneousSolidSection(name='BulkSection',material='Bulk')
        interface=model.Material(name='Interface');interface.Elastic(type=TRACTION,table=((10000.,10000.,10000.),))
        model.CohesiveSection(name='InterfaceSection',material='Interface',response=TRACTION_SEPARATION)
        source.Set(name='BULK',elements=source.elements[:]);source.SectionAssignment(region=source.sets['BULK'],sectionName='BulkSection')
        for name,labels in [('FIXED',[n for n,p in nodes.items() if p[axis]==lower]),
                            ('LOADED',[n for n,p in nodes.items() if p[axis]==upper]),('ALL_NODES',list(nodes))]:
            source.SetFromNodeLabels(name=name,nodeLabels=tuple(labels))
        result,stats=apply(model,source,'All internal faces',section_name='InterfaceSection')
        instance=model.rootAssembly.Instance(name='Mesh-1',part=result,dependent=True)
        model.StaticStep(name='Opening',previous='Initial')
        if axis==0:model.DisplacementBC(name='Transverse',createStepName='Initial',region=instance.sets['ALL_NODES'],u2=0.)
        else:model.DisplacementBC(name='Transverse',createStepName='Initial',region=instance.sets['ALL_NODES'],u1=0.,u2=0.)
        kwargs={'u1':0.} if axis==0 else {'u3':0.}
        model.DisplacementBC(name='Fixed',createStepName='Initial',region=instance.sets['FIXED'],**kwargs)
        kwargs={'u1':load} if axis==0 else {'u3':load}
        model.DisplacementBC(name='Loaded',createStepName='Opening',region=instance.sets['LOADED'],**kwargs)
        job=mdb.Job(name='Opening_'+kind,model=model.name,numCpus=1)
        submitted=time.time()
        job.submit(consistencyChecking=OFF);job.waitForCompletion()
        sta=os.path.join(folder,job.name+'.sta');until=time.time()+180
        while time.time()<until:
            if os.path.isfile(sta) and os.path.getmtime(sta)>=submitted-1:
                with open(sta) as stream:status_text=stream.read()
                if 'THE ANALYSIS HAS COMPLETED SUCCESSFULLY' in status_text:break
                if 'THE ANALYSIS HAS NOT BEEN COMPLETED' in status_text:raise ValueError('Solver analysis failed: '+kind)
            time.sleep(.2)
        else:raise ValueError('Solver did not complete: '+kind)
        odb=openOdb(path=os.path.join(folder,job.name+'.odb'),readOnly=True)
        try:
            frame=odb.steps['Opening'].frames[-1]
            displacement={v.nodeLabel:v.data for v in frame.fieldOutputs['U'].values}
            openings=[]
            for e in result.elements:
                if not str(e.type).startswith('COH'):continue
                labels=[n.label for n in e.getNodes()];half=len(labels)//2
                pairs=zip(labels[:half],reversed(labels[half:]) if axis==0 else labels[half:])
                openings.extend(sign*(displacement[b][axis]-displacement[a][axis]) for a,b in pairs)
            assert openings and min(openings)>0,(kind,openings)
            assert all(math.isfinite(x) for v in displacement.values() for x in v)
            reaction=abs(sum(v.data[axis] for v in frame.fieldOutputs['RF'].getSubset(region=odb.rootAssembly.instances['MESH-1'].nodeSets['LOADED']).values))
            if kind!='C3D4':assert abs(reaction-(.001/(2/1000.+1/10000.)))<1e-5,(kind,reaction)
            report['cases'].append({'solid':kind,'cohesive':stats['cohesive_types'],'status':'COMPLETED',
                'min_opening':min(openings),'max_opening':max(openings),'reaction':reaction})
        finally:odb.close()
    report['status']='passed'
except Exception:report['status']='failed';report['error']=traceback.format_exc()
with open(os.path.join(root,'examples/output/cohesive_solver_report.json'),'w') as stream:json.dump(report,stream,indent=2)
