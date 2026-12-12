"""ctypes ABI for the external C++ tessellation and linear-algebra kernels."""
import ctypes as ct
import math
import os
from core import geometry2d as g2, geometry3d as g3


def doubles(values):
    values = list(values)
    return (ct.c_double * len(values))(*values)


class NativeEngine:
    def __init__(self):
        path = os.path.join(os.path.dirname(__file__), 'bin', 'grain_native.dll' if os.name == 'nt' else 'libgrain_native.so')
        self.library = ct.CDLL(path)
        self.library.vp_version.restype=ct.c_char_p
        if self.library.vp_version()!=b'vp-native-3/voro++-0.4.6': raise ValueError('Native engine ABI mismatch; reinstall version 0.7')
        double_ptr = ct.POINTER(ct.c_double)
        self.library.vp_compute.argtypes = [ct.c_int, ct.c_int, double_ptr, double_ptr, double_ptr,
            double_ptr, ct.c_int, ct.POINTER(ct.c_int), double_ptr, ct.c_double, ct.POINTER(ct.c_void_p)]
        self.library.vp_compute.restype = ct.c_int
        self.library.vp_free.argtypes = [ct.c_void_p]
        self.library.vp_free.restype = None
        self.library.vp_solve.argtypes = [ct.c_int, double_ptr, double_ptr, double_ptr]
        self.library.vp_solve.restype = ct.c_int
        self.library.vp_power_check.argtypes=[ct.c_int,ct.c_int,double_ptr,double_ptr,ct.c_int,ct.POINTER(ct.c_int),double_ptr,ct.c_double]
        self.library.vp_power_check.restype=ct.c_int
        self.library.vp_interfaces_check.argtypes=[ct.c_int,ct.c_int,double_ptr,double_ptr,double_ptr,double_ptr,ct.c_double,ct.POINTER(ct.c_void_p)]
        self.library.vp_interfaces_check.restype=ct.c_int
        self.library.vp_sites_check.argtypes=[ct.c_int,ct.c_int,double_ptr,ct.c_double]
        self.library.vp_sites_check.restype=ct.c_int
        self.library.vp_solve_graph.argtypes=[ct.c_int,ct.c_int,ct.POINTER(ct.c_int),ct.POINTER(ct.c_int),double_ptr,ct.c_double,double_ptr,ct.c_double,ct.c_int,double_ptr,ct.POINTER(ct.c_int)]
        self.library.vp_solve_graph.restype=ct.c_int
        self.solver_stats={'dense_calls':0,'sparse_calls':0,'sparse_iterations':0,'sparse_fallbacks':0,'max_graph_edges':0}

    def compute(self, domain, sites, weights=None):
        n = len(sites)
        if not n: raise ValueError('No sites')
        weights = [0.0]*n if weights is None else weights
        if len(weights) != n: raise ValueError('Weight count mismatch')
        for point in sites:
            if len(point) != domain.dimension or not domain.contains(point): raise ValueError('Site outside domain')
        site_array=doubles(x for p in sites for x in p)
        if self.library.vp_sites_check(domain.dimension,n,site_array,domain.tol): raise ValueError('Coincident sites are unsupported')
        if not all(math.isfinite(x) for x in weights): raise ValueError('Invalid weights')
        pieces = domain.pieces if domain.dimension == 2 else []
        sizes = (ct.c_int * len(pieces))(*(len(p) for p in pieces))
        output = ct.c_void_p()
        code = self.library.vp_compute(domain.dimension, n, doubles(domain.lo), doubles(domain.hi),
            site_array, doubles(weights), len(pieces), sizes,
            doubles(x for p in pieces for v in p for x in v), domain.tol, ct.byref(output))
        if code: raise ValueError('Native tessellation failed with code %d' % code)
        try:
            pointer=ct.cast(output,ct.POINTER(ct.c_double))
            packed=pointer[:int(pointer[0])]
        finally: self.library.vp_free(output)
        cells = []; offset=1
        for i in range(n):
            face_count,neighbor_count=int(packed[offset]),int(packed[offset+1])
            volume,surface=packed[offset+2:offset+4];offset+=4
            neighbors=[int(x) for x in packed[offset:offset+neighbor_count]];offset+=neighbor_count
            geometry=[]
            for _ in range(face_count):
                vertex_count=int(packed[offset]);offset+=1
                face=[]
                for _ in range(vertex_count):
                    face.append(tuple(packed[offset:offset+domain.dimension]));offset+=domain.dimension
                geometry.append(face)
            if domain.dimension == 2: metrics=g2.metrics(geometry, domain.tol)
            else:
                metrics={'measure':volume,'surface':surface,'diameter':(6*volume/math.pi)**(1/3),
                    'sphericity':math.pi**(1/3)*(6*volume)**(2/3)/surface if surface else 0,
                    'edges':[(a,b) for face in geometry for a,b in zip(face,face[1:]+face[:1])]}
            metrics.update({'id': i+1, 'seed': sites[i], 'weight': weights[i], 'geometry': geometry})
            metrics['_candidate_neighbors']=sorted(set(neighbors))
            cells.append(metrics)
        return cells

    def solve(self, matrix, rhs):
        self.solver_stats['dense_calls']+=1
        n = len(rhs); out = (ct.c_double * n)()
        if len(matrix) != n or any(len(row) != n for row in matrix): raise ValueError('Invalid linear system')
        code = self.library.vp_solve(n, doubles(x for row in matrix for x in row), doubles(rhs), out)
        if code: raise ValueError('Singular native weight system')
        return list(out)

    def solve_graph(self,n,edges,regularizer,rhs):
        self.solver_stats['sparse_calls']+=1
        self.solver_stats['max_graph_edges']=max(self.solver_stats['max_graph_edges'],len(edges))
        a=(ct.c_int*len(edges))(*(e[0] for e in edges));b=(ct.c_int*len(edges))(*(e[1] for e in edges))
        out=(ct.c_double*n)();iterations=ct.c_int()
        code=self.library.vp_solve_graph(n,len(edges),a,b,doubles(e[2] for e in edges),regularizer,
            doubles(rhs),1e-11,max(200,n*4),out,ct.byref(iterations))
        self.solver_stats['sparse_iterations']+=iterations.value
        if code:
            self.solver_stats['sparse_fallbacks']+=1
            matrix=[[0.]*n for _ in range(n)]
            for i,j,h in edges:
                matrix[i][i]+=h;matrix[j][j]+=h;matrix[i][j]-=h;matrix[j][i]-=h
            for i in range(n):matrix[i][i]+=regularizer
            return self.solve(matrix,rhs)
        return list(out)

    def power_violations(self,sites,weights,points,owners,epsilon):
        n=len(sites);dimension=len(sites[0])
        if len(points)!=len(owners): raise ValueError('Power-check ownership mismatch')
        code=self.library.vp_power_check(dimension,n,doubles(x for p in sites for x in p),doubles(weights),
            len(points),(ct.c_int*len(owners))(*owners),doubles(x for p in points for x in p),epsilon)
        if code<0: raise ValueError('Invalid power-check ownership')
        return code

    def validate(self,domain,cells,targets=None,circularities=None):
        import time
        started=time.perf_counter();tol=domain.tol;minimum=domain.measure*1e-12
        # Remeasure actual coordinates instead of trusting transported statistics.
        for c in cells:
            measured=g2.metrics(c['geometry'],tol) if domain.dimension==2 else g3.metrics(c['geometry'])
            c.update(measured)
        sites=[c['seed'] for c in cells];weights=[c['weight'] for c in cells]
        points=[];owners=[];packed=[]
        for i,c in enumerate(cells):
            pieces=c['edges'] if domain.dimension==2 else c['geometry']
            packed.append(len(pieces))
            for face in pieces:
                packed.append(len(face))
                for p in face: packed.extend(p)
            for face in c['geometry']:
                for p in face: points.append(p);owners.append(i)
        violations=self.power_violations(sites,weights,points,owners,tol*domain.scale*20)
        output=ct.c_void_p()
        code=self.library.vp_interfaces_check(domain.dimension,len(cells),doubles(x for p in sites for x in p),
            doubles(weights),doubles(c['measure'] for c in cells),doubles(packed),tol,ct.byref(output))
        if code: raise ValueError('Native interface validation failed')
        try:
            ptr=ct.cast(output,ct.POINTER(ct.c_double));data=ptr[:int(ptr[0])]
        finally: self.library.vp_free(output)
        neighbors=[set() for _ in cells]
        for a,b in zip(data[2::2],data[3::2]):
            a,b=int(a),int(b);neighbors[a].add(b+1);neighbors[b].add(a+1)
        for c,n in zip(cells,neighbors): c['neighbors']=sorted(n)
        total=sum(c['measure'] for c in cells)
        report={'requested_grain_count':len(cells),'actual_grain_count':sum(c['measure']>minimum for c in cells),
            'domain_measure':domain.measure,'generated_measure':total,'conservation_relative_error':abs(total-domain.measure)/domain.measure,
            'degenerate_cells':sum(c['measure']<=minimum for c in cells),
            'minimum_edge_length':min([g2.distance(a,b) for c in cells for a,b in c['edges']] or [0]),
            'unsuccessful_abaqus_partitions':0,'abaqus_status':'not_run',
            'size_relative_rms':math.sqrt(sum(((c['measure']-t)/t)**2 for c,t in zip(cells,targets))/len(cells)) if targets else None,
            'circularity_rms':math.sqrt(sum((c['circularity']-t)**2 for c,t in zip(cells,circularities))/len(cells)) if circularities else None,
            'power_inequality_violations':violations,'shared_interface_errors':int(data[1]),
            'validation_backend':'C++ full inequalities and reciprocal interfaces',
            'validation_seconds':time.perf_counter()-started}
        report['valid']=report['conservation_relative_error']<1e-7 and not violations and not report['degenerate_cells'] and not report['shared_interface_errors']
        return report
