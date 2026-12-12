from __future__ import division
import random
from core.distributions import targets,sample
from core.optimization import optimize
from core.validation import validate


def generate(domain,count=20,size=None,morphology=None,seed=42,characteristic=1.0,tolerance=0.02,max_iterations=8,coefficients=(1,1,0.01),sphericity=None,shape_tolerance=0.02,calculator=None,linear_solver=None,validator=None,progress=None,sparse_solver=None,face_quality=0.0,quality_passes=48,regularization=None):
    if progress:progress('sampling',detail='Preparing target sizes and shape coefficients')
    if tolerance<=0 or max_iterations<0: raise ValueError('Tolerance must be positive and iterations nonnegative')
    if len(coefficients)!=3 or any(x<0 for x in coefficients): raise ValueError('Objective weights must be nonnegative')
    rng=random.Random(seed)
    target=targets(size or {'type':'constant','value':1},count,domain.measure,domain.dimension,rng,characteristic)
    n=len(target['measures'])
    circularities=sample(morphology,n,rng,True) if morphology and domain.dimension==2 else None
    sphericities=sample(sphericity,n,rng,True) if sphericity and domain.dimension==3 else None
    if not 0<shape_tolerance<=1: raise ValueError('Shape RMS tolerance must lie in (0, 1]')
    sites=domain.seeds(n,rng)
    if sphericities is not None:
        from core.sphericity import optimize as optimize_sphericity
        cells,weights,history=optimize_sphericity(domain,sites,target['measures'],sphericities,tolerance,max_iterations,rng,coefficients,shape_tolerance,calculator,linear_solver,progress,sparse_solver)
    else:
        cells,weights,history=optimize(domain,sites,target['measures'],circularities,tolerance,max_iterations,rng,coefficients,calculator,linear_solver,progress,sparse_solver)
    if regularization is not None:
        if face_quality:
            raise ValueError('Choose regularization or legacy Face Quality separately')
        from core.edge_collapse import regularize
        cells, history['regularization'] = regularize(
            domain,cells,target['measures'],sphericities or circularities,regularization,
            tolerance,shape_tolerance,calculator,linear_solver,sparse_solver,validator,progress)
    elif face_quality:
        from core.face_quality import improve
        cells, history['face_quality'] = improve(
            domain, cells, target['measures'], sphericities or circularities,
            face_quality, tolerance, shape_tolerance, calculator, linear_solver,
            sparse_solver, progress, quality_passes)
    if progress:progress('validation',detail='Checking every grain and every power inequality')
    report=(validator or validate)(domain,cells,target['measures'],circularities)
    report.update(history); report['normalization_factor']=target['normalization_factor']
    report['size_converged']=report['size_relative_rms']<=tolerance
    report['morphology_note']='Circularity is isoperimetric, not Wadell roundness. Targets may be unattainable.'
    report['seed']=seed
    if domain.dimension==3:
        from core.sphericity import rms
        for i,c in enumerate(cells):
            c['covering_sphericity']=c['sphericity']
            c['target_sphericity']=sphericities[i] if sphericities is not None else None
        report['sphericity_rms']=rms(cells,sphericities) if sphericities is not None else None
        report['covering_sphericity_rms']=report['sphericity_rms']
        report['sphericity_fit_converged']=report['sphericity_rms']<=shape_tolerance if sphericities is not None else None
        report['covering_sphericity_fit_converged']=report['sphericity_fit_converged']
        report['sphericity_scope']='simple_generation_domain_before_crop'
        report['sphericity_distribution']=sphericity
        report['requested_shape_tolerance']=shape_tolerance
    return {'dimension':domain.dimension,'targets':target,'circularities':circularities,'sphericities':sphericities,'cells':cells,'report':report}
