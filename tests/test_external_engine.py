import copy
import os
import random
import sys
import tempfile
import unittest
from core.generator import generate
from core.tessellation import Domain, compute
from core.validation import validate
from engine.controller import generate_external
from engine.native import NativeEngine
from engine.protocol import request, validate_request, validate_response


class ExternalEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.native = NativeEngine()

    def test_geometry_agrees_with_reference(self):
        for domain in [Domain(polygon=[(0,0),(4,0),(4,3),(0,3)]),
                       Domain(polygon=[(0,0),(4,0),(4,1),(1,1),(1,3),(0,3)]),
                       Domain(bounds=((0,0,0),(3,4,5))),
                       Domain(bounds=((-10,20,-30),(-7,24,-25)))]:
            rng = random.Random(22); sites = domain.seeds(15,rng)
            weights = [rng.uniform(-0.5,0.5) for _ in sites]
            expected=compute(domain,sites,weights); actual=self.native.compute(domain,sites,weights)
            for a,b in zip(actual,expected): self.assertAlmostEqual(a['measure'],b['measure'],places=8)
            checked=validate(domain,actual); baseline=validate(domain,expected)
            self.assertEqual(checked['degenerate_cells'],baseline['degenerate_cells'])
            self.assertLess(checked['conservation_relative_error'],1e-10)
            self.assertEqual(checked['power_inequality_violations'],0)
            self.assertEqual(checked['shared_interface_errors'],0)

    def test_weight_shift_and_empty_cells(self):
        d=Domain(bounds=((0,0,0),(3,3,3))); sites=[(1,1,1),(2,2,2),(2,1,2)]
        for w in ([-100,100,0],[-10,-11,-12]):
            a=self.native.compute(d,sites,w); b=compute(d,sites,w)
            for x,y in zip(a,b): self.assertAlmostEqual(x['measure'],y['measure'],places=8)

    def test_boundary_sites_and_symmetric_topology(self):
        d=Domain(bounds=((0,0,0),(3,3,3)))
        for sites in [[(0,0,0),(3,3,3),(3,0,3),(0,3,0)],
                      [(x,y,z) for x in (.5,1.5,2.5) for y in (.5,1.5,2.5) for z in (.5,1.5,2.5)]]:
            a=self.native.compute(d,sites);b=compute(d,sites)
            self.assertTrue(validate(d,a)['valid'])
            for x,y in zip(a,b): self.assertAlmostEqual(x['measure'],y['measure'],places=8)

    def test_native_validation_matches_reference_and_detects_corruption(self):
        for d in (Domain(polygon=[(0,0),(4,0),(4,1),(1,1),(1,3),(0,3)]),Domain(bounds=((0,0,0),(3,3,3)))):
            r=generate(d,12,max_iterations=0);cells=r['cells']
            a=validate(d,copy.deepcopy(cells));b=self.native.validate(d,copy.deepcopy(cells))
            for key in ('valid','power_inequality_violations','shared_interface_errors','actual_grain_count'):
                self.assertEqual(a[key],b[key],(key,a,b))
            bad=copy.deepcopy(cells)
            point=list(bad[0]['geometry'][0][0]);point[0]+=d.scale
            bad[0]['geometry'][0][0]=tuple(point)
            a=validate(d,copy.deepcopy(bad));b=self.native.validate(d,copy.deepcopy(bad))
            self.assertFalse(b['valid']);self.assertEqual(a['power_inequality_violations'],b['power_inequality_violations'])
            self.assertEqual(a['shared_interface_errors'],b['shared_interface_errors'])

    def test_empirical_unicode_paths_and_automatic_count(self):
        d=Domain(polygon=[(0,0),(4,0),(4,3),(0,3)])
        with tempfile.TemporaryDirectory(dir=os.path.abspath('examples/output')) as folder:
            path=os.path.join(folder,'размеры зёрен.csv')
            with open(path,'w',encoding='utf-8-sig') as stream: stream.write('diameter\n1.1\n1.3\n1.5\n')
            params={'count':0,'size':{'type':'empirical','path':path},'max_iterations':0}
            a=generate(d,**params)
            b=generate_external(d,params,sys.executable,jobs_root=folder)
            self.assertEqual(a['targets'],b['targets'])
            self.assertEqual(len(a['cells']),len(b['cells']))

    def test_morphology_and_volume_fitting(self):
        for dimension in (2,3):
            d=Domain(polygon=[(0,0),(4,0),(4,3),(0,3)]) if dimension==2 else Domain(bounds=((0,0,0),(3,3,3)))
            args={'count':12,'seed':42,'max_iterations':2,'size':{'type':'lognormal','mu':0,'sigma':0.25}}
            args['morphology' if dimension==2 else 'sphericity']={'type':'constant','value':0.82}
            a=generate(d,**args); b=generate(d,calculator=self.native.compute,linear_solver=self.native.solve,**args)
            self.assertTrue(b['report']['valid'])
            self.assertLessEqual(b['report']['size_relative_rms'],0.02)
            self.assertEqual(a['targets'],b['targets'])
            for x,y in zip(a['cells'],b['cells']): self.assertAlmostEqual(x['measure'],y['measure'],places=7)

    def test_external_job_roundtrip_and_identity(self):
        d=Domain(bounds=((0,0,0),(3,3,3)))
        with tempfile.TemporaryDirectory(dir=os.path.abspath('examples/output')) as folder:
            a=generate_external(d,{'count':8,'sphericity':{'type':'constant','value':0.85},'max_iterations':1},
                python_path=sys.executable,jobs_root=folder)
            self.assertTrue(a['report']['transport_geometry_verified'])
            self.assertNotEqual(a['report']['engine']['pid'],os.getpid())
            self.assertEqual(a['report']['engine']['backend'],'native')
            self.assertTrue(os.path.isfile(os.path.join(a['report']['engine']['job_directory'],'input.json')))

    def test_protocol_rejects_bad_or_unrelated_result(self):
        d=Domain(bounds=((0,0,0),(1,1,1))); job=request(d,{'count':1})
        malformed=copy.deepcopy(job); malformed['parameters']['tolerance']=float('nan')
        with self.assertRaises(ValueError): validate_request(malformed)
        malformed=copy.deepcopy(job); malformed['parameters']['script']='x'
        with self.assertRaises(ValueError): validate_request(malformed)
        result=generate(d,1,max_iterations=0)
        response={'schema_version':1,'job_id':'other','status':'complete','result':result}
        with self.assertRaises(ValueError): validate_response(job,response,d)
        response['job_id']=job['job_id']; response['result']['cells'][0]['geometry'][0][0]=(9,9,9)
        with self.assertRaises(ValueError): validate_response(job,response,d)

    def test_failure_and_timeout_leave_diagnostics(self):
        d=Domain(bounds=((0,0,0),(1,1,1)))
        with tempfile.TemporaryDirectory(dir=os.path.abspath('examples/output')) as folder:
            with self.assertRaisesRegex(RuntimeError,'Job and log:'):
                generate_external(d,{'count':1,'size':{'type':'constant','value':-1}},sys.executable,jobs_root=folder)
            with self.assertRaisesRegex(RuntimeError,'exceeded'):
                generate_external(d,{'count':27},sys.executable,timeout=0.001,jobs_root=folder)


if __name__=='__main__': unittest.main()
