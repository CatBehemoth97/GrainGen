from __future__ import division
import csv
import json
import sys


def export_result(prefix,result):
    """CSV uses UTF-8 BOM under Python 3 for Excel; JSON retains all geometry."""
    kwargs={'mode':'w','newline':'','encoding':'utf-8-sig'} if sys.version_info[0]>=3 else {'mode':'wb'}
    columns=['grain_id','seed_x','seed_y','seed_z','requested_diameter','target_diameter','actual_diameter','target_measure','actual_measure','target_circularity','actual_circularity','target_sphericity','covering_sphericity','actual_sphericity','perimeter','surface','neighbor_count']
    with open(prefix+'.csv',**kwargs) as f:
        writer=csv.writer(f); writer.writerow(columns)
        for i,c in enumerate(result['cells']):
            seed=list(c['seed'])+[None]*(3-len(c['seed']))
            writer.writerow([c['id']]+seed+[result['targets']['raw_diameters'][i],result['targets']['diameters'][i],c['diameter'],result['targets']['measures'][i],c['measure'],result['circularities'][i] if result['circularities'] else None,c.get('circularity'),c.get('target_sphericity'),c.get('covering_sphericity'),c.get('sphericity'),c.get('perimeter'),c.get('surface'),len(c['neighbors'])])
    with open(prefix+'.json','w') as f: json.dump(result,f,indent=2,allow_nan=False)
    with open(prefix+'.log','w') as f: json.dump(result['report'],f,indent=2,allow_nan=False)


def export_obj(path,cells):
    offset=1
    with open(path,'w') as f:
        for c in cells:
            f.write('o grain_%d\n'%c['id'])
            for face in c['geometry']:
                for v in face: f.write('v %.12g %.12g %.12g\n'%tuple(v))
                f.write('f '+' '.join(str(offset+i) for i in range(len(face)))+'\n'); offset+=len(face)


def export_svg(path,domain,cells):
    width,height=domain.hi[0]-domain.lo[0],domain.hi[1]-domain.lo[1]
    with open(path,'w') as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="%g %g %g %g">\n'%(domain.lo[0],domain.lo[1],width,height))
        for c in cells:
            color='hsl(%d,55%%,75%%)'%((c['id']*137)%360)
            for p in c['geometry']:
                f.write('<polygon points="%s" fill="%s"/>\n'%(' '.join('%g,%g'%v for v in p),color))
            for a,b in c['edges']: f.write('<path d="M%g %g L%g %g" fill="none" stroke="#222" stroke-width="%g"/>\n'%(a+b+(domain.scale*0.001,)))
        f.write('</svg>')
