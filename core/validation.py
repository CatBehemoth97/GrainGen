from __future__ import division
import math
from core.tessellation import interfaces
from core.geometry2d import distance


def validate(domain,cells,targets=None,circularities=None):
    tol=domain.tol; minimum=domain.measure*1e-12
    shared=interfaces(domain,cells); neighbors=[set() for _ in cells]
    for i,j,item in shared: neighbors[i].add(j); neighbors[j].add(i)
    for c,n in zip(cells,neighbors): c['neighbors']=sorted(i+1 for i in n)
    total=sum(c['measure'] for c in cells)
    result={'requested_grain_count':len(cells),'actual_grain_count':sum(c['measure']>minimum for c in cells),
            'domain_measure':domain.measure,'generated_measure':total,'conservation_relative_error':abs(total-domain.measure)/domain.measure,
            'degenerate_cells':sum(c['measure']<=minimum for c in cells),
            'minimum_edge_length':min([distance(a,b) for c in cells for a,b in c['edges']] or [0]),
            'unsuccessful_abaqus_partitions':0,'abaqus_status':'not_run'}
    result['size_relative_rms']=math.sqrt(sum(((c['measure']-t)/t)**2 for c,t in zip(cells,targets))/len(cells)) if targets else None
    result['circularity_rms']=math.sqrt(sum((c['circularity']-t)**2 for c,t in zip(cells,circularities))/len(cells)) if circularities else None
    # Every vertex must satisfy its owner's power inequalities. This proves no
    # positive-measure overlap; conservation then checks for gaps.
    violations=0; shared_errors=0
    for c in cells:
        for p in [v for piece in c['geometry'] for v in piece]:
            own=sum((p[k]-c['seed'][k])**2 for k in range(domain.dimension))-c['weight']
            if any(own>sum((p[k]-d['seed'][k])**2 for k in range(domain.dimension))-d['weight']+tol*domain.scale*20 for d in cells): violations+=1
    for i,j,item in shared:
        other=cells[j]['edges'] if domain.dimension==2 else cells[j]['geometry']
        if domain.dimension==2:
            from core.geometry2d import cross
            a,b=item
            length=distance(a,b)
            matching=0.0
            for u,v in other:
                if abs(cross(a,b,u))<=tol*length*10 and abs(cross(a,b,v))<=tol*length*10:
                    ts=[sum((q[k]-a[k])*(b[k]-a[k]) for k in range(2))/length**2 for q in (u,v)]
                    matching+=max(0,min(1,max(ts))-max(0,min(ts)))*length
            if abs(matching-distance(a,b))>tol*50: shared_errors+=1
        else:
            if not any(all(any(distance(v,w)<=tol*20 for w in face) for v in item) for face in other): shared_errors+=1
    result['power_inequality_violations']=violations; result['shared_interface_errors']=shared_errors
    result['valid']=result['conservation_relative_error']<1e-7 and not violations and not result['degenerate_cells'] and not shared_errors
    return result
