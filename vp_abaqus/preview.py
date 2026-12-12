"""Read the same source geometry as run(), without creating model features."""
import os
from engine.protocol import request, write_json


def snapshot(model_name, part_name, mode, folder):
    from abaqus import mdb
    from vp_abaqus import adapter2d, adapter3d
    if not os.path.isdir(folder):
        return  # The dialog already changed source or closed.
    try:
        if model_name not in mdb.models or part_name not in mdb.models[model_name].parts:
            raise ValueError('Choose an existing model and Part.')
        part = mdb.models[model_name].parts[part_name]
        domain = (adapter2d if mode == '2D' else adapter3d).read_domain(part)
        data = request(domain, {})['domain']
        if hasattr(domain, 'crop_info'):
            data['surface'] = os.path.join(folder, 'source.step')
            part.writeStepFile(fileName=data['surface'])
    except Exception as error:
        data = {'error': str(error)}
    if os.path.isdir(folder):
        write_json(os.path.join(folder, 'domain.json'), data)
