from __future__ import division
import math


def cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def signed_area(p):
    return sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(p,p[1:]+p[:1]))/2


def area(p):
    return abs(signed_area(p)) if len(p)>2 else 0.0


def distance(a,b):
    return math.sqrt(sum((x-y)**2 for x,y in zip(a,b)))


def clean(p, tol):
    tol2=tol*tol
    out=[]
    for v in p:
        if not out or (v[0]-out[-1][0])**2+(v[1]-out[-1][1])**2>tol2:
            out.append(tuple(v))
    if len(out)>1 and (out[0][0]-out[-1][0])**2+(out[0][1]-out[-1][1])**2<=tol2:
        out.pop()
    return out if len(out)>2 and area(out)>tol*tol else []


def clip(p, normal, offset, tol):
    """Clip CCW polygon to n.x <= offset; intersection uses the exact plane."""
    if not p: return []
    nx,ny=normal
    distances=[nx*a[0]+ny*a[1]-offset for a in p]
    # Most bisectors do not intersect the current polygon. Keep it verbatim,
    # avoiding redundant intersections, cleanup and area/perimeter work.
    if max(distances)<=0: return p
    if min(distances)>0: return []
    out=[]
    for a,b,da,db in zip(p,p[1:]+p[:1],distances,distances[1:]+distances[:1]):
        ia,ib=da<=0,db<=0
        if ia: out.append(a)
        if ia!=ib:
            t=da/(da-db)
            out.append((a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])))
    return clean(out,tol)


def inside(p, x, tol=1e-10):
    odd=False
    for a,b in zip(p,p[1:]+p[:1]):
        if abs(cross(a,b,x))<=tol*distance(a,b) and all(min(a[k],b[k])-tol<=x[k]<=max(a[k],b[k])+tol for k in range(2)):
            return True
        if (a[1]>x[1])!=(b[1]>x[1]) and x[0]<(b[0]-a[0])*(x[1]-a[1])/(b[1]-a[1])+a[0]:
            odd=not odd
    return odd


def triangulate(p,tol):
    p=clean(p,tol)
    if len(p)<3: raise ValueError('Invalid polygon')
    if signed_area(p)<0: p.reverse()
    n=len(p)
    for i in range(n):
        for j in range(i+1,n):
            if j in (i,(i+1)%n) or i==(j+1)%n: continue
            a,b,c,d=p[i],p[(i+1)%n],p[j],p[(j+1)%n]
            if cross(a,b,c)*cross(a,b,d)<=0 and cross(c,d,a)*cross(c,d,b)<=0:
                if max(min(a[0],b[0]),min(c[0],d[0]))<=min(max(a[0],b[0]),max(c[0],d[0])) and max(min(a[1],b[1]),min(c[1],d[1]))<=min(max(a[1],b[1]),max(c[1],d[1])):
                    raise ValueError('Self-intersecting polygon')
    triangles=[]
    while len(p)>3:
        for i in range(len(p)):
            a,b,c=p[i-1],p[i],p[(i+1)%len(p)]
            if cross(a,b,c)<=tol*tol: continue
            if any(cross(a,b,q)>=-tol*tol and cross(b,c,q)>=-tol*tol and cross(c,a,q)>=-tol*tol for q in p if q not in (a,b,c)): continue
            triangles.append([a,b,c]); p.pop(i); break
        else: raise ValueError('Polygon triangulation failed; remove collinear or repeated vertices')
    triangles.append(p)
    return triangles


def boundary(pieces,tol):
    """Cancel triangulation seams, splitting partial coincident edges first."""
    points=[v for p in pieces for v in p]
    edges={}
    def key(v): return tuple(int(round(x/tol)) for x in v)
    for p in pieces:
        for a,b in zip(p,p[1:]+p[:1]):
            length=distance(a,b)
            if length<=tol: continue
            cuts=[(0,a),(1,b)]
            for v in points:
                t=sum((v[k]-a[k])*(b[k]-a[k]) for k in range(2))/length**2
                if tol/length<t<1-tol/length and abs(cross(a,b,v))<=tol*length:
                    cuts.append((t,v))
            cuts.sort()
            for (_,u),(_,v) in zip(cuts,cuts[1:]):
                if distance(u,v)<=tol: continue
                ku,kv=key(u),key(v)
                if (kv,ku) in edges: del edges[(kv,ku)]
                else: edges[(ku,kv)]=(u,v)
    return list(edges.values())


def metrics(pieces,tol):
    a=sum(area(p) for p in pieces)
    edges=boundary(pieces,tol)
    perimeter=sum(distance(u,v) for u,v in edges)
    return {'measure':a,'perimeter':perimeter,'diameter':2*math.sqrt(a/math.pi),
            'circularity':4*math.pi*a/perimeter**2 if perimeter else 0,'edges':edges}


def centroid(p):
    s=signed_area(p)
    return tuple(sum((a[k]+b[k])*(a[0]*b[1]-b[0]*a[1]) for a,b in zip(p,p[1:]+p[:1]))/(6*s) for k in range(2))
