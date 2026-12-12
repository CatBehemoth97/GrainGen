from __future__ import division
from core.geometry2d import distance,area,centroid
from core.tessellation import Domain,interfaces


def read_domain(part):
    """XY planar deformable shell, straight connected outer loop only."""
    from abaqusConstants import TWO_D_PLANAR,DEFORMABLE_BODY
    if part.space!=TWO_D_PLANAR or part.type!=DEFORMABLE_BODY:
        raise ValueError('Select a TWO_D_PLANAR deformable Part (XY plane)')
    if len(part.faces)!=1 or len(part.cells)!=0:
        raise ValueError('Exactly one planar face is required')
    face=part.faces[0]; edges=[part.edges[i] for i in face.getEdges()]
    adjacency={}; lengths={}
    for edge in edges:
        vertices=edge.getVertices()
        if len(vertices)!=2: raise ValueError('Closed/curved edges unsupported')
        i,j=vertices
        a,b=part.vertices[i].pointOn[0],part.vertices[j].pointOn[0]
        chord=distance(a,b)
        if chord<=0 or abs(edge.getSize(printResults=False)-chord)>chord*1e-7:
            raise ValueError('Curved boundary unsupported')
        adjacency.setdefault(i,[]).append(j); adjacency.setdefault(j,[]).append(i)
    if not adjacency or any(len(v)!=2 for v in adjacency.values()): raise ValueError('Boundary is not a simple loop')
    start=min(adjacency); order=[start]; previous=None; current=start
    for _ in range(len(adjacency)):
        nxt=next(v for v in adjacency[current] if v!=previous)
        if nxt==start: break
        if nxt in order: raise ValueError('Invalid boundary topology')
        order.append(nxt); previous,current=current,nxt
    if len(order)!=len(adjacency): raise ValueError('Holes and disconnected regions unsupported')
    points=[part.vertices[i].pointOn[0] for i in order]
    domain=Domain(polygon=[p[:2] for p in points])
    if any(abs(p[2])>domain.tol for p in points): raise ValueError('Only XY plane at z=0 is supported')
    if abs(face.getSize(printResults=False)-domain.measure)>domain.measure*1e-6:
        raise ValueError('Face area differs from polygon area')
    return domain


def connected(cell,tol):
    # Connected polygon pieces must share an edge, not merely a vertex.
    pieces=cell['geometry']
    if len(pieces)<2: return bool(pieces)
    reached={0}
    while True:
        added=set()
        for i in reached:
            for j,p in enumerate(pieces):
                if j in reached: continue
                from core.geometry2d import cross
                for a,b in zip(p,p[1:]+p[:1]):
                    for u,v in zip(pieces[i],pieces[i][1:]+pieces[i][:1]):
                        length=distance(a,b)
                        if length<=tol: continue
                        if abs(cross(a,b,u))<tol*length and abs(cross(a,b,v))<tol*length:
                            ts=[sum((q[k]-a[k])*(b[k]-a[k]) for k in range(2))/length**2 for q in (u,v)]
                            if min(1,max(ts))-max(0,min(ts))>tol/length: added.add(j)
        if not added: return len(reached)==len(pieces)
        reached.update(added)


def apply(model,part,domain,result,create_sets=True,progress=None):
    if progress:progress('native_faces',detail='Creating the complete 2D partition sketch')
    if not result['report']['valid']: raise ValueError('Tessellation failed validation; Part unchanged')
    if any(not connected(c,domain.tol) for c in result['cells']):
        raise ValueError('A concave-domain grain is disconnected; cannot make one Face per grain. Try another seed/count.')
    if create_sets and any('Grain_%04d'%c['id'] in part.sets for c in result['cells']):
        raise ValueError('Grain set names already exist')
    name='__voronoi_partition__'
    if name in model.sketches: raise ValueError('Temporary sketch name already exists')
    sketch=model.ConstrainedSketch(name=name,sheetSize=domain.scale*2)
    try:
        for i,j,edge in interfaces(domain,result['cells']):
            a,b=edge
            if distance(a,b)>domain.tol: sketch.Line(point1=a,point2=b)
        if len(result['cells'])>1:
            part.PartitionFaceBySketch(faces=part.faces[:],sketch=sketch)
        if len(part.faces)!=len(result['cells']):
            raise RuntimeError('Partition face count mismatch: expected %d, got %d'%(len(result['cells']),len(part.faces)))
        actual_area=sum(f.getSize(printResults=False) for f in part.faces)
        if abs(actual_area-domain.measure)>domain.measure*1e-6: raise RuntimeError('Abaqus partition area mismatch')
        found=[]
        for c in result['cells']:
            p=max(c['geometry'],key=area); point=centroid(p)
            face=part.faces.findAt(coordinates=point+(0.0,))
            if face.index in found: raise RuntimeError('Two grains map to the same Abaqus Face')
            found.append(face.index)
            c['native_face_indices']=[face.index]
            actual=face.getSize(printResults=False)
            if abs(actual-c['measure'])>domain.measure*1e-6: raise RuntimeError('Per-grain Abaqus area mismatch')
        if create_sets:
            for c,index in zip(result['cells'],found):
                part.Set(name='Grain_%04d'%c['id'],faces=part.faces[index:index+1])
        result['report']['abaqus_status']='partitioned_verified'
        result['report']['abaqus_face_count']=len(part.faces)
        result['report']['abaqus_total_area']=actual_area
    except Exception:
        result['report']['unsuccessful_abaqus_partitions']+=1
        result['report']['abaqus_status']='failed_part_may_be_modified'
        raise
    finally:
        del model.sketches[name]
    return part
