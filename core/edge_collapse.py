"""Planarity-preserving edge collapse for clipped Laguerre diagrams.

Equal power at the merged vertex is linear in its position and the incident
weights. Project onto that constraint and rebuild the cells. This keeps the
CAD faces planar and retains the power inequalities used by the crop adapter.
"""
import math
from collections import Counter
from core.geometry3d import dot, sub
from core.optimization import solve, fit_weights, size_error
from core.tessellation import compute
from core.topology3d import network
from core.grain_quality import Geometry, settings, limits


def _boundary_basis(domain, points):
    """Return a point and free directions on all incident domain planes."""
    dim = domain.dimension
    base = [sum(axis)/len(points) for axis in zip(*points)]
    axes = [tuple(float(i==j) for j in range(dim)) for i in range(dim)]
    tol = 10*domain.tol
    if dim==3:
        free = []
        for k in range(3):
            fixed = [u for u in (domain.lo[k],domain.hi[k]) if any(abs(p[k]-u)<tol for p in points)]
            if len(fixed)>1:
                raise ValueError('Opposite domain planes')
            if fixed:
                base[k] = fixed[0]
            else:
                free.append(axes[k])
        return base, free

    polygon = domain.polygon
    sides = []
    for a,b in zip(polygon,polygon[1:]+polygon[:1]):
        length = math.dist(a,b)
        direction = tuple(v/length for v in sub(b,a))
        for p in points:
            u = dot(sub(p,a),direction)
            if -tol<=u<=length+tol and math.dist(p,tuple(x+u*d for x,d in zip(a,direction)))<tol:
                sides.append((a,b,direction))
                break
    if not sides:
        return base,axes
    if len(sides)==1:
        a,b,direction = sides[0]
        u = dot(sub(base,a),direction)
        return tuple(x+u*d for x,d in zip(a,direction)),[direction]
    common = set(sides[0][:2])
    for side in sides[1:]:
        common.intersection_update(side[:2])
    if len(common)!=1:
        raise ValueError('Incompatible boundary segments')
    return common.pop(),[]


def merge_vertex(domain, cells, graph, keys):
    """Minimize the squared weight corrections subject to an exact common vertex."""
    points = [graph.vertices[key] for key in keys]
    owners = sorted(set.union(*(graph.owners[key] for key in keys)))
    origin,basis = _boundary_basis(domain,points)
    if len(owners)<len(basis)+2:
        raise ValueError('Insufficient incident grains')
    # p_i(origin + B*t) = p_i(origin) + 2*(origin-site_i).B*t + |B*t|^2
    # Subtracting the mean cancels the last term and fixes the weight gauge.
    rows = []
    for i in owners:
        delta = sub(origin,cells[i]['seed'])
        rows.append([2*dot(delta,d) for d in basis]+[dot(delta,delta)-cells[i]['weight']])
    mean = [sum(col)/len(rows) for col in zip(*rows)]
    centered = [sub(row,mean) for row in rows]
    cols = list(zip(*centered))
    t = solve([[dot(a,b) for b in cols[:-1]] for a in cols[:-1]],
              [-dot(a,cols[-1]) for a in cols[:-1]])
    point = tuple(x+sum(c*d[k] for c,d in zip(t,basis)) for k,x in enumerate(origin))
    if not domain.contains(point) or max(math.dist(point,p) for p in points)>2*sum(
            math.dist(points[0],p) for p in points[1:]):
        raise ValueError('Remote merge vertex')
    corrections = {i:row[-1]+dot(t,row[:-1]) for i,row in zip(owners,centered)}
    return point, corrections


def _joined(cells,point,owners,tol):
    return all(any(math.dist(v,point)<=tol for face in cells[i]['geometry'] for v in face)
               for i in owners)


def _error(cells,shape,metric):
    if not shape:
        return 0.
    return math.sqrt(sum((c[metric]-t)**2 for c,t in zip(cells,shape))/len(cells))


def regularize(domain,cells,targets,shape,options,tolerance,shape_tolerance,calculator,
               linear_solver,sparse_solver,validator,progress):
    dim = domain.dimension
    cfg = settings(options,dim)
    lim = limits(cfg,dim,domain.measure,len(cells))
    baseline = [c['measure'] for c in cells]
    metric = 'sphericity' if dim==3 else 'circularity'
    max_shape = max(shape_tolerance,_error(cells,shape,metric)+.002)
    max_size = max(tolerance**2,size_error(cells,targets))
    graph = Geometry(domain,cells,lim)
    report = dict(settings=cfg,limits=lim,before=graph.stats,site_updates=0,
                  passes=0,attempts=0,collapsed_edges=0,paired_collapses=0,
                  method='constrained power vertex merge',operations=[])
    reasons = Counter()
    calculate = calculator or compute
    checked = validator
    if checked is None:
        from core.validation import validate
        checked = validate

    def change(trial):
        return max(abs(c['measure']/v-1) for c,v in zip(trial,baseline))

    def accept(trial,merges=()):
        nonlocal cells,graph
        if len(trial)!=len(baseline) or any(c['measure']<=domain.measure*1.e-12 for c in trial):
            reasons['lost_grain']+=1
            return False
        if change(trial)>cfg['volume']*.01+1.e-10 or size_error(trial,targets)>max_size+1.e-12:
            reasons['volume_or_size']+=1
            return False
        if _error(trial,shape,metric)>max_shape+1.e-10:
            reasons['shape']+=1
            return False
        if any(not _joined(trial,p,delta,domain.tol*5) for p,delta,n in merges):
            reasons['missing_junction']+=1
            return False
        candidate = Geometry(domain,trial,lim)
        if merges and len(candidate.vertices)>len(graph.vertices)-sum(n for _,_,n in merges):
            reasons['topology']+=1
            return False
        if not candidate.better_than(graph,lim):
            reasons['quality']+=1
            return False
        if dim==3:
            network(trial,domain.tol*5)
        elif len(domain.pieces)>1:
            from vp_abaqus.adapter2d import connected
            if not all(connected(c,domain.tol) for c in trial):
                reasons['disconnected']+=1
                return False
        if not checked(domain,trial,targets)['valid']:
            reasons['validation']+=1
            return False
        cells,graph = trial,candidate
        return True

    # Stage A. Start with a proposal from the original facet optimizer.
    # Refit against the measured baseline and require all four criteria to
    # pass the same acceptance guard as the subsequent neighborhood moves.
    facet = lim['area'] if dim==3 else lim['edge']
    fit_tol = min(tolerance,.001,cfg['volume']*.001)
    if graph.bad and facet and fit_tol:
        from core.face_quality import improve
        percent = min(100.,100*facet/(domain.measure/len(cells))**((dim-1)/dim))
        # If the first proposal would introduce a worse edge, try a
        # smaller search radius. Acceptance always uses the requested limits.
        for factor in (1.,.8):
            if report['site_updates']:
                break
            try:
                proposal,_ = improve(domain,cells,baseline,shape,percent*factor,fit_tol,shape_tolerance,
                                     calculator,linear_solver,sparse_solver,progress,48)
                if proposal is not cells:
                    # A useful area fit can create one tiny edge. Backtrack the
                    # site displacements, refitting volumes before committing.
                    for fraction in (1.,.98,1.02,.92,.8,.55):
                        if fraction==1.:
                            trial = proposal
                        else:
                            sites = [tuple(x+fraction*(y-x) for x,y in zip(c['seed'],q['seed']))
                                     for c,q in zip(cells,proposal)]
                            if not all(domain.contains(p) for p in sites):
                                continue
                            trial,_,_ = fit_weights(domain,sites,baseline,[c['weight'] for c in proposal],
                                fit_tol,max_iterations=6,calculator=calculator,
                                linear_solver=linear_solver,sparse_solver=sparse_solver)
                        if accept(trial):
                            report['site_updates']+=1
                            break
            except (ValueError,ArithmeticError):
                reasons['invalid_geometry']+=1
    for step in range(min(24,cfg['passes']*8)):
        if not graph.bad or not cfg['volume']:
            break
        if progress:
            progress('regularization',step+1,cfg['passes']*8,'Fitting edges and face dimensions')
        sites = [c['seed'] for c in cells]
        rate = (.035,-.035,.012,-.012)[step%4]
        moved = set()
        group = graph.bad if step<4 else [graph.bad[((step-4)//4)%len(graph.bad)]]
        for ratio,center,owners in group:
            if step>=4 and len(owners)>2:
                owners = [owners[((step-4)//2)%len(owners)]]
            for i in owners:
                if i in moved:
                    continue
                p = sites[i]
                length = math.dist(p,center)
                if length<=domain.tol:
                    continue
                shift = rate*baseline[i]**(1./dim)/length
                q = tuple(x+shift*(y-x) for x,y in zip(p,center))
                if domain.contains(q):
                    sites[i] = q
                    moved.add(i)
        if not moved:
            continue
        try:
            trial,_,_ = fit_weights(domain,sites,baseline,[c['weight'] for c in cells],
                fit_tol,max_iterations=6,calculator=calculator,
                linear_solver=linear_solver,sparse_solver=sparse_solver)
            if accept(trial):
                report['site_updates']+=1
        except (ValueError,ArithmeticError):
            reasons['invalid_geometry']+=1
    report['after_fit'] = graph.stats
    # Bound full-domain rebuilds on large models. Report any truncated pass.
    budget = max(24,min(96,20000//len(cells)))*cfg['passes']
    locked = set()
    joints = []

    def attempt(batch):
        # Disjoint stars can share a single reconstruction. Bisect failed
        # batches to avoid losing an admissible operation to a bad neighbor.
        if not batch or report['attempts']>=budget:
            return False
        ok = False
        # Weight corrections alone can disturb volumes. Move the sites
        # radially instead, keeping the very same equal-power vertex.
        for fraction in (1.,0.,1.35):
            if report['attempts']>=budget:
                break
            sites = [c['seed'] for c in cells]
            weights = [c['weight'] for c in cells]
            report['attempts']+=1
            try:
                for point,delta,n in batch:
                    for i,value in delta.items():
                        v = sub(sites[i],point)
                        if fraction:
                            factor = math.sqrt(1.-fraction*value/dot(v,v))
                            sites[i] = tuple(x+factor*y for x,y in zip(point,v))
                            if not domain.contains(sites[i]):
                                raise ValueError('Site outside domain')
                        weights[i]+=(1.-fraction)*value
                trial = calculate(domain,sites,weights)
                if all(_joined(trial,p,ids,domain.tol*5) for p,ids in joints) and accept(trial,batch):
                    ok = True
                    break
            except (ValueError,ArithmeticError):
                reasons['invalid_geometry']+=1
        if ok:
            for point,delta,n in batch:
                locked.update(delta)
                joints.append((point,list(delta)))
                report['collapsed_edges']+=n
                report['paired_collapses']+=int(n==2)
                report['operations'].append(dict(vertex=point,grains=[i+1 for i in delta],edges=n))
            return True
        if len(batch)>1:
            mid = len(batch)//2
            left = attempt(batch[:mid])
            right = attempt(batch[mid:])
            return left or right
        return False

    # Stage B. Lock weights supporting accepted junctions so subsequent
    # attempts cannot split them. Retry nearby pairs on later passes.
    previous = 0
    for loop in range(cfg['passes']):
        if not graph.short or not cfg['volume'] or report['attempts']>=budget:
            break
        report['passes']+=1
        start = report['collapsed_edges']
        reserved = set(locked)
        batch = []
        neighbors = {}
        for length,a,b in graph.short:
            neighbors.setdefault(a,[]).append(b)
            neighbors.setdefault(b,[]).append(a)
        for length,a,b in graph.short:
            if reserved & (graph.owners[a]|graph.owners[b]):
                continue
            keys = [a,b]
            if loop%2==1:
                adjacent = [k for k in neighbors[a]+neighbors[b] if k not in keys and
                            not reserved & graph.owners[k]]
                if not adjacent:
                    continue
                keys.append(adjacent[0])
            try:
                point,delta = merge_vertex(domain,cells,graph,keys)
            except (ValueError,ArithmeticError):
                reasons['constraints']+=1
                continue
            batch.append((point,delta,len(keys)-1))
            reserved.update(delta)
        if progress:
            progress('edge_collapse',loop+1,cfg['passes'],'Testing %d junctions'%len(batch))
        attempt(batch)
        if loop%2==1 and report['collapsed_edges']==start and previous==start:
            break
        previous = start
    report.update(after=graph.stats,attempt_limit_reached=report['attempts']>=budget,
                  max_measure_change_percent=100*change(cells),
                  rejected=dict(reasons),scope='generation domain before native crop and repair')
    return cells,report
