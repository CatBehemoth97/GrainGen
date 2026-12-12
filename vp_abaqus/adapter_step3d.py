"""One bulk Boolean union of valid imported grains, retaining all interfaces."""
import uuid


def import_part(model,step_path,cells,tolerance,progress=None):
    from abaqus import mdb
    import part as part_module
    import assembly as assembly_module
    from abaqusConstants import THREE_D,DEFORMABLE_BODY,ON,GEOMETRY
    prefix='VPstep_'+uuid.uuid4().hex[:10];assembly=model.rootAssembly
    parts=[];instances=[];merged=None
    try:
        if progress:progress('import_geometry',detail='Reading the complete STEP structure')
        geometry=mdb.openStep(fileName=step_path,scale=1.0)
        for i in range(len(cells)):
            if progress:progress('import_geometry',i+1,len(cells),'Importing valid grain solids')
            name=prefix+'_%d'%i
            grain=model.PartFromGeometryFile(name=name,geometryFile=geometry,bodyNum=i+1,
                dimensionality=THREE_D,type=DEFORMABLE_BODY,stitchTolerance=tolerance)
            parts.append(name)
            if len(grain.cells)!=1:raise ValueError('STEP grain did not import as one solid')
            obj=assembly.Instance(name=name+'_i',part=grain,dependent=ON);instances.append(obj.name)
        if progress:progress('native_solids',detail='Merging imported grains with all internal boundaries retained')
        if len(instances)==1:
            merged=model.Part(name=prefix+'_final',objectToCopy=model.parts[parts[0]])
        else:
            merged=assembly.PartFromBooleanMerge(name=prefix+'_final',
                instances=tuple(assembly.instances[name] for name in instances),keepIntersections=True,domain=GEOMETRY)
        if len(merged.cells)!=len(cells):raise ValueError('Bulk STEP import changed the grain count')
        # Import as a single combined body would leave coincident disconnected
        # solids in CAE 2024. The one Boolean merge above makes shared faces.
        from core.topology3d import network
        graph=network(cells,tolerance)
        expected=sum(len(f['owners'])==2 for f in graph['faces'])
        actual=sum(len(f.getCells())==2 for f in merged.faces)
        if actual!=expected or len(merged.faces)!=len(graph['faces']):
            raise ValueError('Bulk STEP import did not preserve the conforming shared-face network')
        return merged
    except Exception:
        if merged is not None and merged.name in model.parts:del model.parts[merged.name]
        raise
    finally:
        for name in reversed(instances):
            if name in assembly.features:del assembly.features[name]
        for name in reversed(parts):
            if name in model.parts:del model.parts[name]
