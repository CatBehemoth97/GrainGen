"""Draw the tessellated source skin with the fitted power diagram on it."""
import math
import os
import sys
from core.geometry3d import cross, sub, dot


def triangles(path, domain):
    # Only the isolated worker loads OpenCascade.
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)),
                                    'engine', 'runtime_packages'))
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRep import BRep_Tool
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    reader = STEPControl_Reader()
    if reader.ReadFile(path) != IFSelect_RetDone or not reader.TransferRoots():
        raise ValueError('Could not read the source STEP surface.')
    shape = reader.OneShape()
    mesh = BRepMesh_IncrementalMesh(shape, domain.scale/2500, False, .1, False)
    if not mesh.IsDone():
        raise ValueError('Could not triangulate the Part surface.')
    faces = TopExp_Explorer(shape, TopAbs_FACE)
    while faces.More():
        location = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(TopoDS.Face_s(faces.Current()), location)
        if tri is None:
            raise ValueError('Incomplete Part surface.')
        transform = location.Transformation()
        points = [None] + [tri.Node(i).Transformed(transform).Coord()
                           for i in range(1, tri.NbNodes()+1)]
        if any(not domain.contains(p) for p in points[1:]):
            raise ValueError('STEP coordinates differ from the selected Part.')
        for i in range(1, tri.NbTriangles()+1):
            yield tuple(points[j] for j in tri.Triangle(i).Get())
        faces.Next()


def owner_lookup(domain, cells):
    # The grain AABBs restrict the candidate list at each surface pixel.
    # Among them use the same power distance as the native Boolean crop.
    bins = {}
    n = max(4, round(len(cells)**(1/3)*2))
    ox, oy, oz = domain.lo
    sx, sy, sz = [n/(b-a) for a,b in zip(domain.lo, domain.hi)]

    def key(x,y,z):
        return int((x-ox)*sx), int((y-oy)*sy), int((z-oz)*sz)

    for cell in cells:
        vertices = [v for face in cell['geometry'] for v in face]
        low = key(*(min(v[k] for v in vertices)-domain.tol for k in range(3)))
        high = key(*(max(v[k] for v in vertices)+domain.tol for k in range(3)))
        candidate = (*cell['seed'], cell['weight'], cell['id'])
        for i in range(low[0],high[0]+1):
            for j in range(low[1],high[1]+1):
                for k in range(low[2],high[2]+1):
                    bins.setdefault((i,j,k), []).append(candidate)

    def owner(x,y,z):
        best = math.inf
        for a,b,c,weight,index in bins[key(x,y,z)]:
            distance = (x-a)*(x-a)+(y-b)*(y-b)+(z-c)*(z-c)-weight
            if distance < best:
                best, result = distance, index
        return result
    return owner


def draw_surface(path, domain, cells, point, pixels, width, height, palette):
    depth = [-math.inf]*(width*height)
    owners = [0]*len(depth)
    normals = [None]*len(depth)
    owner = owner_lookup(domain, cells)
    for a,b,c in triangles(path, domain):
        normal = cross(sub(b,a), sub(c,a))
        length = math.sqrt(dot(normal, normal))
        if not length or abs(sum(normal)) < 1e-12*length:
            continue
        sign = 1 if sum(normal)>0 else -1
        direction = tuple(sign*x/length for x in normal)
        shade = .7 + .28*max(0,sign*normal[2]/length) + .16*max(0,sign*normal[0]/length)
        colors = [bytes(int(v*shade) for v in color) for color in palette]
        # Orthographic projection keeps XYZ affine on a projected triangle.
        vertices = [(*point(v), *v) for v in (a,b,c)]
        def interpolate(p,q,t):
            return tuple(u+t*(v-u) for u,v in zip(p,q))
        for y in range(math.ceil(min(p[1] for p in vertices)), math.ceil(max(p[1] for p in vertices))):
            hits = [interpolate(p,q,(y-p[1])/(q[1]-p[1]))
                    for p,q in zip(vertices,vertices[1:]+vertices[:1]) if (p[1]>y)!=(q[1]>y)]
            left,right = sorted(hits)
            start,stop = math.ceil(left[0]),math.ceil(right[0])
            if start >= stop:
                continue
            dx,dy,dz = [(right[i]-left[i])/(right[0]-left[0]) for i in (2,3,4)]
            for x in range(start,stop):
                offset = x-left[0]
                u,v,w = left[2]+dx*offset,left[3]+dy*offset,left[4]+dz*offset
                idx = y*width+x
                if u+v+w > depth[idx]:
                    depth[idx] = u+v+w
                    normals[idx] = direction
                    owners[idx] = owner(u,v,w)
                    pixels[3*idx:3*idx+3] = colors[owners[idx]*3 % len(colors)]
    if not any(owners):
        raise ValueError('Empty Part surface.')
    def boundary(i,j):
        if owners[i]!=owners[j]:
            return True
        if normals[i] is normals[j]:
            return False
        return dot(normals[i],normals[j]) < .75

    for i,grain in enumerate(owners):
        if grain and any(boundary(i,j) for j in (i-1,i+1,i-width,i+width)):
            pixels[3*i:3*i+3] = bytes((75,93,101))
