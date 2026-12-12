"""Launch an isolated worker; import no numerical packages in Abaqus."""
import os
import subprocess
import sys
import tempfile
import time
from engine.protocol import request, write_json, read_json, validate_response

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def python_executable(override=''):
    configured = os.environ.get('VORONOI_ENGINE_PYTHON', '')
    config_path = os.path.join(ROOT, 'engine', 'runtime.json')
    if not override and not configured and os.path.isfile(config_path):
        configured = read_json(config_path).get('python', '')
    candidates = [override] if override else [configured,
        os.path.join(os.path.expanduser('~'), 'AppData', 'Local', 'Programs', 'Python', 'Python312', 'python.exe')]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate): return os.path.abspath(candidate)
    raise ValueError('External Python not found. Set Engine Python in Fitting, or VORONOI_ENGINE_PYTHON.')


def generate_external(domain, parameters, python_path='', timeout=3600, backend='native', jobs_root=None,progress=None):
    executable = python_executable(python_path)
    if not timeout > 0: raise ValueError('Engine timeout must be positive')
    job = request(domain, parameters)
    folder = tempfile.mkdtemp(prefix='voronoi_job_', dir=jobs_root)
    incoming = os.path.join(folder, 'input.json'); outgoing = os.path.join(folder, 'output.json')
    logfile = os.path.join(folder, 'worker.log')
    write_json(incoming, job)
    command = [executable, '-I', os.path.join(ROOT, 'engine', 'worker.py'),
               '--input', incoming, '--output', outgoing, '--backend', backend]
    if progress:command.extend(['--progress',progress.path])
    # Abaqus sets its own Python environment. It must not leak into another Python.
    environment = {key: value for key, value in os.environ.items()
                   if key.upper() not in ('PYTHONHOME', 'PYTHONPATH', 'PYTHONSTARTUP')}
    started = time.perf_counter()
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        with open(logfile, 'w', encoding='utf-8') as log:
            completed = subprocess.run(command, cwd=ROOT, env=environment,
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                timeout=timeout, creationflags=flags, check=False)
        if completed.returncode:
            detail = read_json(outgoing).get('error') if os.path.isfile(outgoing) else 'worker exited with code %s' % completed.returncode
            raise ValueError(str(detail))
        if progress:progress('transport_validation',detail='Independent full verification in C++')
        result = validate_response(job, read_json(outgoing), domain)
    except subprocess.TimeoutExpired:
        raise RuntimeError('External calculation exceeded %.0f seconds. Job and log: %s' % (timeout, folder))
    except Exception as error:
        raise RuntimeError('External engine: %s. Job and log: %s' % (error, folder))
    engine = result['report']['engine']
    engine.update({'job_id': job['job_id'], 'job_directory': folder, 'python': executable,
                   'bridge_seconds': time.perf_counter()-started, 'parent_pid': os.getpid()})
    return result
