"""Versioned, finite JSON jobs shared by the CAE bridge and standalone worker."""
import json
import math
import os
import uuid
from core.tessellation import Domain

VERSION = 1
PARAMETERS = {'count', 'size', 'morphology', 'seed', 'characteristic', 'tolerance',
              'max_iterations', 'face_quality', 'regularization', 'coefficients', 'sphericity', 'shape_tolerance'}


def finite(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError('Non-finite JSON number')
    if isinstance(value, dict):
        for item in value.values(): finite(item)
    elif isinstance(value, (list, tuple)):
        for item in value: finite(item)


def request(domain, parameters):
    shape = {'dimension': domain.dimension}
    if domain.dimension == 2: shape['polygon'] = domain.polygon
    else: shape['bounds'] = [domain.lo, domain.hi]
    job = {'schema_version': VERSION, 'job_id': str(uuid.uuid4()),
           'domain': shape, 'parameters': parameters}
    validate_request(job)
    return job


def validate_request(job):
    finite(job)
    if job.get('schema_version') != VERSION: raise ValueError('Unsupported engine protocol version')
    if not isinstance(job.get('job_id'), str) or not job['job_id']: raise ValueError('Missing job identity')
    params = job.get('parameters')
    if not isinstance(params, dict) or set(params) - PARAMETERS: raise ValueError('Unknown generation parameters')
    count=params.get('count',20)
    if isinstance(count,bool) or not isinstance(count,int) or not 0<=count<=1000: raise ValueError('Count must be an integer from 0 to 1000')
    shape = job['domain']
    if shape.get('dimension') == 2: domain = Domain(polygon=shape['polygon'])
    elif shape.get('dimension') == 3: domain = Domain(bounds=shape['bounds'])
    else: raise ValueError('Invalid engine dimension')
    return domain, params


def write_json(path, value):
    finite(value)
    temporary = path + '.tmp'
    with open(temporary, 'w', encoding='utf-8') as stream:
        json.dump(value, stream, allow_nan=False, separators=(',', ':'))
    os.replace(temporary, path)


def read_json(path):
    with open(path, encoding='utf-8-sig') as stream: value = json.load(stream)
    finite(value)
    return value


def validate_response(job, response, domain):
    finite(response)
    if response.get('schema_version') != VERSION or response.get('job_id') != job['job_id']:
        raise ValueError('Engine response does not match this job / protocol')
    if response.get('status') != 'complete':
        raise ValueError('External engine failed: ' + str(response.get('error', 'missing error details')))
    result = response['result']
    if result['dimension'] != domain.dimension: raise ValueError('Engine returned the wrong dimension')
    cells = result['cells']; targets = result['targets']['measures']
    if not cells or len(cells) != len(targets): raise ValueError('Engine grain count mismatch')
    if any(t<=0 for t in targets) or abs(sum(targets)-domain.measure)>domain.measure*1e-8:
        raise ValueError('Engine targets do not fill the domain')
    if [c['id'] for c in cells] != list(range(1, len(cells)+1)): raise ValueError('Engine grain IDs are invalid')
    if job['parameters'].get('count', 20) and len(cells) != job['parameters'].get('count', 20):
        raise ValueError('Engine did not return the requested count')
    if not result['report'].get('valid'): raise ValueError('External tessellation failed geometric validation')
    # Independently check the transported coordinates; JSON never executes code.
    from core import geometry2d as g2, geometry3d as g3
    for cell in cells:
        geometry=[[tuple(v) for v in piece] for piece in cell['geometry']]
        cell['geometry']=geometry
        cell['seed']=tuple(cell['seed'])
        if any(len(v)!=domain.dimension or not domain.contains(v) for piece in geometry for v in piece):
            # Voro++ output on a box boundary can round a few ulps outwards.
            if domain.dimension!=3 or any(len(v)!=3 or any(v[k]<domain.lo[k]-domain.tol or v[k]>domain.hi[k]+domain.tol for k in range(3)) for piece in geometry for v in piece):
                raise ValueError('Engine vertices lie outside the generation domain')
        measured=g2.metrics(geometry,domain.tol) if domain.dimension==2 else g3.metrics(geometry)
        if abs(measured['measure']-cell['measure'])>domain.measure*1e-9:
            raise ValueError('Engine measures do not match its coordinates')
        cell.update(measured)
    from engine.native import NativeEngine
    checked = NativeEngine().validate(domain, cells, targets, result.get('circularities'))
    if not checked['valid']: raise ValueError('Returned geometry failed CAE-side validation: ' + str(checked))
    result['report']['transport_geometry_verified'] = True
    result['report']['transport_validation_seconds']=checked['validation_seconds']
    return result
