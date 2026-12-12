import os
import tempfile
import unittest
from core.generator import generate
from core.tessellation import Domain
from engine.cad import write_step


class ExternalCadTests(unittest.TestCase):
    def test_shared_solid_step_roundtrip(self):
        d=Domain(bounds=((-2,3,-1),(1,6,2)));r=generate(d,8,max_iterations=0)
        with tempfile.TemporaryDirectory(dir=os.path.abspath('examples/output')) as folder:
            path=os.path.join(folder,'grains.step');report=write_step(r['cells'],d.tol*5,path)
            from OCP.STEPControl import STEPControl_Reader
            from OCP.TopAbs import TopAbs_SOLID
            from OCP.TopExp import TopExp_Explorer
            from OCP.IFSelect import IFSelect_RetDone
            reader=STEPControl_Reader();self.assertEqual(reader.ReadFile(path),IFSelect_RetDone)
            reader.TransferRoots();explorer=TopExp_Explorer(reader.OneShape(),TopAbs_SOLID);count=0
            while explorer.More():count+=1;explorer.Next()
            self.assertEqual(count,8)
            self.assertGreater(report['shared_face_count'],0)
            self.assertLess(report['max_relative_volume_error'],1e-8)
            self.assertAlmostEqual(report['total_volume'],d.measure,places=7)
