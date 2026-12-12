from __future__ import division
import math
from core import geometry2d as g2
from core import geometry3d as g3


class Domain(object):
    def __init__(self,polygon=None,bounds=None):
        self.dimension=2 if polygon is not None else 3
        if polygon is not None:
            self.polygon=[tuple(p) for p in polygon]
            self.lo=tuple(min(p[k] for p in polygon) for k in range(2))
            self.hi=tuple(max(p[k] for p in polygon) for k in range(2))
        else: self.lo,self.hi=tuple(bounds[0]),tuple(bounds[1])
        self.scale=g2.distance(self.lo,self.hi)
        if self.scale<=0: raise ValueError('Zero domain extent')
        self.tol=self.scale*1e-9
        if self.dimension==2:
            self.pieces=g2.triangulate(self.polygon,self.tol)
            self.measure=sum(g2.area(p) for p in self.pieces)
            # Convex domains avoid triangulation seams and accelerate optimization.
            p=self.polygon
            if g2.signed_area(p)<0: p=list(reversed(p))
            if all(g2.cross(p[i-1],p[i],p[(i+1)%len(p)])>=0 for i in range(len(p))): self.pieces=[p]
        else:
            self.faces=g3.box_faces((self.lo,self.hi))
            self.measure=math.prod(self.hi[k]-self.lo[k] for k in range(3)) if hasattr(math,'prod') else (self.hi[0]-self.lo[0])*(self.hi[1]-self.lo[1])*(self.hi[2]-self.lo[2])

    def contains(self,p):
        return g2.inside(self.polygon,p,self.tol) if self.dimension==2 else all(self.lo[k]<=p[k]<=self.hi[k] for k in range(3))

    def seeds(self,n,rng):
        out=[]
        for _ in range(1000000):
            p=tuple(rng.uniform(a,b) for a,b in zip(self.lo,self.hi))
            if self.contains(p) and all(g2.distance(p,q)>self.tol*10 for q in out): out.append(p)
            if len(out)==n: return out
        raise ValueError('Unable to place distinct seeds')


def compute(domain,sites,weights=None):
    if not sites: raise ValueError('No sites')
    weights=[0.0]*len(sites) if weights is None else weights
    if len(weights)!=len(sites): raise ValueError('Weight count mismatch')
    for i,p in enumerate(sites):
        if len(p)!=domain.dimension or not domain.contains(p): raise ValueError('Site outside domain')
        if any(g2.distance(p,q)<=domain.tol for q in sites[:i]): raise ValueError('Coincident sites are unsupported')
    cells=[]
    if domain.dimension==2:
        for i,p in enumerate(sites):
            geometry=[list(piece) for piece in domain.pieces]
            px,py=p; wi=weights[i]
            for j,q in enumerate(sites):
                if i==j: continue
                qx,qy=q
                normal=(2*(qx-px),2*(qy-py))
                offset=qx*qx-px*px+qy*qy-py*py+wi-weights[j]
                geometry=[v for v in (g2.clip(piece,normal,offset,domain.tol) for piece in geometry) if v]
                if not geometry: break
            m=g2.metrics(geometry,domain.tol)
            m.update({'id':i+1,'seed':p,'weight':wi,'geometry':geometry})
            cells.append(m)
        return cells
    for i,p in enumerate(sites):
        geometry=[list(f) for f in (domain.pieces if domain.dimension==2 else domain.faces)]
        for j,q in enumerate(sites):
            if i==j: continue
            n=tuple(2*(q[k]-p[k]) for k in range(domain.dimension))
            b=sum(q[k]**2-p[k]**2 for k in range(domain.dimension))+weights[i]-weights[j]
            if domain.dimension==2:
                geometry=[v for v in (g2.clip(piece,n,b,domain.tol) for piece in geometry) if v]
            else: geometry=g3.clip(geometry,n,b,domain.tol)
            if not geometry: break
        m=g2.metrics(geometry,domain.tol) if domain.dimension==2 else g3.metrics(geometry)
        m.update({'id':i+1,'seed':p,'weight':weights[i],'geometry':geometry})
        cells.append(m)
    return cells


def interfaces(domain,cells,use_hints=False):
    """Associate edges/faces to their power bisector using both owners."""
    result=[]
    for i,a in enumerate(cells):
        candidates=a.get('_candidate_neighbors') if use_hints else None
        for j in (range(i+1,len(cells)) if candidates is None else (j for j in candidates if j>i)):
            b=cells[j]; p,q=a['seed'],b['seed']
            n=tuple(2*(q[k]-p[k]) for k in range(domain.dimension))
            offset=sum(q[k]**2-p[k]**2 for k in range(domain.dimension))+a['weight']-b['weight']
            tolerance=domain.tol*max(g2.distance(p,q)*2,domain.tol)*5
            items=a['edges'] if domain.dimension==2 else a['geometry']
            matches=[item for item in items if all(abs(sum(x*y for x,y in zip(n,v))-offset)<=tolerance for v in item)]
            if b['measure']>domain.tol**domain.dimension:
                for item in matches: result.append((i,j,item))
    return result
