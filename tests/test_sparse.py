import math
import unittest
from core.generator import generate
from core.tessellation import Domain
from engine.native import NativeEngine


class SparseTests(unittest.TestCase):
    def test_sparse_residual_and_dense_agreement(self):
        native=NativeEngine();n=100;reg=1e-7
        edges=[(i,i+1,1.+i*.01) for i in range(n-1)]+[(i,i+7,.4) for i in range(n-7)]
        rhs=[math.sin(i) for i in range(n)];mean=sum(rhs)/n;rhs=[x-mean for x in rhs]
        matrix=[[0.]*n for _ in range(n)]
        for i,j,h in edges:matrix[i][i]+=h;matrix[j][j]+=h;matrix[i][j]-=h;matrix[j][i]-=h
        for i in range(n):matrix[i][i]+=reg
        a=native.solve_graph(n,edges,reg,rhs);b=native.solve(matrix,rhs)
        residual=[sum(x*y for x,y in zip(row,a))-r for row,r in zip(matrix,rhs)]
        self.assertLess(math.sqrt(sum(x*x for x in residual)/sum(x*x for x in rhs)),1e-9)
        self.assertLess(max(abs((a[i]-a[0])-(b[i]-b[0])) for i in range(n)),1e-7)
        self.assertEqual(native.solver_stats['sparse_fallbacks'],0)

    def test_sparse_fitting_preserves_grain_measures(self):
        for d,n in [(Domain(bounds=((0,0,0),(4,4,4))),64),(Domain(polygon=[(0,0),(10,0),(10,6),(0,6)]),80)]:
            native=NativeEngine();params={'count':n,'max_iterations':1,'size':{'type':'lognormal','mu':0,'sigma':.3},
                'calculator':native.compute,'linear_solver':native.solve,'validator':native.validate}
            a=generate(d,**params);b=generate(d,sparse_solver=native.solve_graph,**params)
            self.assertTrue(b['report']['valid'])
            self.assertGreater(native.solver_stats['sparse_calls'],0)
            for x,y in zip(a['cells'],b['cells']):self.assertLess(abs(x['measure']-y['measure'])/x['measure'],1e-7)

    def test_solver_failure_uses_verified_dense_fallback(self):
        native=NativeEngine();original=native.library.vp_solve_graph
        native.library.vp_solve_graph=lambda *args:1
        try:result=native.solve_graph(2,[(0,1,1.)],.1,[1.,-1.])
        finally:native.library.vp_solve_graph=original
        self.assertAlmostEqual(result[0],1/2.1)
        self.assertAlmostEqual(result[1],-1/2.1)
        self.assertEqual(native.solver_stats['sparse_fallbacks'],1)
