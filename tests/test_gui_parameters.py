# -*- coding: utf-8 -*-
import math
import random
import struct
import unittest
from core.distributions import sample,targets
from core.generator import generate
from core.tessellation import Domain
from gui.distribution_config import build_spec,field_schema,SIZE_CHOICES,MORPH_CHOICES
from gui.structure_drawing import render


class DistributionAndDrawingTests(unittest.TestCase):
    def test_weibull_matches_inverse_cdf(self):
        spec={'type':'weibull','scale':1.7,'shape':2.4}
        rng=random.Random(93); expected=[]
        for _ in range(40): expected.append(1.7*(-math.log(1-rng.random()))**(1/2.4))
        self.assertEqual(sample(spec,40,random.Random(93)),expected)

    def test_weibull_circularity_conditional_cdf(self):
        spec={'type':'weibull','scale':0.85,'shape':3,'low':0.2,'high':0.95}
        values=sample(spec,300,random.Random(19),True)
        rng=random.Random(19)
        f=lambda x:1-math.exp(-(x/0.85)**3)
        for value in values:
            self.assertGreaterEqual(value,0.2); self.assertLessEqual(value,0.95)
            self.assertAlmostEqual((f(value)-f(0.2))/(f(0.95)-f(0.2)),rng.random(),places=12)

    def test_weibull_invalid_parameters(self):
        for spec in ({'scale':0},{'shape':-1},{'shape':float('nan')},{'scale':float('inf')}):
            spec['type']='weibull'
            with self.assertRaises(ValueError): sample(spec,3,random.Random(0))
        with self.assertRaises(ValueError): sample({'type':'weibull','low':0.5,'high':1.1},3,random.Random(0),True)

    def test_weibull_geometry_and_normalization(self):
        d=Domain(polygon=[(0,0),(8,0),(8,5),(0,5)])
        r=generate(d,20,{'type':'weibull','shape':3,'scale':1.5},morphology={'type':'weibull','shape':5,'scale':0.85,'low':0.4,'high':0.95},max_iterations=2)
        self.assertTrue(r['report']['valid'],r['report'])
        self.assertLess(r['report']['size_relative_rms'],0.03)
        self.assertAlmostEqual(sum(r['targets']['measures']),40)

    def test_gui_schemas_feed_engine(self):
        for morph,choices in ((False,SIZE_CHOICES),(True,MORPH_CHOICES)):
            for kind,label in choices:
                if kind=='empirical': continue
                spec=build_spec(kind,{key:str(default) for key,title,default in field_schema(kind,morph)},morph)
                values=sample(spec,30,random.Random(0),morph)
                self.assertTrue(all(x>0 and (not morph or x<=1) for x in values))

    def test_gui_validation(self):
        for kind,values,morph in [('constant',{'value':'NaN'},False),('uniform',{'low':2,'high':1},False),('weibull',{'shape':'0'},False),('uniform',{'low':0.4,'high':1.5},True)]:
            with self.assertRaises(ValueError): build_spec(kind,values,morph)
        spec=build_spec('empirical',{'path':'example.csv','column':2},False,False)
        self.assertEqual(spec['column'],1)

    def test_grain_preview_and_final_statistics(self):
        from core.summary import summarize
        from engine.native import NativeEngine
        from core.face_quality import quality_limit
        engine = NativeEngine()
        for domain in (Domain(polygon=[(0,0),(10,0),(10,10),(0,10)]),
                       Domain(bounds=((0,0,0),(10,10,10)))):
            dim = domain.dimension
            _,info = render({'type':'constant','value':1},None,count=100,dimension=dim,width=160,height=140)
            self.assertGreaterEqual(info['count'],100)
            result = generate(domain,count=100,face_quality=1.0,calculator=engine.compute,
                              validator=engine.validate,sparse_solver=engine.solve_graph)
            quality = result['report']['face_quality']
            self.assertLessEqual(quality['after'],quality['before'])
            self.assertTrue(result['report']['valid'])
            self.assertEqual(quality['limit'],quality_limit(dim,domain.measure,100,1.0))
            summary = summarize(result,'Test')
            self.assertEqual(summary['grain_count'],100)
            self.assertAlmostEqual(summary['mean_equivalent_diameter'],
                                   sum(c['diameter'] for c in result['cells'])/100)
            shape = 'sphericity' if dim == 3 else 'circularity'
            self.assertAlmostEqual(summary['mean_'+shape],sum(c[shape] for c in result['cells'])/100)

    def test_real_part_automatic_count_and_full_fit(self):
        shape={'polygon': [(-4,1),(3,1),(3,3),(1,3),(1,5),(-4,5)]}
        size={'type':'constant','value':2}
        morph={'type':'constant','value':.65}
        domain=Domain(polygon=shape['polygon'])
        expected=generate(domain,0,size,morph,seed=77,tolerance=.012,max_iterations=6,
                          shape_tolerance=.03,face_quality=.75)
        png,info=render(size,morph,shape=shape,count=0,seed=77,iterations=6,
                        tolerance=.012,shape_tolerance=.03,face_quality=.75,
                        engine_mode='Built-in',width=160,height=120)
        self.assertEqual(info['count'],len(expected['cells']))
        self.assertEqual(info['size_error'],expected['report']['size_relative_rms'])
        changed,_=render(size,morph,shape=shape,count=0,seed=78,iterations=6,
                         tolerance=.012,shape_tolerance=.03,face_quality=.75,
                         engine_mode='Built-in',width=160,height=120)
        self.assertNotEqual(png,changed)

    def test_surface_owner_matches_crop(self):
        from gui.surface_preview import owner_lookup
        from core.cropping import power_owner
        domain=Domain(bounds=((-3,-2,4),(1,6,12)))
        cells=generate(domain,10,size={'type':'weibull','shape':3,'scale':1})['cells']
        lookup=owner_lookup(domain,cells)
        for p in domain.seeds(250,random.Random(42)):
            self.assertEqual(lookup(*p),cells[power_owner(p,cells)]['id'])

    def test_dynamic_drawing_is_deterministic_and_changes(self):
        a,info=render({'type':'constant','value':1},{'type':'constant','value':0.85},seed=42,count=12,width=160,height=120)
        same,_=render({'type':'constant','value':1},{'type':'constant','value':0.85},seed=42,count=12,width=160,height=120)
        size_changed,_=render({'type':'weibull','shape':2,'scale':1},{'type':'constant','value':0.85},seed=42,count=12,width=160,height=120)
        shape_changed,_=render({'type':'constant','value':1},{'type':'constant','value':0.5},seed=42,count=12,width=160,height=120)
        self.assertEqual(a,same)
        self.assertNotEqual(a,size_changed); self.assertNotEqual(a,shape_changed)
        self.assertEqual(a[:8],b'\x89PNG\r\n\x1a\n')
        self.assertEqual(struct.unpack('!II',a[16:24]),(160,120))
        self.assertEqual(info['count'],12)

    def test_3d_drawing_changes_with_volume_distribution(self):
        a,info=render({'type':'constant','value':1},None,count=8,width=160,height=140,dimension=3)
        same,_=render({'type':'constant','value':1},None,count=8,width=160,height=140,dimension=3)
        b,other=render({'type':'weibull','shape':3,'scale':1},None,count=8,width=160,height=140,dimension=3)
        self.assertEqual(a,same); self.assertNotEqual(a,b)
        self.assertGreater(info['mean_sphericity'],0)
        self.assertLessEqual(info['mean_sphericity'],1)
        self.assertEqual(info['dimension'],3)


if __name__=='__main__': unittest.main()
