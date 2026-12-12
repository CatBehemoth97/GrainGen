import copy
import unittest
from core.cohesive import insert,normal


def quads():
    nodes={10:(0,0,0),20:(1,0,0),30:(2,0,0),40:(0,1,0),50:(1,1,0),60:(2,1,0)}
    elements=[{'label':7,'type':'CPE4','connectivity':(10,20,50,40)},
              {'label':19,'type':'CPE4','connectivity':(20,30,60,50)}]
    return nodes,elements


class CohesiveTests(unittest.TestCase):
    def test_two_quads_zero_thickness_and_preserved_labels(self):
        nodes,elements=quads();original=copy.deepcopy((nodes,elements))
        r=insert(nodes,elements,groups={'Grain_1':[7],'Grain_2':[19]})
        self.assertEqual(r['report']['cohesive_elements'],1);self.assertEqual(r['report']['duplicated_nodes'],2)
        self.assertEqual(r['solids'][0]['label'],7);self.assertEqual(r['solids'][1]['label'],19)
        c=r['cohesive'][0];self.assertEqual(c['type'],'COH2D4');self.assertGreater(c['normal'][0],0)
        a,b,d,e=c['connectivity']
        self.assertEqual(r['nodes'][a],r['nodes'][e]);self.assertEqual(r['nodes'][b],r['nodes'][d])
        self.assertEqual((nodes,elements),original)

    def test_only_intergranular_faces_split(self):
        nodes,elements=quads()
        # Split each quad into triangles, preserving connectivity inside grains.
        elements=[dict(label=1,type='CPE3',connectivity=(10,20,50)),dict(label=2,type='CPE3',connectivity=(10,50,40)),
                  dict(label=3,type='CPE3',connectivity=(20,30,60)),dict(label=4,type='CPE3',connectivity=(20,60,50))]
        r=insert(nodes,elements,groups={'Grain_1':[1,2],'Grain_2':[3,4]})
        self.assertEqual(len(r['cohesive']),1)
        a,b=r['solids'][:2];self.assertEqual(len(set(a['connectivity'])&set(b['connectivity'])),2)
        all_faces=insert(nodes,elements,'All internal faces');self.assertEqual(len(all_faces['cohesive']),3)

    def test_tetra_interface_orientation(self):
        nodes={1:(0,0,0),2:(1,0,0),3:(0,1,0),4:(0,0,1),5:(0,0,-1)}
        elements=[dict(label=1,type='C3D4',connectivity=(1,2,3,4)),dict(label=2,type='C3D4',connectivity=(1,3,2,5))]
        r=insert(nodes,elements,'All internal faces');c=r['cohesive'][0]
        self.assertEqual(c['type'],'COH3D6');self.assertLess(c['normal'][2],0)
        for a,b in zip(c['connectivity'][:3],c['connectivity'][3:]):self.assertEqual(r['nodes'][a],r['nodes'][b])
        nodes[6]=(0,0,2)
        bad=elements+[dict(label=3,type='C3D4',connectivity=(1,2,3,6))]
        with self.assertRaisesRegex(ValueError,'Nonmanifold'):insert(nodes,bad,'All internal faces')

    def test_hexahedral_interface(self):
        nodes={};i=1
        for z in (0,1):
            for y in (0,1):
                for x in (0,1,2):nodes[i]=(x,y,z);i+=1
        elements=[dict(label=1,type='C3D8R',connectivity=(1,2,5,4,7,8,11,10)),
                  dict(label=2,type='C3D8',connectivity=(2,3,6,5,8,9,12,11))]
        r=insert(nodes,elements,'All internal faces');c=r['cohesive'][0]
        self.assertEqual(c['type'],'COH3D8');self.assertGreater(c['normal'][0],0)

    def test_all_brick_faces_and_wedge_sides(self):
        # Reflect the solid through each face to obtain its neighbor.
        from core.cohesive import HEX, WEDGE, TET
        from core.geometry3d import cross, sub, dot, unit
        brick = [(0,0,0),(1,0,0),(1,1,0),(0,1,0),(0,0,1),(1,0,1),(1,1,1),(0,1,1)]
        for kind, faces, coords, reverse in (
            ('C3D8R', HEX, brick, (0,3,2,1,4,7,6,5)),
            ('C3D6', WEDGE, [brick[i] for i in (0,1,3,4,5,7)], (0,2,1,3,5,4)),
            ('C3D4', TET, [brick[i] for i in (0,1,3,4)], (0,2,1,3))):
            for face in faces:
                nodes = dict(enumerate(coords,1))
                p,q,r = [coords[i] for i in face[:3]]
                outward = unit(cross(sub(q,p),sub(r,p)))
                mirrored = []
                for i,point in enumerate(coords):
                    if i in face:
                        mirrored.append(i+1)
                    else:
                        distance = dot(sub(p,point),outward)
                        self.assertGreater(distance,0)
                        mirrored.append(len(nodes)+1)
                        nodes[mirrored[-1]] = tuple(x+2*distance*y for x,y in zip(point,outward))
                for label in (1,2):
                    pair = [dict(label=label,type=kind,connectivity=tuple(range(1,len(coords)+1))),
                            dict(label=3-label,type=kind,connectivity=tuple(mirrored[i] for i in reverse))]
                    result = insert(nodes,pair,'All internal faces')
                    coh = result['cohesive'][0]
                    self.assertEqual(result['report']['orientations_verified'],1)
                    a,b,c = [result['nodes'][v] for v in coh['connectivity'][:3]]
                    actual = unit(cross(sub(b,a),sub(c,a)))
                    self.assertAlmostEqual(dot(actual,outward),1 if label==1 else -1)

    def test_triple_and_quadruple_junctions(self):
        nodes={i+1:(x,y,0) for i,(y,x) in enumerate(( (y,x) for y in (0,1,2) for x in (0,1,2)))}
        elements=[dict(label=1,type='CPE4',connectivity=(1,2,5,4)),dict(label=2,type='CPE4',connectivity=(2,3,6,5)),
                  dict(label=3,type='CPE4',connectivity=(4,5,8,7)),dict(label=4,type='CPE4',connectivity=(5,6,9,8))]
        r=insert(nodes,elements,'All internal faces')
        self.assertEqual(len(r['node_copies'][5]),4);self.assertEqual(len(r['cohesive']),4)

    def test_multiple_node_sets_are_not_unioned(self):
        nodes,elements=quads()
        with self.assertRaisesRegex(ValueError,'No internal facets'):
            insert(nodes,elements,'Selected node sets',node_sets={'A':{20},'B':{50}})
        r=insert(nodes,elements,'Selected node sets',node_sets={'Plane':{20,50}})
        self.assertEqual(len(r['cohesive']),1)

    def test_unsupported_and_overlapping_grain_sets_rejected(self):
        nodes,elements=quads()
        with self.assertRaisesRegex(ValueError,'overlap'):insert(nodes,elements,groups={'a':[7,19],'b':[19]})
        with self.assertRaisesRegex(ValueError,'cover'):insert(nodes,elements,groups={'a':[7]})
        elements[0]['type']='COH2D4'
        with self.assertRaisesRegex(ValueError,'Unsupported'):insert(nodes,elements,'All internal faces')
