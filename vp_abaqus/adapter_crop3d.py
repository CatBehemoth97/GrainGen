"""Generate in a tight covering box, then intersect with an exact native Part."""
import copy
import uuid
from core.tessellation import Domain
from core.validation import validate
from core.cropping import power_owner,finalize_statistics


def _cells(array,indices):
    words=[0]*(max(indices)//32+1)
    for i in indices: words[i//32]|=1<<(i%32)
    return array.getSequenceFromMask(mask=('['+' '.join('#%x'%word for word in words)+' ]',))


def _box(model,name,extents):
    from abaqusConstants import THREE_D,DEFORMABLE_BODY
    sketch=model.ConstrainedSketch(name=name+'_sketch',sheetSize=max(extents)*3)
    try:
        sketch.rectangle(point1=(0,0),point2=extents[:2])
        part=model.Part(name=name,dimensionality=THREE_D,type=DEFORMABLE_BODY)
        part.BaseSolidExtrude(sketch=sketch,depth=extents[2])
        return part
    finally: del model.sketches[sketch.name]


def apply(model,source,domain,result,create_sets=True,progress=None):
    """Caller supplies a newly created copy; the original Part is never removed."""
    from abaqusConstants import ON
    import part as part_module
    import assembly as assembly_module
    from vp_abaqus import adapter3d
    target_name=source.name
    if create_sets and any('Grain_%04d'%c['id'] in source.sets for c in result['cells']): raise ValueError('Grain set names already exist')
    assembly=model.rootAssembly
    prefix='VPtmp_'+uuid.uuid4().hex[:10]
    temporary_parts=[]; temporary_instances=[]; completed=None
    report=result['report']; report['abaqus_3d_method']='covering_box_exact_boolean_crop'
    def instance(name,part,translation=None):
        obj=assembly.Instance(name=name,part=part,dependent=ON)
        temporary_instances.append(name)
        if translation is not None: assembly.translate(instanceList=(name,),vector=translation)
        return obj
    try:
        if progress:progress('outside',detail='Constructing the exact outside cutter')
        extents=tuple(domain.hi[k]-domain.lo[k] for k in range(3))
        plain=_box(model,prefix+'_box',extents); temporary_parts.append(plain.name)
        box_instance=instance(prefix+'_box_i',plain,domain.lo)
        source_instance=instance(prefix+'_target_i',source)
        outside=assembly.PartFromBooleanCut(name=prefix+'_outside',instanceToBeCut=box_instance,cuttingInstances=(source_instance,))
        temporary_parts.append(outside.name)
        from engine.native import NativeEngine
        checker=NativeEngine()
        if report.get('external_geometry'):
            from vp_abaqus.adapter_step3d import import_part
            structured=import_part(model,report['external_geometry']['path'],result['cells'],domain.tol*5,progress)
            temporary_parts.append(structured.name)
            structured_instance=instance(prefix+'_structured_i',structured)
        else:
            structured=model.Part(name=prefix+'_structured',objectToCopy=plain); temporary_parts.append(structured.name)
            local=Domain(bounds=((0,0,0),extents))
            shifted=copy.deepcopy(result['cells'])
            for grain in shifted:
                grain['seed']=tuple(grain['seed'][k]-domain.lo[k] for k in range(3))
                grain['geometry']=[[tuple(p[k]-domain.lo[k] for k in range(3)) for p in face] for face in grain['geometry']]
                grain['edges']=[(tuple(a[k]-domain.lo[k] for k in range(3)),tuple(b[k]-domain.lo[k] for k in range(3))) for a,b in grain['edges']]
            proxy={'cells':shifted,'report':checker.validate(local,shifted)}
            adapter3d.apply(model,structured,local,proxy,False,progress=progress)
            structured_instance=instance(prefix+'_structured_i',structured,domain.lo)
        outside_instance=instance(prefix+'_outside_i',outside)
        if progress:progress('crop',detail='Intersecting the structure with the source solid')
        completed=assembly.PartFromBooleanCut(name=prefix+'_cropped',instanceToBeCut=structured_instance,cuttingInstances=(outside_instance,))
        count=len(result['cells'])
        volumes=[0.0]*count; surfaces=[0.0]*count; indices=[[] for _ in range(count)]; neighbors=[set() for _ in range(count)]
        native_owners={}; points=[]; point_owners=[]
        for native in completed.cells:
            if progress:progress('crop_statistics',native.index+1,len(completed.cells),'Measuring exact cropped grain volumes')
            point=completed.getCentroid(cells=completed.cells[native.index:native.index+1])
            if len(point)==1: point=point[0]
            owner=power_owner(point,result['cells'])
            native_owners[native.index]=owner
            volumes[owner]+=completed.getVolume(cells=completed.cells[native.index:native.index+1],relativeAccuracy=1e-9); indices[owner].append(native.index)
            for v in native.getVertices():
                p=completed.vertices[v].pointOn[0]
                points.append(p);point_owners.append(owner)
        violations=checker.power_violations([c['seed'] for c in result['cells']],[c['weight'] for c in result['cells']],points,point_owners,domain.scale**2*1e-6)
        shared=0
        for face in completed.faces:
            if progress:progress('crop_surfaces',face.index+1,len(completed.faces),'Measuring exact grain-boundary areas')
            cell_ids=face.getCells()
            if len(cell_ids) not in (1,2): raise RuntimeError('Cropped Part has a nonmanifold geometric face')
            owners=set(native_owners[i] for i in cell_ids)
            if len(cell_ids)==2 and len(owners)==1: continue
            area=completed.getArea(faces=completed.faces[face.index:face.index+1],relativeAccuracy=1e-8)
            for owner in owners:
                surfaces[owner]+=area; neighbors[owner].update(owners-{owner})
            if len(owners)==2: shared+=1
        if violations: raise RuntimeError('Cropped geometry violates the generating power cells')
        minimum=min([e.getSize(printResults=False) for e in completed.edges] or [0])
        report['crop_diagnostics']={'retained_volume':sum(volumes),'expected_volume':domain.crop_info['target_part_volume'],
                                    'outside_volume':sum(c.getSize(printResults=False) for c in outside.cells),
                                    'cropped_bounds':completed.cells.getBoundingBox()}
        finalize_statistics(result,domain,volumes,surfaces,indices,neighbors,minimum)
        report['size_converged']=report['size_relative_rms']<=report.get('requested_size_tolerance',0.02)
        if create_sets:
            for grain in result['cells']:
                completed.Set(name='Grain_%04d'%grain['id'],cells=_cells(completed.cells,grain['native_cell_indices']))
        report.update({'abaqus_status':'partitioned_verified','abaqus_cell_count':len(completed.cells),
                       'abaqus_total_volume':sum(volumes),'abaqus_face_count':len(completed.faces),
                       'abaqus_shared_interface_count':shared,'native_power_inequality_violations':violations,
                       'abaqus_assignments_note':'Cropped geometry is a new Part. Original cell-based attributes are not transferred.'})
    except Exception:
        report['unsuccessful_abaqus_partitions']+=1; report['abaqus_status']='failed_crop'
        if completed is not None and completed.name in model.parts: del model.parts[completed.name]
        raise
    finally:
        for name in reversed(temporary_instances):
            if name in assembly.features: del assembly.features[name]
        for name in reversed(temporary_parts):
            if name in model.parts: del model.parts[name]
    # Only the disposable copy made by the caller is replaced after success.
    final_name=completed.name
    del model.parts[target_name]
    model.parts.changeKey(fromName=final_name,toName=target_name)
    return model.parts[target_name]
