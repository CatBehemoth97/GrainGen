import copy
import unittest
from core.tessellation import Domain,compute
from core.generator import generate
from core.topology3d import network,interior_point


class Topology3DTests(unittest.TestCase):
    def test_two_boxes_share_one_face(self):
        domain=Domain(bounds=((0,0,0),(2,1,1)))
        cells=compute(domain,[(0.5,0.5,0.5),(1.5,0.5,0.5)])
        graph=network(cells,domain.tol*5)
        self.assertEqual(len(graph['vertices']),12)
        self.assertEqual(len(graph['edges']),20)
        self.assertEqual(len(graph['faces']),11)
        self.assertEqual(sum(len(f['owners'])==2 for f in graph['faces']),1)

    def test_random_27_conforming_network(self):
        domain=Domain(bounds=((0,0,0),(3,3,3)))
        result=generate(domain,27,max_iterations=0)
        graph=network(result['cells'],domain.tol*5)
        for i,cell in enumerate(result['cells']):
            point=interior_point(cell)
            own=sum((point[k]-cell['seed'][k])**2 for k in range(3))-cell['weight']
            for other in result['cells']:
                self.assertLessEqual(own,sum((point[k]-other['seed'][k])**2 for k in range(3))-other['weight']+1e-9)
            neighbors=set()
            for face_index in graph['cell_faces'][i]: neighbors.update(graph['faces'][face_index]['owners'])
            self.assertEqual(neighbors-{i},set(n-1 for n in cell['neighbors']))

    def test_open_shell_rejected(self):
        domain=Domain(bounds=((0,0,0),(1,1,1)))
        cells=compute(domain,[(0.5,0.5,0.5)])
        cells[0]['geometry'].pop()
        with self.assertRaises(ValueError): network(cells,domain.tol*5)

    def test_nonmanifold_faces_rejected(self):
        domain=Domain(bounds=((0,0,0),(1,1,1)))
        cells=compute(domain,[(0.5,0.5,0.5)])
        with self.assertRaises(ValueError): network(cells+copy.deepcopy(cells)*2,domain.tol*5)


if __name__=='__main__': unittest.main()
