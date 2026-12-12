"""Check the verified orphan mesh in an isolated, temporary Explicit model."""
import os
import shutil
import tempfile
import time
import uuid

from core.stable_increment import parse_status


def _read(path):
    with open(path, errors='replace') as stream:
        return stream.read()


def _data_check(model, part, section_names, folder):
    from abaqus import mdb
    from abaqusConstants import ON, OFF
    import assembly, job, step
    name = 'GGcheck_' + uuid.uuid4().hex[:12]
    previous = os.getcwd()
    try:
        temporary = mdb.Model(name=name)
        for key in sorted(section_names):
            section = model.sections[key]
            material = section.material
            if material not in temporary.materials:
                temporary.Material(name=material, objectToCopy=model.materials[material])
            temporary.Section(name=key, objectToCopy=section)
        copy = temporary.Part(name=part.name, objectToCopy=part)
        temporary.rootAssembly.Instance(name='Specimen', part=copy, dependent=ON)
        temporary.ExplicitDynamicsStep(name='Check', previous='Initial', timePeriod=1.)
        os.chdir(folder)
        task = mdb.Job(name=name, model=name, numCpus=1)
        task.submit(datacheckJob=True, consistencyChecking=OFF)
        task.waitForCompletion()
        # In noGUI the Job status can be None even after waitForCompletion.
        # Require a finished job in this run's unique directory.
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            log = _read(name+'.log') if os.path.isfile(name+'.log') else ''
            if 'JOB '+name+' COMPLETED' in log or (not log and str(task.status) == 'CHECK_COMPLETED'):
                return parse_status(_read(name+'.sta'))
            if 'exited with errors' in log.lower() or 'ABORTED' in log or str(task.status) in ('ABORTED','TERMINATED'):
                detail = ''
                if os.path.isfile(name+'.dat'):
                    detail = next((line.strip() for line in _read(name+'.dat').splitlines()
                                   if '***ERROR' in line), '')
                raise ValueError(detail or 'Data Check failed. Check element types, properties and license.')
            time.sleep(.2)
        raise ValueError('Data Check did not complete in time.')
    finally:
        os.chdir(previous)
        if name in mdb.jobs:
            del mdb.jobs[name]
        if name in mdb.models:
            del mdb.models[name]


def check(model, part, report, progress=None):
    folder = None
    try:
        missing = []
        if not report['solid_section_assignments_transferred']:
            missing.append('Assign solid sections to the source mesh.')
        if not report['cohesive_section']:
            missing.append('Choose a traction-separation section.')
        sections = {a.sectionName for a in part.sectionAssignments if not a.suppressed}
        for key in sorted(sections):
            material = model.sections[key].material
            if material not in model.materials:
                missing.append('Define material '+material+'.')
            elif getattr(model.materials[material], 'density', None) is None:
                missing.append('Define density for '+material+'.')
        if missing:
            return {'status': 'unavailable', 'reason': '\n'.join(dict.fromkeys(missing))}
        if progress:
            progress('stable_increment', detail='Checking solid and cohesive elements in the new Part')
        folder = tempfile.mkdtemp(prefix='GrainGen-check-')
        info = _data_check(model, part, sections, folder)
        for item in info['critical_elements']:
            item['type'] = str(part.elements.getFromLabel(item['label']).type)
        shutil.rmtree(folder, ignore_errors=True)
        return info
    except Exception as error:
        # A missing solver license or incompatible section must not undo insertion.
        return {'status': 'unavailable', 'reason': str(error), 'diagnostics': folder}
