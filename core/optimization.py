from __future__ import division
import math
from core.tessellation import compute, interfaces
from core.geometry2d import centroid, area, distance


def size_error(cells,targets):
    return sum(((c['measure']-t)/t)**2 for c,t in zip(cells,targets))/len(targets)


def solve(matrix,rhs):
    """Dense pivoted elimination; no NumPy dependency."""
    a=[list(row)+[b] for row,b in zip(matrix,rhs)]; n=len(a)
    for k in range(n):
        pivot=max(range(k,n),key=lambda i:abs(a[i][k]))
        a[k],a[pivot]=a[pivot],a[k]
        if abs(a[k][k])<1e-20: raise ValueError('Singular weight system')
        for i in range(k+1,n):
            ratio=a[i][k]/a[k][k]
            for j in range(k+1,n+1): a[i][j]-=ratio*a[k][j]
    x=[0.0]*n
    for i in range(n-1,-1,-1): x[i]=(a[i][n]-sum(a[i][j]*x[j] for j in range(i+1,n)))/a[i][i]
    return x


def fit_weights(domain,sites,targets,weights=None,tolerance=0.02,max_iterations=80,calculator=None,linear_solver=None,progress=None,sparse_solver=None):
    calculate=calculator or compute
    weights=list(weights) if weights is not None else [0.0]*len(sites)
    cells=calculate(domain,sites,weights); history=[]
    for iteration in range(max_iterations):
        err=size_error(cells,targets); history.append(math.sqrt(err))
        if progress:progress('size_fitting',iteration+1,max_iterations,'Size RMS %.4g'%math.sqrt(err))
        if math.sqrt(err)<=tolerance: break
        n=len(sites);use_sparse=sparse_solver is not None and n>=64
        matrix=None if use_sparse else [[0.0]*n for _ in sites];graph=[]
        for i,j,item in interfaces(domain,cells,use_hints=True):
            if domain.dimension==2: interface_measure=distance(*item)
            else:
                from core.geometry3d import cross,sub,dot
                interface_measure=sum(math.sqrt(dot(cross(sub(item[k],item[0]),sub(item[k+1],item[0])),cross(sub(item[k],item[0]),sub(item[k+1],item[0]))))/2 for k in range(1,len(item)-1))
            h=interface_measure/(2*distance(sites[i],sites[j]))
            if use_sparse:graph.append((i,j,h))
            else:
                matrix[i][i]+=h; matrix[j][j]+=h
                matrix[i][j]-=h; matrix[j][i]-=h
        # Small regularization recovers empty cells; gauge fixed by zero-mean weights.
        regularizer=domain.measure/domain.scale**2*1e-7
        rhs=[t-c['measure'] for c,t in zip(cells,targets)]
        if use_sparse:step=sparse_solver(n,graph,regularizer,rhs)
        else:
            for i in range(n): matrix[i][i]+=regularizer
            step=(linear_solver or solve)(matrix,rhs)
        limit=domain.scale**2
        largest=max(abs(x) for x in step)
        if largest>limit: step=[x*limit/largest for x in step]
        accepted=False
        for backtrack in range(22):
            factor=0.5**backtrack
            trial=[w+factor*s for w,s in zip(weights,step)]
            mean=sum(trial)/n; trial=[x-mean for x in trial]
            candidate=calculate(domain,sites,trial)
            if size_error(candidate,targets)<err and all(c['measure']>domain.measure*1e-14 for c in candidate):
                weights,cells=trial,candidate; accepted=True; break
        if not accepted: break
    return cells,weights,history


def objective(domain,cells,targets,circularities,coefficients):
    size=size_error(cells,targets)
    key='circularity' if domain.dimension==2 else 'sphericity'
    morphology=sum((c[key]-t)**2 for c,t in zip(cells,circularities))/len(cells)
    threshold=domain.scale*1e-4
    quality=sum(max(0,1-distance(a,b)/threshold)**2 for c in cells for a,b in c['edges'])/len(cells)
    return coefficients[0]*size+coefficients[1]*morphology+coefficients[2]*quality


def optimize(domain,sites,targets,circularities=None,tolerance=0.02,max_iterations=8,rng=None,coefficients=(1,1,0.01),calculator=None,linear_solver=None,progress=None,sparse_solver=None):
    cells,weights,fit_history=fit_weights(domain,sites,targets,tolerance=tolerance,calculator=calculator,linear_solver=linear_solver,progress=progress,sparse_solver=sparse_solver)
    history=[]
    if domain.dimension==3 or circularities is None: return cells,weights,{'size_history':fit_history,'objective_history':history}
    best=objective(domain,cells,targets,circularities,coefficients); history.append(best)
    for iteration in range(max_iterations):
        if progress:progress('circularity_fitting',iteration+1,max_iterations,'Adjusting grain positions')
        proposals=[]
        # Lloyd relaxation and its reverse allow increases or decreases in circularity.
        centers=[]
        for c in cells:
            center=tuple(sum(centroid(p)[k]*area(p) for p in c['geometry'])/c['measure'] for k in range(2))
            centers.append(center)
        for rate in (0.35,-0.15):
            proposals.append([tuple(p[k]+rate*(q[k]-p[k]) for k in range(2)) for p,q in zip(sites,centers)])
        if rng is not None:
            proposal=list(sites); index=rng.randrange(len(sites))
            step=domain.scale/math.sqrt(len(sites))*0.2/(1+iteration*0.1)
            proposal[index]=tuple(x+rng.uniform(-step,step) for x in sites[index]); proposals.append(proposal)
        improved=False
        for proposal in proposals:
            if not all(domain.contains(p) for p in proposal): continue
            try:
                trial,tw,_=fit_weights(domain,proposal,targets,weights,tolerance,max_iterations=25,calculator=calculator,linear_solver=linear_solver,progress=progress,sparse_solver=sparse_solver)
            except ValueError: continue
            score=objective(domain,trial,targets,circularities,coefficients)
            if score<best-1e-12:
                sites,cells,weights,best=proposal,trial,tw,score; improved=True
        history.append(best)
        if not improved: break
    return cells,weights,{'size_history':fit_history,'objective_history':history}
