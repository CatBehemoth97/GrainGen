import copy
import math
import unittest
from core.cropping import covering_domain,power_owner,finalize_statistics
from core.generator import generate


class CropTests(unittest.TestCase):
    def test_tight_cover_contains_bounds(self):
        d=covering_domain((0,1,0),(4,5,5),20*math.pi)
        self.assertTrue(all(d.lo[k]<x for k,x in enumerate((0,1,0))))
        self.assertTrue(all(d.hi[k]>x for k,x in enumerate((4,5,5))))
        self.assertLess(d.measure/80,1.002)

    def test_power_ownership(self):
        cells=[{'seed':(0,0,0),'weight':0},{'seed':(2,0,0),'weight':0.4}]
        self.assertEqual(power_owner((0.5,0,0),cells),0)
        self.assertEqual(power_owner((1,0,0),cells),1)

    def test_removed_and_fragmented_grain_statistics(self):
        d=covering_domain((0,0,0),(2,2,2),4)
        result=generate(d,3,max_iterations=0)
        originals=copy.deepcopy(result['cells'])
        finalize_statistics(result,d,[1,0,3],[6,0,12],[[0],[],[1,2]],[{2},set(),{0}],0.1)
        self.assertEqual([g['id'] for g in result['cells']],[1,3])
        self.assertEqual(result['report']['cropped_away_grain_ids'],[2])
        self.assertEqual(result['report']['split_grain_ids'],[3])
        self.assertAlmostEqual(sum(result['targets']['measures']),4)
        self.assertEqual(result['cells'][0]['neighbors'],[3])
        self.assertEqual(result['cells'][1]['native_cell_indices'],[1,2])
        self.assertEqual(result['cells'][0]['covering_geometry'],originals[0]['geometry'])
        self.assertEqual(result['cells'][0]['geometry'],[])

    def test_missing_volume_is_rejected(self):
        d=covering_domain((0,0,0),(2,2,2),4)
        result=generate(d,2,max_iterations=0)
        with self.assertRaises(ValueError): finalize_statistics(result,d,[1,1],[6,6],[[0],[1]],[{1},{0}],0.1)


if __name__=='__main__': unittest.main()
