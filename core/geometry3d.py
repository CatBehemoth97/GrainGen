from __future__ import division
import math
from core.geometry2d import distance


def dot(a,b): return sum(x*y for x,y in zip(a,b))
def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def cross(a,b): return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def unit(a):
    n=math.sqrt(dot(a,a))
    return tuple(x/n for x in a)


def box_faces(bounds):
    lo,hi=bounds
    if len(lo)!=3 or any(hi[k]<=lo[k] for k in range(3)): raise ValueError('Invalid block bounds')
    v=[(x,y,z) for x in (lo[0],hi[0]) for y in (lo[1],hi[1]) for z in (lo[2],hi[2])]
    return [[v[i] for i in f] for f in ((0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3))]


def clip(faces,n,b,tol):
    out=[]; cap=[]
    for face in faces:
        poly=[]
        for a,c in zip(face,face[1:]+face[:1]):
            da,dc=dot(n,a)-b,dot(n,c)-b
            if da<=0: poly.append(a)
            if (da<=0)!=(dc<=0):
                t=da/(da-dc)
                v=tuple(a[k]+t*(c[k]-a[k]) for k in range(3))
                poly.append(v); cap.append(v)
        cleaned=[]
        for v in poly:
            if not cleaned or distance(v,cleaned[-1])>tol: cleaned.append(v)
        if len(cleaned)>1 and distance(cleaned[0],cleaned[-1])<=tol: cleaned.pop()
        if len(cleaned)>=3: out.append(cleaned)
    unique=[]
    for v in cap:
        if all(distance(v,w)>tol for w in unique): unique.append(v)
    if len(unique)>=3:
        center=tuple(sum(v[k] for v in unique)/len(unique) for k in range(3))
        normal=unit(n)
        axis=min(((1,0,0),(0,1,0),(0,0,1)),key=lambda a:abs(dot(normal,a)))
        u=unit(cross(normal,axis)); v=cross(normal,u)
        unique.sort(key=lambda p:math.atan2(dot(sub(p,center),v),dot(sub(p,center),u)))
        out.append(unique)
    return out


def metrics(faces):
    vertices=[v for f in faces for v in f]
    if not vertices: return {'measure':0,'surface':0,'diameter':0,'sphericity':0,'edges':[]}
    center=tuple(sum(v[k] for v in vertices)/len(vertices) for k in range(3))
    volume=surface=0.0; edges=[]
    for f in faces:
        edges.extend(zip(f,f[1:]+f[:1]))
        for i in range(1,len(f)-1):
            normal=cross(sub(f[i],f[0]),sub(f[i+1],f[0]))
            surface+=math.sqrt(dot(normal,normal))/2
            volume+=abs(dot(sub(f[0],center),normal))/6
    return {'measure':volume,'surface':surface,'diameter':(6*volume/math.pi)**(1/3),
            'sphericity':math.pi**(1/3)*(6*volume)**(2/3)/surface if surface else 0,'edges':edges}


def centroid(faces):
    """Volume centroid of a convex closed polyhedron via interior tetrahedra."""
    vertices=[v for face in faces for v in face]
    if not vertices: raise ValueError('Empty polyhedron')
    origin=tuple(sum(v[k] for v in vertices)/len(vertices) for k in range(3))
    volume=0.0; moment=[0.0]*3
    for face in faces:
        for i in range(1,len(face)-1):
            v=abs(dot(sub(face[0],origin),cross(sub(face[i],face[0]),sub(face[i+1],face[0]))))/6
            volume+=v
            for k in range(3): moment[k]+=v*(origin[k]+face[0][k]+face[i][k]+face[i+1][k])/4
    if volume<=0: raise ValueError('Degenerate polyhedron')
    return tuple(value/volume for value in moment)
