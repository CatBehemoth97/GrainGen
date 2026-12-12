import copy
import csv
import math
import os
import random
import tempfile
import unittest
from core.distributions import sample
from core.generator import generate
from core.tessellation import Domain
from core.geometry3d import centroid,box_faces
from core.cropping import covering_domain,finalize_statistics
from core.export import export_result
from gui.structure_drawing import render
from vp_abaqus.cleanup import _guard
from core.regularization import small_edge_threshold,normal_spread_degrees


class SphericityTests(unittest.TestCase):
    def test_all_shape_distributions(self):
        specs=[{'type':'constant','value':0.8},{'type':'uniform','low':0.6,'high':0.9},
               {'type':'truncated_normal','mean':0.8,'std':0.1,'low':0.4,'high':1},
               {'type':'lognormal','mu':-0.3,'sigma':0.2,'low':0.2,'high':0.95},
               {'type':'beta','a':8,'b':2,'low':0.4,'high':0.95},
               {'type':'weibull','shape':4,'scale':0.85,'low':0.2,'high':1}]
        for spec in specs:
            a=sample(spec,100,random.Random(17),True)
            self.assertTrue(all(0<x<=1 for x in a))
            self.assertEqual(a,sample(spec,100,random.Random(17),True))
        with tempfile.TemporaryDirectory(dir=os.path.abspath('examples/output')) as folder:
            path=os.path.join(folder,'shape.csv')
            with open(path,'w',encoding='utf-8-sig') as f: f.write('sphericity\n0.65\n0.8\n0.9\n')
            values=sample({'type':'empirical','path':path},30,random.Random(42),True)
            self.assertTrue(set(values)<={0.65,0.8,0.9})

    def test_volume_centroid(self):
        self.assertEqual(centroid(box_faces(((0,0,0),(2,4,6)))),(1,2,3))

    def test_8_and_27_grain_fit_preserves_volume(self):
        for n in (8,27):
            r=generate(Domain(bounds=((0,0,0),(3,3,3))),n,sphericity={'type':'constant','value':0.85},max_iterations=3)
            report=r['report']; h=report['sphericity_rms_history']
            self.assertTrue(report['valid'],report)
            self.assertLess(h[-1],h[0])
            self.assertLessEqual(report['size_relative_rms'],0.02)
            self.assertTrue(all(b<=a for a,b in zip(report['objective_history'],report['objective_history'][1:])))
            self.assertEqual(r['sphericities'],[0.85]*n)

    def test_unattainable_target_reported(self):
        r=generate(Domain(bounds=((0,0,0),(1,1,1))),1,sphericity={'type':'constant','value':1},max_iterations=2)
        self.assertFalse(r['report']['sphericity_fit_converged'])
        self.assertGreater(r['report']['sphericity_rms'],0.1)

    def test_crop_keeps_targets_and_covering_shape(self):
        d=covering_domain((0,0,0),(2,2,2),4)
        r=generate(d,3,sphericity={'type':'uniform','low':0.6,'high':0.9},max_iterations=1)
        before=copy.deepcopy(r)
        finalize_statistics(r,d,[1,0,3],[6,0,12],[[0],[],[1,2]],[{2},set(),{0}],0.1)
        self.assertEqual(r['sphericities'],[before['sphericities'][0],before['sphericities'][2]])
        self.assertEqual(r['cells'][1]['covering_sphericity'],before['cells'][2]['sphericity'])
        self.assertNotEqual(r['report']['sphericity_rms'],r['report']['covering_sphericity_rms'])
        with tempfile.TemporaryDirectory(dir=os.path.abspath('examples/output')) as folder:
            prefix=os.path.join(folder,'grains'); export_result(prefix,r)
            with open(prefix+'.csv',encoding='utf-8-sig') as f: rows=list(csv.DictReader(f))
            self.assertEqual(float(rows[1]['target_sphericity']),before['sphericities'][2])
            self.assertEqual(float(rows[1]['actual_sphericity']),r['cells'][1]['sphericity'])

    def test_drawing_changes_with_sphericity(self):
        size={'type':'constant','value':1}
        a,_=render(size,{'type':'constant','value':0.55},count=8,dimension=3,width=120,height=100)
        b,_=render(size,{'type':'constant','value':0.85},count=8,dimension=3,width=120,height=100)
        self.assertNotEqual(a,b)

    def test_cleanup_guards_grain_loss_and_volume_changes(self):
        before={'region_count':2,'groups':[[0],[1]],'measures':[1,1],'total':2,'bounds':{'low':(0,0,0),'high':(1,1,2)}}
        after=copy.deepcopy(before); after['region_count']=1
        with self.assertRaises(ValueError): _guard(before,after,3)
        after=copy.deepcopy(before); after['total']=2.01
        with self.assertRaises(ValueError): _guard(before,after,3)
        after=copy.deepcopy(before); after['measures']=[0.9,1.1]
        with self.assertRaises(ValueError): _guard(before,after,3)

    def test_grain_relative_cleanup_criteria(self):
        self.assertAlmostEqual(small_edge_threshold(3,8,8,1),0.25)
        self.assertAlmostEqual(small_edge_threshold(2,8,8,1),0.125)
        self.assertAlmostEqual(small_edge_threshold(3,64,8,0.25),0.125)
        self.assertEqual(normal_spread_degrees([(0,0,1),(0,0,2)]),0)
        self.assertAlmostEqual(normal_spread_degrees([(1,0,0),(0,1,0)]),90)


if __name__=='__main__': unittest.main()
