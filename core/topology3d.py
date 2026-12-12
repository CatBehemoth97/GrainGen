"""Canonical finite face/edge network for a conforming convex cell complex."""
import itertools
import math
from core.geometry2d import distance
from core.geometry3d import cross,sub,dot


def face_area(face):
    total=0.0
    for k in range(1,len(face)-1):
        n=cross(sub(face[k],face[0]),sub(face[k+1],face[0]))
        total+=math.sqrt(dot(n,n))/2
    return total


def network(cells,tolerance):
    """Weld numerical duplicates only; check every cell's closed boundary.

    Face owners and edge incidence are validated before any Abaqus mutation.
    A neighborhood search avoids quantization-bin boundary mismatches.
    """
    vertices=[]; buckets={}; faces=[]; face_lookup={}; cell_faces=[]; edges=set()
    def vertex_id(point):
        key=tuple(int(math.floor(x/tolerance)) for x in point)
        for shift in itertools.product((-1,0,1),repeat=3):
            neighbor=tuple(key[k]+shift[k] for k in range(3))
            for index in buckets.get(neighbor,[]):
                if distance(point,vertices[index])<=tolerance: return index
        index=len(vertices); vertices.append(tuple(point)); buckets.setdefault(key,[]).append(index)
        return index
    for i,cell in enumerate(cells):
        owned=[]; cell_edges={}; used=set()
        for polygon in cell['geometry']:
            ids=[vertex_id(point) for point in polygon]
            if len(ids)<3 or len(set(ids))!=len(ids): raise ValueError('3D face collapses at geometry tolerance')
            key=tuple(sorted(ids))
            if key in face_lookup:
                index=face_lookup[key]; faces[index]['owners'].append(i)
            else:
                index=len(faces); face_lookup[key]=index
                faces.append({'vertices':ids,'owners':[i]})
            if index in owned: raise ValueError('Duplicate face within grain')
            owned.append(index); used.update(ids)
            for a,b in zip(ids,ids[1:]+ids[:1]):
                edge=tuple(sorted((a,b))); edges.add(edge)
                cell_edges[edge]=cell_edges.get(edge,0)+1
        if any(n!=2 for n in cell_edges.values()) or len(used)-len(cell_edges)+len(owned)!=2:
            raise ValueError('3D grain boundary is not a closed convex polyhedron')
        cell_faces.append(owned)
    if any(len(face['owners']) not in (1,2) for face in faces): raise ValueError('Nonmanifold 3D interface')
    return {'vertices':vertices,'edges':sorted(edges),'faces':faces,'cell_faces':cell_faces}


def interior_point(cell):
    vertices=set(tuple(v) for face in cell['geometry'] for v in face)
    if not vertices: raise ValueError('Empty 3D cell')
    return tuple(sum(v[k] for v in sorted(vertices))/len(vertices) for k in range(3))
