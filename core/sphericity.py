"""Deterministic volume-constrained sphericity fitting in a simple 3D domain."""
import math
from core.geometry3d import centroid
from core.optimization import fit_weights,size_error,objective


def rms(cells,targets):
    return math.sqrt(sum((c['sphericity']-t)**2 for c,t in zip(cells,targets))/len(cells))


def optimize(domain,sites,volumes,sphericities,tolerance=0.02,max_iterations=8,rng=None,
             coefficients=(1,1,0.01),shape_tolerance=0.02,calculator=None,linear_solver=None,progress=None,sparse_solver=None):
    cells,weights,fit_history=fit_weights(domain,sites,volumes,tolerance=tolerance,calculator=calculator,linear_solver=linear_solver,progress=progress,sparse_solver=sparse_solver)
    best=objective(domain,cells,volumes,sphericities,coefficients)
    history=[best]; shape_history=[rms(cells,sphericities)]
    size_bound=max(tolerance**2,size_error(cells,volumes))*(1+1e-8)
    for iteration in range(max_iterations):
        if progress:progress('sphericity_fitting',iteration+1,max_iterations,'Sphericity RMS %.4g'%shape_history[-1])
        if shape_history[-1]<=shape_tolerance and size_error(cells,volumes)<=tolerance**2: break
        centers=[centroid(c['geometry']) for c in cells]
        proposals=[]
        for rate in (0.35,-0.15):
            proposals.append([tuple(p[k]+rate*(q[k]-p[k]) for k in range(3)) for p,q in zip(sites,centers)])
        if rng is not None:
            proposal=list(sites); i=rng.randrange(len(sites))
            step=domain.scale/len(sites)**(1/3)*0.18/(1+iteration*0.1)
            proposal[i]=tuple(x+rng.uniform(-step,step) for x in sites[i]); proposals.append(proposal)
        improved=False
        for proposal in proposals:
            if not all(domain.contains(p) for p in proposal): continue
            try: trial,tw,_=fit_weights(domain,proposal,volumes,weights,tolerance,max_iterations=25,calculator=calculator,linear_solver=linear_solver,progress=progress,sparse_solver=sparse_solver)
            except ValueError: continue
            if any(c['measure']<=domain.measure*1e-14 for c in trial) or size_error(trial,volumes)>size_bound: continue
            score=objective(domain,trial,volumes,sphericities,coefficients)
            if score<best-1e-12:
                sites,cells,weights,best=proposal,trial,tw,score; improved=True
        history.append(best); shape_history.append(rms(cells,sphericities))
        if not improved: break
    return cells,weights,{'size_history':fit_history,'objective_history':history,'sphericity_rms_history':shape_history}
