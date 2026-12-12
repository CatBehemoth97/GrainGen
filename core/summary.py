"""Number-weighted statistics for the grains retained in the final structure."""
import math
import os
import subprocess


def summarize(result, name):
    cells = result['cells']
    shape = 'sphericity' if result['dimension'] == 3 else 'circularity'
    summary = {
        'part': name, 'grain_count': len(cells),
        'mean_equivalent_diameter': math.fsum(c['diameter'] for c in cells)/len(cells),
        'mean_'+shape: math.fsum(c[shape] for c in cells)/len(cells),
    }
    reg = result['report'].get('regularization')
    if reg:
        metrics = ('short_edges','min_edge','grains','mean_shape')
        if result['dimension']==3:
            metrics += ('small_faces','min_area','narrow_faces','min_width','elongated_faces','max_aspect','unmeasured')
        brief = {key:{k:reg[key][k] for k in metrics} for key in ('before','after','cad_after') if key in reg}
        brief.update(collapsed_edges=reg['collapsed_edges'],paired_collapses=reg['paired_collapses'],
                     max_measure_change_percent=reg['max_measure_change_percent'],
                     cropped='crop_diagnostics' in result['report'],
                     repair=reg.get('cad_repair'),
                     repair_change_percent=100*result['report'].get('cleanup',{}).get('maximum_grain_measure_change_relative',0))
        summary['regularization'] = brief
    quality = result['report'].get('face_quality')
    if quality:
        summary['remaining_small_entities'] = quality.get('remaining',quality['after'])
        summary['quality_limit'] = quality.get('final_limit',quality['limit'])
    return summary


def format_summary(summary):
    solid = 'mean_sphericity' in summary
    shape = 'sphericity' if solid else 'circularity'
    lines = [summary['part'], '',
             'Grains:  %d' % summary['grain_count'],
             'Mean equivalent diameter:  %.6g model units' % summary['mean_equivalent_diameter'],
             'Mean %s:  %.5f' % (shape,summary['mean_'+shape])]
    if 'regularization' in summary:
        reg = summary['regularization']
        rows = [('short_edges','Short edges'),('min_edge','Shortest edge')]
        if solid:
            rows.extend([('small_faces','Small faces'),('min_area','Smallest face area'),
                         ('narrow_faces','Narrow faces'),('min_width','Minimum width'),
                         ('elongated_faces','Elongated faces'),('max_aspect','Maximum aspect ratio')])
        rows.extend([('grains','Grains'),('mean_shape','Mean '+shape)])
        stages = [reg['before'],reg['after']]
        header = 'Regularization   |   Before  /  After'
        if 'cad_after' in reg:
            stages.append(reg['cad_after'])
            header += '  /  Final CAD'
        lines.extend(['',header])
        for key,label in rows:
            values = ['%.5g' % stage[key] if stage[key] is not None else 'n/a' for stage in stages]
            lines.append(label+'    '+'  /  '.join(values))
        lines.extend(['','Collapsed edges    %d    (paired operations    %d)' %
                      (reg['collapsed_edges'],reg['paired_collapses']),
                      'Max. grain %s change%s    %.4g%%' %
                      ('volume' if solid else 'area',' before crop' if reg['cropped'] else '',
                       reg['max_measure_change_percent'])])
        if reg['cropped']:
            lines.append('Before and After refer to the covering box. Final CAD includes cropping.')
        if reg['repair']:
            lines.append('CAD repair    '+reg['repair'].replace('_',' ')+
                         '    |    Max. grain change    %.4g%%' % reg['repair_change_percent'])
        unavailable = reg.get('cad_after',{}).get('unmeasured',0)
        if unavailable:
            lines.append('Width and aspect unavailable for %d CAD faces.' % unavailable)
    if 'quality_limit' in summary:
        lines.extend(['', 'Face Quality   |   %s below %.5g:  %d' % (
            'Face areas' if solid else 'Edge lengths',
            summary['quality_limit'],summary['remaining_small_entities'])])
    return '\n'.join(lines)


def show_window(message, python_path, title='Structure summary'):
    # A separate Windows dialog cannot block the CAE command-completion callbacks.
    from engine.controller import python_executable
    try:
        subprocess.Popen([python_executable(python_path), '-I', os.path.abspath(__file__), message, title],
                         creationflags=subprocess.CREATE_NO_WINDOW,
                         env={k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONHOME','PYTHONPATH')})
    except (OSError,ValueError) as error:
        print('GrainGen summary available in the message area: %s' % error)


if __name__ == '__main__':
    import ctypes
    import sys
    ctypes.windll.user32.MessageBoxW(None,sys.argv[1],'GrainGen - '+sys.argv[2],0x10040)
