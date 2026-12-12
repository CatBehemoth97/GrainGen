"""Regression coverage for power-vertex merges and CAD rollback checks."""
import math
import unittest

from core.edge_collapse import merge_vertex, _joined
from core.generator import generate
from core.grain_quality import Geometry, settings, limits, dimensions, counts
from core.summary import summarize, format_summary
from core.tessellation import Domain, compute
from core.validation import validate
from engine.native import NativeEngine
from vp_abaqus.regularization import check_repair


class RegularizationTests(unittest.TestCase):
    def setUp(self):
        self.square = Domain(polygon=[(0,0),(2,0),(2,2),(0,2)])

    def test_units_and_dimension(self):
        self.assertEqual(limits(settings({},3),3,64.,8),
                         dict(edge=.2, area=.04, width=.1, aspect=10.))
        self.assertEqual(limits(settings({},2),2,16.,4),
                         dict(edge=.2, area=0., width=0., aspect=0.))
        absolute = dict(mode='Absolute', edge=.1, area=.012, width=.3)
        self.assertEqual(limits(settings(absolute,3),3,64.,8),
                         dict(edge=.1, area=.012, width=.3, aspect=10.))

    def test_invalid_controls(self):
        for cfg in [None,dict(edge=-1),dict(width=float('nan')),dict(volume=101),
                    dict(width=True),dict(passes=1.5),dict(passes=11),dict(aspect=.9),dict(repair=1),
                    dict(mode='abc'),dict(area=math.inf),dict(unknown=0)]:
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):
                settings(cfg,3)
        with self.assertRaises(ValueError):
            settings(dict(edge=0),2)

    def test_slender_face_passes_area_but_fails_width_and_aspect(self):
        metrics = dimensions([(0,0,0),(4,0,0),(4,.1,0),(0,.1,0)])
        self.assertEqual(metrics,(.4,.1,40.))
        self.assertEqual(counts([1.],[metrics],dict(edge=.1,area=.2,width=.25,aspect=10.)),
            dict(short_edges=0,small_faces=0,narrow_faces=1,elongated_faces=1))

    def check_junction(self,sites,n):
        domain = self.square
        cells = compute(domain,sites)
        lim = limits(settings({},2),2,domain.measure,len(sites))
        graph = Geometry(domain,cells,lim)
        keys = list(dict.fromkeys(k for _,a,b in graph.short for k in (a,b)))
        self.assertEqual(len(keys),n+1)
        p,delta = merge_vertex(domain,cells,graph,keys)
        merged = compute(domain,sites,[delta[i] for i in range(len(sites))])
        self.assertTrue(_joined(merged,p,delta,domain.tol*5))
        self.assertTrue(validate(domain,merged,[c['measure'] for c in cells])['valid'])
        self.assertEqual(len(Geometry(domain,merged,lim).vertices),len(graph.vertices)-n)
        self.assertTrue(all(c['weight']==0 for c in cells))

    def test_single_collapse(self):
        self.check_junction([(.5,.5),(1.5,.5),(1.5,1.505),(.5,1.5)],1)

    def test_paired_collapse(self):
        self.check_junction([(1+.65*r*math.cos(2*math.pi*i/5),1+.65*r*math.sin(2*math.pi*i/5))
                             for i,r in enumerate([1,1.003,1.002,1.004,1.001])],2)

    def test_zero_displacement_budget(self):
        with self.assertRaises(ValueError):
            generate(self.square,8,regularization={},face_quality=1.)
        plain = generate(self.square,8)
        reg = generate(self.square,8,regularization=dict(volume=0,edge=80))
        self.assertEqual(plain['cells'],reg['cells'])
        self.assertNotIn('regularization',plain['report'])
        info = reg['report']['regularization']
        self.assertEqual(info['before'],info['after'])
        self.assertEqual(info['attempts'],0)

    def test_external_cube(self):
        engine = NativeEngine()
        cube = Domain(bounds=((0,0,0),(10,10,10)))
        result = generate(cube,20,seed=42,sphericity=dict(type='constant',value=.8),
                          regularization={},calculator=engine.compute,validator=engine.validate,
                          linear_solver=engine.solve,sparse_solver=engine.solve_graph)
        self.assertTrue(result['report']['valid'])
        info = result['report']['regularization']
        self.assertEqual(info['after']['grains'],20)
        self.assertAlmostEqual(sum(c['measure'] for c in result['cells']),1000.)
        self.assertLessEqual(info['max_measure_change_percent'],2.)
        self.assertGreater(info['after']['min_edge'],info['before']['min_edge'])
        self.assertLess(info['after']['short_edges'],info['before']['short_edges'])
        self.assertGreater(info['collapsed_edges'],0)
        for op in info['operations']:
            self.assertTrue(_joined(result['cells'],op['vertex'],[i-1 for i in op['grains']],cube.tol*5))
        self.assertIn('Collapsed edges',format_summary(summarize(result,'Test')))

    def test_repair_guard_rejects_new_sliver(self):
        lim = limits(settings({},3),3,64.,8)
        before = dict(min_area=.01,min_edge=.1,min_width=.05,max_aspect=14.,
                      short_edges=2,small_faces=1,narrow_faces=1,elongated_faces=1,unmeasured=0)
        better = dict(before,short_edges=1)
        check_repair(before,better,lim)
        for delta in [dict(min_width=.01),dict(min_edge=.001),dict(max_aspect=18.),
                      dict(unmeasured=1),dict(short_edges=2)]:
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                check_repair(before,dict(better,**delta),lim)


if __name__ == '__main__':
    unittest.main()
