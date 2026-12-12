"""Shared-topology polyhedral solids built outside CAE using OpenCascade."""
import os
import sys
import time
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'runtime_packages'))
from core.topology3d import network,interior_point
from core.geometry3d import cross,sub,dot


def write_step(cells,tolerance,path,progress=None):
    from OCP.gp import gp_Pnt
    from OCP.BRep import BRep_Builder
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex,BRepBuilderAPI_MakeEdge,BRepBuilderAPI_MakeWire,BRepBuilderAPI_MakeFace
    from OCP.TopoDS import TopoDS_Shell,TopoDS_Solid,TopoDS_CompSolid,TopoDS
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.STEPControl import STEPControl_Writer,STEPControl_AsIs
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    started=time.perf_counter();graph=network(cells,tolerance)
    builder=BRep_Builder()
    vertices=[BRepBuilderAPI_MakeVertex(gp_Pnt(*v)).Vertex() for v in graph['vertices']]
    edges={(a,b):BRepBuilderAPI_MakeEdge(vertices[a],vertices[b]).Edge() for a,b in graph['edges']}
    faces=[]
    for i,face in enumerate(graph['faces']):
        if progress:progress('external_geometry',i+1,len(graph['faces']),'Building shared planar faces')
        wire=BRepBuilderAPI_MakeWire();ids=face['vertices']
        for a,b in zip(ids,ids[1:]+ids[:1]):
            edge=edges[tuple(sorted((a,b)))]
            wire.Add(TopoDS.Edge_s(edge.Reversed()) if a>b else edge)
        if not wire.IsDone():raise ValueError('Could not construct a closed grain face wire')
        maker=BRepBuilderAPI_MakeFace(wire.Wire(),True)
        if not maker.IsDone():raise ValueError('Could not construct a planar grain face')
        faces.append(maker.Face())
    complex_shape=TopoDS_CompSolid();builder.MakeCompSolid(complex_shape)
    total=0.;max_error=0.
    for i,cell in enumerate(cells):
        shell=TopoDS_Shell();builder.MakeShell(shell);center=interior_point(cell)
        for index in graph['cell_faces'][i]:
            ids=graph['faces'][index]['vertices'];points=[graph['vertices'][j] for j in ids]
            normal=cross(sub(points[1],points[0]),sub(points[2],points[0]))
            # MakeFace's forward normal follows the wire orientation.
            face=faces[index]
            if dot(normal,sub(center,points[0]))>0:face=TopoDS.Face_s(face.Reversed())
            builder.Add(shell,face)
        shell.Closed(True)
        solid=TopoDS_Solid();builder.MakeSolid(solid);builder.Add(solid,shell)
        if not BRepCheck_Analyzer(solid).IsValid():raise ValueError('OpenCascade rejected grain %d'%cell['id'])
        props=GProp_GProps();BRepGProp.VolumeProperties_s(solid,props);volume=props.Mass()
        error=abs(volume-cell['measure'])/cell['measure'];max_error=max(max_error,error)
        if error>1e-6:raise ValueError('External grain volume mismatch: %d'%cell['id'])
        total+=volume;builder.Add(complex_shape,solid)
    writer=STEPControl_Writer()
    if writer.Transfer(complex_shape,STEPControl_AsIs)!=IFSelect_RetDone:raise ValueError('STEP transfer failed')
    if writer.Write(path)!=IFSelect_RetDone:raise ValueError('STEP write failed')
    return {'path':path,'solid_count':len(cells),'shared_face_count':sum(len(f['owners'])==2 for f in graph['faces']),
        'face_count':len(faces),'total_volume':total,'max_relative_volume_error':max_error,
        'build_seconds':time.perf_counter()-started,'backend':'OpenCascade 7.8.1 shared compsolid'}


def main():
    import argparse
    from engine.protocol import read_json,write_json
    parser=argparse.ArgumentParser();parser.add_argument('--input',required=True);parser.add_argument('--output',required=True)
    parser.add_argument('--tolerance',type=float,required=True);parser.add_argument('--progress',default='')
    args=parser.parse_args();data=read_json(args.input)
    progress=None
    if args.progress:
        from core.progress import Progress
        progress=Progress(args.progress)
    report=write_step(data['cells'],args.tolerance,args.output,progress)
    write_json(args.output+'.json',report)


if __name__=='__main__':main()
