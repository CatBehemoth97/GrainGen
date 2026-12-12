"""Zero-thickness cohesive insertion into conforming linear solid meshes.

Nodes are split by connected components of incident elements after removing the
selected facets. Coordinates never move. No Abaqus imports are used here.
"""
import math
from collections import defaultdict

TRI=((0,1),(1,2),(2,0))
QUAD=((0,1),(1,2),(2,3),(3,0))
TET=((0,2,1),(0,1,3),(1,2,3),(2,0,3))
# Counterclockwise viewed from outside a positive-Jacobian brick.
HEX=((0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7))
WEDGE=((0,2,1),(3,4,5),(0,1,4,3),(1,2,5,4),(2,0,3,5))
TYPES={}
for name in ('CPE3','CPS3'):TYPES[name]=(2,3,TRI)
for name in ('CPE4','CPE4R','CPE4I','CPS4','CPS4R','CPS4I'):TYPES[name]=(2,4,QUAD)
TYPES.update({'C3D4':(3,4,TET),'C3D6':(3,6,WEDGE)})
for name in ('C3D8','C3D8R','C3D8I'):TYPES[name]=(3,8,HEX)
SCOPES=('Grain boundaries','All internal faces','Selected node sets')


def _dot(a,b):return sum(x*y for x,y in zip(a,b))
def _sub(a,b):return tuple(x-y for x,y in zip(a,b))
def _center(points):return tuple(sum(p[k] for p in points)/len(points) for k in range(3))


def normal(points,dimension):
    if dimension==2:
        a,b=points;return (a[1]-b[1],b[0]-a[0],0.)
    # Translate first to avoid cancellation at large model coordinates.
    points = [_sub(p, points[0]) for p in points]
    # Newell normal also handles planar quadrilateral faces.
    out=[0.,0.,0.]
    for a,b in zip(points,points[1:]+points[:1]):
        out[0]+=(a[1]-b[1])*(a[2]+b[2]);out[1]+=(a[2]-b[2])*(a[0]+b[0]);out[2]+=(a[0]-b[0])*(a[1]+b[1])
    return tuple(out)


def insert(nodes,elements,scope='Grain boundaries',groups=None,node_sets=None,progress=None):
    if scope not in SCOPES:raise ValueError('Unknown cohesive insertion scope')
    if not nodes or not elements:raise ValueError('The source Part must contain a mesh')
    nodes={int(k):tuple(float(x) for x in v) for k,v in nodes.items()}
    if any(len(p)!=3 or not all(math.isfinite(x) for x in p) for p in nodes.values()):raise ValueError('Invalid mesh coordinates')
    if any(label<=0 for label in nodes):raise ValueError('Node labels must be positive')
    labels=set();dimensions=set();facets=defaultdict(list);incident=defaultdict(list);centers={}
    element_lookup={};connectivity_seen=set()
    for i,e in enumerate(elements):
        kind=e['type'];label=e['label'];conn=tuple(e['connectivity'])
        if kind not in TYPES:raise ValueError('Unsupported mesh element %s. Use linear 2D solids, C3D4, C3D6 or C3D8 variants; existing cohesive elements are not reprocessed.'%kind)
        dimension,count,local=TYPES[kind];dimensions.add(dimension)
        if label in labels or label<=0:raise ValueError('Duplicate or invalid element label')
        if len(conn)!=count or len(set(conn))!=count or any(n not in nodes for n in conn):raise ValueError('Invalid connectivity for element %s'%label)
        key=tuple(sorted(conn))
        if key in connectivity_seen:raise ValueError('Duplicate coincident element connectivity')
        connectivity_seen.add(key);labels.add(label);element_lookup[label]=e
        centers[label]=_center([nodes[n] for n in conn])
        for n in conn:incident[n].append(label)
        for face in local:
            ordered=tuple(conn[j] for j in face);facets[tuple(sorted(ordered))].append((label,ordered))
        if progress:progress('mesh_topology',i+1,len(elements),'Finding shared mesh facets')
    if len(dimensions)!=1:raise ValueError('Do not mix 2D and 3D solid elements')
    dimension=dimensions.pop()
    if dimension==2 and any(abs(p[2])>1e-10 for p in nodes.values()):raise ValueError('2D cohesive insertion requires an XY planar mesh at Z=0')
    if any(len(v)>2 for v in facets.values()):raise ValueError('Nonmanifold mesh: a facet has more than two owners')
    internal={k:v for k,v in facets.items() if len(v)==2}
    if not internal:raise ValueError('No conforming internal mesh facets were found')
    owners={}
    if scope=='Grain boundaries':
        for name,members in (groups or {}).items():
            for label in members:
                if label not in labels:raise ValueError('Grain set contains an unknown element')
                if label in owners and owners[label]!=name:raise ValueError('Grain sets overlap at element %s'%label)
                owners[label]=name
        if set(owners)!=labels:raise ValueError('Grain sets must cover every solid element exactly once. Use Grain_* sets or select All internal faces.')
    if scope=='Selected node sets' and not node_sets:raise ValueError('Select at least one nonempty mesh node set')
    selected={}
    for key,records in internal.items():
        a,b=records[0][0],records[1][0]
        tags=[]
        if scope=='All internal faces':tags=['ALL_INTERNAL']
        elif scope=='Grain boundaries' and owners[a]!=owners[b]:tags=sorted((owners[a],owners[b]))
        elif scope=='Selected node sets':tags=sorted(name for name,members in node_sets.items() if all(n in members for n in key))
        if tags:selected[key]=tags
    if not selected:raise ValueError('No internal facets match the selected scope')
    # A disjoint-set forest for the element star of each source node.
    parents={n:{label:label for label in sorted(es)} for n,es in incident.items()}
    def root(parent,x):
        while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
        return x
    for key,records in internal.items():
        if key in selected:continue
        a,b=records[0][0],records[1][0]
        for n in key:
            parent=parents[n];ra,rb=root(parent,a),root(parent,b)
            if ra!=rb:parent[max(ra,rb)]=min(ra,rb)
    new_nodes=dict(nodes);copies={n:[n] for n in nodes};mapping={};next_label=max(nodes)+1
    for i,n in enumerate(sorted(parents)):
        components=defaultdict(list);parent=parents[n]
        for e in sorted(parent):components[root(parent,e)].append(e)
        for j,component in enumerate(sorted(components.values(),key=lambda c:c[0])):
            label=n if j==0 else next_label
            if j:next_label+=1;new_nodes[label]=nodes[n];copies[n].append(label)
            for e in component:mapping[(e,n)]=label
        if progress:progress('mesh_split',i+1,len(parents),'Separating interface nodes without moving them')
    solids=[dict(e,connectivity=tuple(mapping[(e['label'],n)] for n in e['connectivity'])) for e in elements]
    cohesive=[];next_element=max(labels)+1;shared_tip_pairs=0
    for key in sorted(selected):
        records=sorted(internal[key],key=lambda r:r[0]);a,face=records[0];b=records[1][0]
        face=list(face);direction=_sub(centers[b],centers[a]);n=normal([nodes[v] for v in face],dimension)
        magnitude=math.sqrt(_dot(n,n))
        if magnitude==0 or abs(_dot(n,direction))<=magnitude*math.sqrt(_dot(direction,direction))*1e-12:
            raise ValueError('Degenerate or ambiguous mesh facet orientation')
        if _dot(n,direction)<0:
            face.reverse()
            n=normal([nodes[v] for v in face],dimension)
            magnitude=math.sqrt(_dot(n,n))
        side_a=tuple(mapping[(a,v)] for v in face);side_b=tuple(mapping[(b,v)] for v in face)
        if side_a==side_b:raise ValueError('Selected facets do not separate the mesh. Extend the interface selection so that it can open.')
        shared_tip_pairs+=sum(x==y for x,y in zip(side_a,side_b))
        kind='COH2D4' if dimension==2 else 'COH3D6' if len(face)==3 else 'COH3D8'
        conn=side_a+tuple(reversed(side_b)) if dimension==2 else side_a+side_b
        cohesive.append({'label':next_element,'type':kind,'connectivity':conn,'owners':(a,b),
            'source_nodes':tuple(face),'tags':selected[key],'normal':tuple(x/magnitude for x in n)})
        next_element+=1
    # Verify all unselected facets remain connected, and every inserted pair is
    # exactly coincident and follows the same source-node correspondence.
    for key,records in internal.items():
        if key not in selected:
            a,b=records[0][0],records[1][0]
            if any(mapping[(a,n)]!=mapping[(b,n)] for n in key):raise ValueError('Insertion split an unselected facet')
    for c in cohesive:
        conn=c['connectivity'];count=len(conn)//2
        other=tuple(reversed(conn[count:])) if dimension==2 else conn[count:]
        if any(new_nodes[a]!=new_nodes[b] for a,b in zip(conn[:count],other)):raise ValueError('Cohesive node pairs are not coincident')
        # Verify the actual Abaqus bottom/top ordering, including after node splitting.
        bottom = [new_nodes[v] for v in conn[:count]]
        first, second = c['owners']
        oriented = normal(bottom, dimension)
        if _dot(oriented, _sub(centers[second], centers[first])) <= 0:
            raise ValueError('Reversed cohesive connectivity at element %s' % c['label'])
        for owner, side in ((first, conn[:count]), (second, other)):
            if tuple(mapping[owner,v] for v in c['source_nodes']) != side:
                raise ValueError('Cohesive side does not belong to its solid')
    return {'dimension':dimension,'nodes':new_nodes,'solids':solids,'cohesive':cohesive,'node_copies':copies,
        'report':{'status':'cohesive_mesh_verified','scope':scope,'source_nodes':len(nodes),'result_nodes':len(new_nodes),
            'duplicated_nodes':len(new_nodes)-len(nodes),'solid_elements':len(elements),'cohesive_elements':len(cohesive),
            'cohesive_types':sorted(set(c['type'] for c in cohesive)),'internal_facets':len(internal),
            'selected_facets':len(selected),'geometric_thickness':0.,'coincident_pair_errors':0,'orientations_verified':len(cohesive),
            'shared_crack_tip_node_pairs':shared_tip_pairs}}


def write_inp(path,part_name,result,element_sets=None,node_sets=None):
    def block(stream,values):
        values=sorted(set(values))
        for i in range(0,len(values),16):stream.write(', '.join(str(x) for x in values[i:i+16])+'\n')
    for name in [part_name]+list(element_sets or {})+list(node_sets or {}):
        if any(c in name for c in ',\r\n*"'):raise ValueError('Set and Part names must not contain input-file separators')
    with open(path,'w') as f:
        f.write('*Heading\n** GrainGen: zero geometric thickness, coincident node pairs\n*Part, name="%s"\n*Node\n'%part_name)
        for label,p in sorted(result['nodes'].items()):f.write('%d, %.17g, %.17g, %.17g\n'%((label,)+p))
        for family,elems in [('BULK',result['solids']),('COHESIVE',result['cohesive'])]:
            for kind in sorted(set(e['type'] for e in elems)):
                f.write('*Element, type=%s\n'%kind)
                for e in elems:
                    if e['type']==kind:f.write('%d, %s\n'%(e['label'],', '.join(str(n) for n in e['connectivity'])))
            f.write('*Elset, elset=VP_%s\n'%family);block(f,[e['label'] for e in elems])
        for name,labels in sorted((element_sets or {}).items()):
            if labels:f.write('*Elset, elset="%s"\n'%name);block(f,labels)
        for name,labels in sorted((node_sets or {}).items()):
            mapped=[copy for n in labels for copy in result['node_copies'].get(n,[])]
            if mapped:f.write('*Nset, nset="%s"\n'%name);block(f,mapped)
        f.write('*End Part\n')
