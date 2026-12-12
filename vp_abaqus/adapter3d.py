from core.tessellation import Domain
from core.topology3d import network,interior_point,face_area


def read_domain(part):
    from abaqusConstants import THREE_D,DEFORMABLE_BODY
    if part.space!=THREE_D or part.type!=DEFORMABLE_BODY or not len(part.cells):
        raise ValueError('3D requires a deformable solid Part')
    if len(part.elements) or len(part.nodes): raise ValueError('3D generation requires unmeshed geometry; use a geometry-only copy')
    volume=part.getVolume(cells=part.cells[:],relativeAccuracy=1e-9)
    def cropped_domain():
        from core.cropping import covering_domain
        bounds=part.cells.getBoundingBox()
        return covering_domain(bounds['low'],bounds['high'],volume)
    # Keep the existing fast path for simple axis-aligned blocks. Other solids
    # use the exact native bounding box and a very small Boolean safety margin.
    if len(part.cells)!=1 or len(part.vertices)!=8 or len(part.faces)!=6 or len(part.edges)!=12:
        return cropped_domain()
    points=[v.pointOn[0] for v in part.vertices]
    lo=tuple(min(p[k] for p in points) for k in range(3)); hi=tuple(max(p[k] for p in points) for k in range(3))
    d=Domain(bounds=(lo,hi))
    corners=set(tuple(int(abs(p[k]-hi[k])<d.tol) for k in range(3)) for p in points)
    if len(corners)!=8 or any(any(min(abs(p[k]-lo[k]),abs(p[k]-hi[k]))>d.tol for k in range(3)) for p in points):
        return cropped_domain()
    from core.geometry2d import distance
    for e in part.edges:
        indices=e.getVertices()
        if len(indices)!=2:
            return cropped_domain()
        chord=distance(part.vertices[indices[0]].pointOn[0],part.vertices[indices[1]].pointOn[0])
        if abs(e.getSize(printResults=False)-chord)>d.tol:
            return cropped_domain()
    if abs(volume-d.measure)>d.measure*1e-6:
        return cropped_domain()
    return d


def apply(model,part,domain,result,create_sets=True,progress=None):
    """Rebuild the existing block as a conforming finite-face solid complex.

    RemoveCells retains the original outer shell. WirePolyLine imprints the
    finite edge graph, CoverEdges fills internal polygons, and one AddCells
    operation converts the closed network into neighboring native Cells.
    No bisector is extended across unrelated volumes, no orphan mesh is used.
    """
    if hasattr(domain,'crop_info'):
        from vp_abaqus.adapter_crop3d import apply as apply_crop
        return apply_crop(model,part,domain,result,create_sets,progress=progress)
    from abaqusConstants import IMPRINT,ON
    import part as part_module  # Loads CAE's geometry-repair feature methods.
    if not result['report']['valid']: raise ValueError('3D tessellation failed validation; Part unchanged')
    if create_sets and any('Grain_%04d'%c['id'] in part.sets for c in result['cells']): raise ValueError('Grain set names already exist')
    if progress:progress('topology',detail='Building a conforming shared-face network')
    graph=network(result['cells'],domain.tol*5)
    vertices=graph['vertices']
    polygons=[[vertices[i] for i in face['vertices']] for face in graph['faces']]
    centers=[tuple(sum(v[k] for v in face)/len(face) for k in range(3)) for face in polygons]
    report=result['report']
    report['abaqus_3d_method']='finite_face_network'
    original_part=part;imported=False
    try:
        if report.get('external_geometry'):
            from vp_abaqus.adapter_step3d import import_part
            part=import_part(model,report['external_geometry']['path'],result['cells'],domain.tol*5,progress)
            imported=True;report['abaqus_3d_method']='external_step_bulk_merge'
        elif len(result['cells'])>1:
            part.RemoveCells(cellList=part.cells[:])
            if len(part.cells): raise RuntimeError('Could not convert original block to its shell')
            if progress:progress('native_edges',detail='Imprinting %d edges'%len(graph['edges']))
            part.WirePolyLine(points=tuple((vertices[a],vertices[b]) for a,b in graph['edges']),mergeType=IMPRINT,meshable=ON)
            for index,(polygon,center) in enumerate(zip(polygons,centers)):
                if progress:progress('native_faces',index+1,len(polygons),'Creating finite grain faces')
                existing=part.faces.findAt(coordinates=center,printWarning=False)
                if existing is not None:
                    if abs(existing.getSize(printResults=False)-face_area(polygon))>domain.scale**2*1e-7:
                        raise RuntimeError('Imprinted shell face differs from expected finite polygon')
                    continue
                edges=[]
                for a,b in zip(polygon,polygon[1:]+polygon[:1]):
                    mid=tuple((a[k]+b[k])/2 for k in range(3))
                    edge=part.edges.findAt(coordinates=mid,printWarning=False)
                    if edge is None: raise RuntimeError('Finite interface edge could not be located')
                    edges.append(edge)
                part.CoverEdges(edgeList=tuple(edges),tryAnalytical=True)
            if progress:progress('native_solids',detail='Converting the face network to solid grains')
            part.AddCells(faceList=part.faces[:])
        if progress:progress('native_verification',detail='Checking grain volumes and shared boundaries')
        if len(part.cells)!=len(result['cells']): raise RuntimeError('3D Cell count mismatch: expected %d, got %d'%(len(result['cells']),len(part.cells)))
        total=sum(c.getSize(printResults=False) for c in part.cells)
        if abs(total-domain.measure)>domain.measure*1e-6: raise RuntimeError('Total Abaqus volume mismatch')
        assigned=[]; errors=[]
        for grain in result['cells']:
            native=part.cells.findAt(coordinates=interior_point(grain),printWarning=False)
            if native is None or native.index in assigned: raise RuntimeError('Could not map each grain to a unique Abaqus Cell')
            volume=native.getSize(printResults=False)
            if abs(volume-grain['measure'])>max(domain.measure*1e-8,grain['measure']*1e-5): raise RuntimeError('Per-grain Abaqus volume mismatch')
            assigned.append(native.index); errors.append(abs(volume-grain['measure'])/grain['measure'])
            grain['abaqus_volume']=volume
            grain['native_cell_indices']=[native.index]
        if len(part.faces)!=len(polygons): raise RuntimeError('Unexpected additional or missing geometric faces')
        for face,center in zip(graph['faces'],centers):
            native=part.faces.findAt(coordinates=center,printWarning=False)
            if native is None: raise RuntimeError('Expected shared geometric face was not found')
            if set(native.getCells())!=set(assigned[i] for i in face['owners']): raise RuntimeError('Abaqus shared-face adjacency differs from the power diagram')
        if create_sets:
            for grain,index in zip(result['cells'],assigned):
                part.Set(name='Grain_%04d'%grain['id'],cells=part.cells[index:index+1])
        report.update({'abaqus_status':'partitioned_verified','abaqus_cell_count':len(part.cells),
                       'abaqus_total_volume':total,'abaqus_face_count':len(part.faces),
                       'abaqus_shared_interface_count':sum(len(f['owners'])==2 for f in graph['faces']),
                       'abaqus_max_relative_volume_error':max(errors),
                       'abaqus_assignments_note':'Review inherited cell-based sections, sets and assembly regions after shell reconstruction.'})
        if imported:
            target=original_part.name;source=part.name
            del model.parts[target];model.parts.changeKey(fromName=source,toName=target)
            part=model.parts[target]
    except Exception:
        if imported and part.name in model.parts:del model.parts[part.name]
        report['unsuccessful_abaqus_partitions']+=1
        report['abaqus_status']='failed_part_may_be_modified'
        raise
    return part
