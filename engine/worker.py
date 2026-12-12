"""Standalone job entry point: python engine/worker.py --input job.json --output result.json."""
import argparse
import os
import sys
import time
import traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.protocol import read_json, write_json, validate_request, VERSION


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--backend', choices=('native', 'reference'), default='native')
    parser.add_argument('--progress',default='')
    args = parser.parse_args()
    job = {}; started = time.perf_counter()
    try:
        job = read_json(args.input)
        domain, parameters = validate_request(job)
        from core.generator import generate
        extra = {}
        if args.progress:
            from core.progress import Progress
            extra['progress']=Progress(args.progress)
        if args.backend == 'native':
            from engine.native import NativeEngine
            native = NativeEngine()
            extra.update({'calculator': native.compute, 'linear_solver': native.solve,'validator':native.validate,'sparse_solver':native.solve_graph})
        result = generate(domain, **dict(parameters, **extra))
        for cell in result['cells']: cell.pop('_candidate_neighbors',None)
        if not result['report']['valid']: raise ValueError('Generated tessellation failed validation')
        result['report']['engine'] = {'mode': 'external', 'backend': args.backend,
            'tessellation': ('Voro++ 0.4.6' if domain.dimension == 3 else 'C++ polygon clipping') if args.backend=='native' else 'Python reference',
            'pid': os.getpid(), 'python_version': sys.version.split()[0],
            'compute_seconds': time.perf_counter()-started}
        if args.backend=='native':result['report']['engine']['linear_solver']=native.solver_stats
        response = {'schema_version': VERSION, 'job_id': job['job_id'], 'status': 'complete', 'result': result}
        code = 0
    except Exception as error:
        traceback.print_exc()
        response = {'schema_version': VERSION, 'job_id': job.get('job_id'), 'status': 'failed',
                    'error': str(error)}
        code = 1
    write_json(args.output, response)
    return code


if __name__ == '__main__': sys.exit(main())
