"""Geometry-independent helpers for tightly enclosed native 3D cropping."""
import math
from core.tessellation import Domain


def covering_domain(low,high,part_volume,padding_fraction=1e-4):
    if part_volume<=0: raise ValueError('Target Part has no positive volume')
    diagonal=math.sqrt(sum((high[k]-low[k])**2 for k in range(3)))
    if diagonal<=0 or any(high[k]<=low[k] for k in range(3)): raise ValueError('Invalid solid bounding box')
    padding=max(diagonal*padding_fraction,1e-6)
    domain=Domain(bounds=(tuple(x-padding for x in low),tuple(x+padding for x in high)))
    domain.crop_info={'target_part_volume':part_volume,'part_bounds':{'low':tuple(low),'high':tuple(high)},
                      'covering_bounds':{'low':domain.lo,'high':domain.hi},'padding':padding,
                      'covering_volume':domain.measure,'cover_to_part_volume_ratio':domain.measure/part_volume}
    return domain


def power_owner(point,cells):
    """The centroid of any subset of a convex power cell has the same owner."""
    return min(range(len(cells)),key=lambda i:sum((point[k]-cells[i]['seed'][k])**2 for k in range(3))-cells[i]['weight'])


def finalize_statistics(result,domain,volumes,surfaces,cell_indices,neighbors,minimum_edge):
    """Keep surviving grain IDs; normalize targets to the exact retained volume."""
    original=result['cells']; active=[i for i,v in enumerate(volumes) if v>0]
    if not active: raise ValueError('Cropping removed all grains')
    total=sum(volumes); exact=domain.crop_info['target_part_volume']
    conservation=abs(total-exact)/exact
    if conservation>1e-6: raise ValueError('Cropped volume %.12g differs from original Part %.12g (relative error %.3g)'%(total,exact,conservation))
    target=result['targets']; scale=exact/sum(target['measures'][i] for i in active)
    filtered={'raw_diameters':[target['raw_diameters'][i] for i in active],
              'measures':[target['measures'][i]*scale for i in active],
              'diameters':[target['diameters'][i]*scale**(1/3) for i in active],
              'normalization_factor':target['normalization_factor']*scale}
    grains=[]
    for i in active:
        grain=dict(original[i]); volume,surface=volumes[i],surfaces[i]
        if surface<=0: raise ValueError('Cropped grain has no boundary surface')
        grain.update({'covering_geometry':grain['geometry'],'geometry':[],'edges':[],
                      'measure':volume,'abaqus_volume':volume,'surface':surface,
                      'diameter':(6*volume/math.pi)**(1/3),
                      'sphericity':math.pi**(1/3)*(6*volume)**(2/3)/surface,
                      'native_cell_indices':cell_indices[i],
                      'neighbors':sorted(original[j]['id'] for j in neighbors[i])})
        grains.append(grain)
    errors=[(grain['measure']-t)/t for grain,t in zip(grains,filtered['measures'])]
    rms=math.sqrt(sum(e*e for e in errors)/len(errors))
    report=result['report']
    report.update({'covering_domain':domain.crop_info,'requested_grain_count':len(original),
                   'actual_grain_count':len(active),'domain_measure':exact,'generated_measure':total,
                   'conservation_relative_error':conservation,'size_relative_rms':rms,
                   'normalization_factor':filtered['normalization_factor'],'minimum_edge_length':minimum_edge,
                   'cropped_away_grain_ids':[c['id'] for i,c in enumerate(original) if i not in active],
                   'split_grain_ids':[original[i]['id'] for i in active if len(cell_indices[i])>1],
                   'post_crop_size_refit':False,
                   'size_fit_note':'Sizes are fitted in the covering box. Cropping changes them; actual residuals are reported.',
                   'geometry_export_note':'Exact cropped geometry is exported as STEP. JSON covering_geometry is the unclipped parent polyhedron.'})
    sphericities=result.get('sphericities')
    if sphericities is not None:
        retained=[sphericities[i] for i in active]
        report['sphericity_rms']=math.sqrt(sum((g['sphericity']-t)**2 for g,t in zip(grains,retained))/len(grains))
        report['sphericity_fit_converged']=report['sphericity_rms']<=report.get('requested_shape_tolerance',0.02)
        report['post_crop_sphericity_refit']=False
        result['sphericities']=retained
    result['cells']=grains; result['targets']=filtered
    return result
