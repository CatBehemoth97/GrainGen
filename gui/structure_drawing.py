"""Live reference sample and on-demand Part preview in the isolated worker."""
import math
import struct
import zlib
from core.generator import generate
from core.tessellation import Domain
from core.topology3d import network,interior_point
from core.geometry3d import cross,sub,dot

PALETTE=((105,186,181),(233,193,118),(149,189,220),(188,172,212),(146,204,175),(237,160,132),(209,221,167),(112,161,190))


def png_chunk(kind,data):
    return struct.pack('!I',len(data))+kind+data+struct.pack('!I',zlib.crc32(kind+data)&0xffffffff)


def render(size,morphology,seed=42,count=20,iterations=8,coefficients=(1,1,0.01),
           width=360,height=300,dimension=2,face_quality=0.0,shape=None,
           tolerance=.02,shape_tolerance=.02,engine_mode='External',sample=False,regularization=None):
    if dimension not in (2,3): raise ValueError('Drawing dimension must be 2 or 3')
    if shape is None:
        # Reference geometry for automatic updates and standalone rendering.
        aspect = width/float(height) if sample else 1.
        shape = {'polygon':[(0,0),(aspect,0),(aspect,1),(0,1)],'bounds':((0,0,0),(1,1,1))}
    domain = Domain(polygon=shape['polygon']) if dimension==2 else Domain(bounds=shape['bounds'])
    extra = {'quality_passes':3} if sample else {}
    if engine_mode=='External':
        from engine.native import NativeEngine
        native = NativeEngine()
        extra.update(calculator=native.compute, linear_solver=native.solve,
                     sparse_solver=native.solve_graph, validator=native.validate)
    elif engine_mode!='Built-in':
        raise ValueError('Choose an engine.')
    result=generate(domain,count,size,morphology if dimension==2 else None,
                    seed=seed,tolerance=tolerance,max_iterations=iterations,
                    coefficients=coefficients,sphericity=morphology if dimension==3 else None,
                    shape_tolerance=shape_tolerance,face_quality=face_quality,regularization=regularization,**extra)
    count=len(result['cells'])
    if not result['report']['valid']: raise ValueError('Drawing geometry did not pass validation')
    # Render at twice resolution then box-filter, so outlines stay smooth.
    scale=2; w,h=width*scale,height*scale
    pixels=bytearray([248,250,250])*(w*h)
    def project(p): return ((p[0]-p[1])/math.sqrt(2),(p[0]+p[1]-2*p[2])/math.sqrt(6))
    corners = [project(p) for f in domain.faces for p in f] if dimension==3 else domain.polygon
    xmin,xmax=min(p[0] for p in corners),max(p[0] for p in corners)
    ymin,ymax=min(p[1] for p in corners),max(p[1] for p in corners)
    factor=min((w-40)/(xmax-xmin),(h-40)/(ymax-ymin))
    def point(p):
        x,y=project(p) if dimension==3 else p
        return ((x-(xmin+xmax)/2)*factor+w/2,(y-(ymin+ymax)/2)*factor*(1 if dimension==3 else -1)+h/2)
    def fill(polygon,color):
        points=[point(p) for p in polygon]
        for y in range(max(0,int(min(p[1] for p in points))),min(h,int(max(p[1] for p in points))+1)):
            scan=y+0.5; hits=[]
            for a,b in zip(points,points[1:]+points[:1]):
                if (a[1]>scan)!=(b[1]>scan): hits.append(a[0]+(scan-a[1])*(b[0]-a[0])/(b[1]-a[1]))
            hits.sort()
            for left,right in zip(hits[::2],hits[1::2]):
                x0=max(0,int(math.ceil(left))); x1=min(w,int(math.ceil(right)))
                start=(y*w+x0)*3; pixels[start:start+(x1-x0)*3]=bytes(bytearray(color))*(x1-x0)
    def line(a,b):
        a,b=point(a),point(b)
        steps=max(1,int(max(abs(b[k]-a[k]) for k in (0,1))))
        for i in range(steps+1):
            x=int(round(a[0]+(b[0]-a[0])*i/steps)); y=int(round(a[1]+(b[1]-a[1])*i/steps))
            for dx,dy in ((0,0),(1,0),(0,1)):
                xx,yy=x+dx,y+dy
                if 0<=xx<w and 0<=yy<h:
                    offset=(yy*w+xx)*3; pixels[offset:offset+3]=b'\x4b\x5d\x65'
    if dimension==2:
        for cell in result['cells']:
            for poly in cell['geometry']: fill(poly,PALETTE[(cell['id']*3)%len(PALETTE)])
        for cell in result['cells']:
            for a,b in cell['edges']: line(a,b)
    elif shape.get('surface'):
        from gui.surface_preview import draw_surface
        draw_surface(shape['surface'],domain,result['cells'],point,pixels,w,h,PALETTE)
    else:
        graph=network(result['cells'],domain.tol*5); visible=[]
        for face in graph['faces']:
            if len(face['owners'])!=1: continue
            owner=face['owners'][0]; cell=result['cells'][owner]
            poly=[graph['vertices'][i] for i in face['vertices']]
            center=tuple(sum(v[k] for v in poly)/len(poly) for k in range(3))
            normal=cross(sub(poly[1],poly[0]),sub(poly[2],poly[0]))
            if dot(normal,sub(center,interior_point(cell)))<0: normal=tuple(-v for v in normal)
            if sum(normal)<=0: continue
            length=math.sqrt(dot(normal,normal))
            shade=0.72+0.28*max(0,normal[2]/length)+0.14*max(0,normal[0]/length)
            color=tuple(int(v*shade) for v in PALETTE[(cell['id']*3)%len(PALETTE)])
            visible.append((sum(center),owner,poly,color))
        for depth,owner,poly,color in sorted(visible,key=lambda item:(item[0],item[1])):
            fill(poly,color)
            for a,b in zip(poly,poly[1:]+poly[:1]): line(a,b)
    raw=bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            offsets=[((y*2+dy)*w+x*2+dx)*3 for dy in (0,1) for dx in (0,1)]
            raw.extend(sum(pixels[p+k] for p in offsets)//4 for k in (0,1,2))
    png=b'\x89PNG\r\n\x1a\n'+png_chunk(b'IHDR',struct.pack('!2I5B',width,height,8,2,0,0,0))+png_chunk(b'IDAT',zlib.compress(bytes(raw),6))+png_chunk(b'IEND',b'')
    cells=result['cells']
    return png,{'count':count,'cropped':bool(shape.get('surface')),'dimension':dimension,'mean_circularity':sum(c['circularity'] for c in cells)/count if dimension==2 else None,
                'mean_sphericity':sum(c['sphericity'] for c in cells)/count if dimension==3 else None,
                'size_error':result['report']['size_relative_rms'],'circularity_error':result['report']['circularity_rms']}
