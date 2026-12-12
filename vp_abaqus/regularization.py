"""Check actual CAD geometry after clipping and optional feature repair."""
from core.grain_quality import counts, statistics, limits, face_ratios
from core.face_quality import planar_dimensions
from core.geometry3d import dot, sub
from vp_abaqus.face_quality import _boundary_points


def inspect_geometry(part,dimension,lim,scale):
    lengths = [e.getSize(printResults=False) for e in part.edges]
    faces = []
    failed = []
    errors = []
    cache = {}
    if dimension==3:
        for face in part.faces:
            area = face.getSize(printResults=False)
            width = aspect = None
            try:
                points,_ = _boundary_points(part,face,scale*1.e-7,cache)
                center = face.pointOn[0]
                normal = face.getNormal(point=center)
                if points and all(abs(dot(sub(p,center),normal))<=scale*1.e-6 for p in points):
                    width,aspect = planar_dimensions(points,normal)
            except Exception as error:
                # A nonplanar CAD patch still contributes its area.
                if len(errors)<5: errors.append(str(error))
                width = aspect = None
            if width is None:
                failed.append(face.index)
            faces.append((area,width,aspect))
    stats = statistics(lengths,faces)
    stats.update(counts(lengths,faces,lim))
    stats['measurement_errors'] = errors
    stats['unmeasured_faces'] = failed
    stats['edge_indices'] = [i for i,v in enumerate(lengths) if v<lim['edge']]
    stats['face_indices'] = [i for i,values in enumerate(faces)
                             if min(face_ratios(*values,lim),default=1.)<1.]
    return stats


def check_repair(before,after,lim):
    if after['unmeasured']>before['unmeasured']:
        raise ValueError('Repair made additional faces unmeasurable')
    for name,key in (('min_edge','edge'),('min_area','area'),('min_width','width')):
        if lim[key] and before[name] is not None:
            if after[name] is None or after[name]<min(before[name],lim[key])*(1-1.e-6):
                raise ValueError('Repair worsened '+name)
    if lim['aspect'] and before['max_aspect'] is not None and after['max_aspect'] is not None:
        if after['max_aspect']>max(lim['aspect'],before['max_aspect'])*(1+1.e-6):
            raise ValueError('Repair worsened the aspect ratio')
    keys = ('short_edges','small_faces','narrow_faces','elongated_faces')
    if sum(after[k] for k in keys)>=sum(before[k] for k in keys):
        raise ValueError('Repair did not reduce geometry defects')


def finish(part,result,domain,create_copy,progress):
    from vp_abaqus.cleanup import clean
    report = result['report']
    reg = report['regularization']
    cfg = reg['settings']
    dim = result['dimension']
    lim = limits(cfg,dim,report['generated_measure'],len(result['cells']))
    reg['cad_limits'] = lim
    if progress:
        progress('geometry_check',detail='Measuring final CAD edges, areas, widths and aspect ratios')
    before = inspect_geometry(part,dim,lim,domain.scale)
    reg['cad_before_repair'] = before
    reg['cad_after'] = dict(before)
    reg['cad_repair'] = 'disabled' if not cfg['repair'] else 'copy_required'
    if cfg['repair'] and create_copy:
        reg['cad_repair'] = 'nothing_to_clean'
        if before['short_edges'] or before['small_faces']:
            if progress:
                progress('cleanup',detail='Repairing residual CAD defects with rollback')
            # On an uncut block, reserve only the unused part of the original
            # per-grain budget. On a crop, measure repair against the exact cut.
            used = 0. if hasattr(domain,'crop_info') else reg['max_measure_change_percent']
            budget = max(0.,cfg['volume']-used)/(100.+used)
            cleanup = clean(part,result,domain.scale,lim['edge'],lim['area'],
                            max_passes=cfg['passes'],max_attempts=min(64,8*cfg['passes']),
                            max_flatness=cfg['flatness'],reg_limits=lim,volume_limit=budget)
            reg['cad_repair'] = cleanup['status']
            if cleanup['accepted_operations']:
                reg['cad_after'] = inspect_geometry(part,dim,lim,domain.scale)
    reg['cad_after']['grains'] = len(result['cells'])
    metric = 'sphericity' if dim==3 else 'circularity'
    reg['cad_after']['mean_shape'] = sum(c[metric] for c in result['cells'])/len(result['cells'])
    report['minimum_edge_length'] = reg['cad_after']['min_edge']
