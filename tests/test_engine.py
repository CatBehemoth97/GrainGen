import math
import random
import unittest
from core.tessellation import Domain,compute,interfaces
from core.generator import generate
from core.validation import validate
from core.distributions import sample,targets
from core.geometry2d import area


class EngineTests(unittest.TestCase):
    def assert_partition(self,d,cells):
        report=validate(d,cells)
        self.assertTrue(report['valid'],report)
        self.assertAlmostEqual(sum(c['measure'] for c in cells)/d.measure,1,places=7)
        self.assertTrue(all(c['measure']>0 for c in cells))
        for c in cells:
            self.assertGreater(c.get('circularity',c.get('sphericity')),0)
            self.assertLessEqual(c.get('circularity',c.get('sphericity')),1+1e-8)

    def test_rectangle_20(self):
        d=Domain(polygon=[(0,0),(10,0),(10,5),(0,5)])
        r=generate(d,20,max_iterations=0)
        self.assert_partition(d,r['cells'])
        self.assertLess(r['report']['size_relative_rms'],0.02)

    def test_rectangle_100(self):
        d=Domain(polygon=[(0,0),(10,0),(10,10),(0,10)])
        r=generate(d,100,max_iterations=0)
        self.assert_partition(d,r['cells'])
        self.assertLess(r['report']['size_relative_rms'],0.02)

    def test_convex(self):
        d=Domain(polygon=[(0,0),(4,0),(5,3),(2,5),(-1,2)])
        r=generate(d,12,max_iterations=0)
        self.assert_partition(d,r['cells'])

    def test_concave(self):
        d=Domain(polygon=[(0,0),(4,0),(4,1),(1,1),(1,4),(0,4)])
        r=generate(d,10,max_iterations=0)
        self.assert_partition(d,r['cells'])

    def test_lognormal(self):
        d=Domain(polygon=[(0,0),(10,0),(10,6),(0,6)])
        r=generate(d,20,{'type':'lognormal','mu':0,'sigma':0.35},max_iterations=0)
        self.assert_partition(d,r['cells'])
        self.assertAlmostEqual(sum(r['targets']['measures']),d.measure)
        self.assertLess(r['report']['size_relative_rms'],0.02)

    def test_morphology(self):
        d=Domain(polygon=[(0,0),(10,0),(10,10),(0,10)])
        r=generate(d,20,morphology={'type':'constant','value':0.85},max_iterations=4)
        h=r['report']['objective_history']
        self.assertGreater(len(h),1)
        self.assertLess(h[-1],h[0])
        self.assertTrue(all(b<=a for a,b in zip(h,h[1:])))
        self.assert_partition(d,r['cells'])

    def test_deterministic(self):
        d=Domain(polygon=[(0,0),(2,0),(2,2),(0,2)])
        self.assertEqual(generate(d,8,seed=6,max_iterations=0),generate(d,8,seed=6,max_iterations=0))

    def test_block_8(self):
        d=Domain(bounds=((0,0,0),(2,2,2)))
        r=generate(d,8,max_iterations=0)
        self.assert_partition(d,r['cells'])
        self.assertLess(r['report']['size_relative_rms'],0.02)

    def test_block_27(self):
        d=Domain(bounds=((0,0,0),(3,3,3)))
        r=generate(d,27,max_iterations=0)
        self.assert_partition(d,r['cells'])
        self.assertLess(r['report']['size_relative_rms'],0.02)

    def test_duplicate_sites(self):
        d=Domain(polygon=[(0,0),(1,0),(1,1),(0,1)])
        with self.assertRaises(ValueError): compute(d,[(0.5,0.5),(0.5,0.5)])

    def test_boundary_sites(self):
        d=Domain(polygon=[(0,0),(1,0),(1,1),(0,1)])
        self.assert_partition(d,compute(d,[(1e-8,0.5),(1-1e-8,0.5)]))

    def test_empty_cell_report(self):
        d=Domain(bounds=((0,0,0),(1,1,1)))
        cells=compute(d,[(0.25,0.5,0.5),(0.75,0.5,0.5)],[10,0])
        self.assertFalse(validate(d,cells)['valid'])
        self.assertEqual(validate(d,cells)['degenerate_cells'],1)

    def test_analytic_weighted_bisector(self):
        d=Domain(polygon=[(0,0),(1,0),(1,1),(0,1)])
        cells=compute(d,[(0.25,0.5),(0.75,0.5)],[0.1,0])
        self.assertAlmostEqual(cells[0]['measure'],0.6)
        self.assert_partition(d,cells)

    def test_invalid_polygon(self):
        with self.assertRaises(ValueError): Domain(polygon=[(0,0),(1,1),(0,1),(1,0)])

    def test_distributions(self):
        for spec in ({'type':'constant','value':1},{'type':'uniform','low':0.5,'high':1.5},{'type':'truncated_normal','mean':1,'std':0.2,'low':0.1,'high':2},{'type':'lognormal','mu':0,'sigma':0.2}):
            t=targets(spec,20,100,2,random.Random(42))
            self.assertAlmostEqual(sum(t['measures']),100)
        for spec in ({'type':'constant','value':0.8},{'type':'uniform','low':0.5,'high':0.9},{'type':'truncated_normal','mean':0.8,'std':0.1,'low':0.4,'high':1},{'type':'beta','a':3,'b':2}):
            self.assertTrue(all(0<x<=1 for x in sample(spec,30,random.Random(42),True)))

    def test_automatic_count(self):
        t=targets({'type':'constant','value':1},0,math.pi*5,2,random.Random(0))
        self.assertEqual(len(t['measures']),20)


if __name__=='__main__': unittest.main()
