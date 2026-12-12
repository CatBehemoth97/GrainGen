"""Read a CAE mesh, insert cohesive interfaces, import a verified new mesh Part."""
import json
import os
import tempfile
import time
import uuid
from core.cohesive import insert,write_inp


def element_labels(region,dimension):
    labels={e.label for e in (region.elements or [])}
    for name in (('cells',) if dimension==3 else ('faces',)):
        for entity in (getattr(region,name,None) or []):labels.update(e.label for e in (entity.getElements() or []))
    return labels


def node_labels(region,dimension):
    labels={n.label for n in (region.nodes or [])}
    for name in ('edges','vertices')+(('faces',) if dimension==3 else ()):
        for entity in (getattr(region,name,None) or []):
            if hasattr(entity,'getNodes'):labels.update(n.label for n in (entity.getNodes() or []))
    return labels


def read(part,grain_prefix='Grain_'):
    from abaqusConstants import THREE_D,TWO_D_PLANAR,DEFORMABLE_BODY
    if part.type!=DEFORMABLE_BODY or part.space not in (THREE_D,TWO_D_PLANAR):raise ValueError('Choose a deformable 2D planar or 3D solid mesh Part')
    dimension=3 if part.space==THREE_D else 2
    if not len(part.elements):raise ValueError('The selected Part has no mesh. Mesh it in Abaqus first.')
    nodes={n.label:tuple(n.coordinates) for n in part.nodes}
    elements=[{'label':e.label,'type':str(e.type),'connectivity':tuple(n.label for n in e.getNodes())} for e in part.elements]
    element_sets={};node_sets={};groups={}
    for name in part.sets.keys():
        region=part.sets[name];el=element_labels(region,dimension);nl=node_labels(region,dimension)
        if el:element_sets[name]=el
        if nl:node_sets[name]=nl
        if name.startswith(grain_prefix) and el:groups[name]=el
    return dimension,nodes,elements,element_sets,node_sets,groups


def apply(model,source,scope='Grain boundaries',interface_sets='',section_name='',suffix='_Cohesive',
          output_prefix='',progress=None,grain_prefix='Grain_'):
    started=time.perf_counter()
    if progress:progress('mesh_topology',detail='Reading the existing conforming mesh')
    dimension,nodes,elements,element_sets,node_sets,groups=read(source,grain_prefix)
    if section_name:
        if section_name not in model.sections:raise ValueError('Cohesive section does not exist in the selected model')
        section=model.sections[section_name]
        if not hasattr(section,'response') or str(section.response)!='TRACTION_SEPARATION':
            raise ValueError('Choose a traction-separation cohesive section for zero geometric thickness')
        if str(getattr(section,'initialThicknessType','SOLVER_DEFAULT'))=='GEOMETRY':
            raise ValueError('The cohesive constitutive thickness must use Solver default or Specify, not Geometry, for coincident node pairs')
    names=[n.strip() for n in interface_sets.replace(';',',').split(',') if n.strip()]
    selected_sets={}
    if scope=='Selected node sets':
        for name in names:
            if name not in node_sets:raise ValueError('Mesh node set not found or empty: '+name)
            selected_sets[name]=node_sets[name]
    result=insert(nodes,elements,scope,groups,selected_sets,progress)
    if any(name.upper() in ('VP_BULK','VP_COHESIVE') for name in list(element_sets)+list(node_sets)):
        raise ValueError('Source sets VP_BULK / VP_COHESIVE are reserved for generated mesh output')
    assignments=[]
    for assignment in source.sectionAssignments:
        if getattr(assignment,'suppressed',False):continue
        region=assignment.region
        if isinstance(region,tuple):
            name=region[0];region=None
            for repository in (source.sets,source.allInternalSets):
                if name in repository:region=repository[name];break
            if region is None:raise ValueError('Could not resolve the source section region: '+name)
        labels=element_labels(region,dimension)
        if labels:
            name='VP_SECTION_%03d'%(len(assignments)+1)
            if name in element_sets:raise ValueError('Source set conflicts with generated section-set name: '+name)
            element_sets[name]=labels;assignments.append((name,assignment.sectionName))
    base=source.name+(suffix.strip() or '_Cohesive');target=base;i=1
    while target in model.parts:target=base+'_%d'%i;i+=1
    folder=tempfile.mkdtemp(prefix='voronoi_cohesive_')
    path=os.path.abspath(os.path.expanduser(output_prefix))+'_cohesive.inp' if output_prefix else os.path.join(folder,'mesh.inp')
    if not os.path.isdir(os.path.dirname(path)):raise ValueError('Cohesive export directory does not exist')
    write_inp(path,target,result,element_sets,node_sets)
    from abaqus import mdb
    temp_name='VPmesh_'+uuid.uuid4().hex[:10];part=None
    try:
        if progress:progress('mesh_import',detail='Importing a new mesh Part with zero-thickness cohesive elements')
        mdb.ModelFromInputFile(name=temp_name,inputFileName=path)
        temporary=mdb.models[temp_name]
        imported=next((temporary.parts[n] for n in temporary.parts.keys() if n.upper()==target.upper()),None)
        if imported is None:raise ValueError('The generated mesh Part was not imported')
        part=model.Part(name=target,objectToCopy=imported)
        if len(part.nodes)!=len(result['nodes']) or len(part.elements)!=len(elements)+len(result['cohesive']):
            raise ValueError('Imported mesh node/element count mismatch')
        # Compare every actual imported element, including node order and type.
        expected={e['label']:e for e in result['solids']+result['cohesive']}
        for e in part.elements:
            want=expected[e.label]
            if str(e.type)!=want['type'] or tuple(n.label for n in e.getNodes())!=want['connectivity']:
                raise ValueError('Imported element connectivity/type changed: %s'%e.label)
        for n in part.nodes:
            if tuple(n.coordinates)!=result['nodes'][n.label]:raise ValueError('Mesh import moved a node')
        def actual_set(name):
            key=next((k for k in part.sets.keys() if k.upper()==name.upper()),None)
            if key is None:raise ValueError('Imported set is missing: '+name)
            return part.sets[key]
        for name,labels in element_sets.items():
            if {e.label for e in actual_set(name).elements}!=set(labels):raise ValueError('Element set changed during mesh import: '+name)
        for name,labels in node_sets.items():
            mapped={copy for n in labels for copy in result['node_copies'][n]}
            if {n.label for n in actual_set(name).nodes}!=mapped:raise ValueError('Node set changed during mesh import: '+name)
        for name,section in assignments:part.SectionAssignment(region=actual_set(name),sectionName=section)
        if section_name:part.SectionAssignment(region=actual_set('VP_COHESIVE'),sectionName=section_name)
    except Exception:
        if part is not None and target in model.parts:del model.parts[target]
        raise
    finally:
        if temp_name in mdb.models:del mdb.models[temp_name]
    report=result['report']
    report.update({'source_part':source.name,'result_part':target,'input_file':path,
        'cohesive_section':section_name or None,'solid_section_assignments_transferred':len(assignments),
        'element_sets_preserved':sorted(element_sets),'node_sets_preserved':sorted(node_sets),
        'source_unchanged':True,'result_representation':'orphan mesh Part',
        'review_required':'Assembly instances, loads, boundary conditions, surfaces and material orientations are not transferred. Apply them to the new mesh Part.',
        'source_surface_names_not_transferred':list(source.surfaces.keys()),
        'timings_seconds':{'cohesive_total':time.perf_counter()-started}})
    with open(path+'.report.json','w') as stream:json.dump(report,stream,indent=2)
    with open(path+'.nodes.json','w') as stream:json.dump(result['node_copies'],stream,separators=(',',':'))
    return part,report
