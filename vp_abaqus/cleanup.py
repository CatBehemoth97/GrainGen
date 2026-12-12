"""Conservative native small-entity cleanup, with feature-level rollback."""
import math
import uuid
from core.regularization import small_edge_threshold,normal_spread_degrees


def sequence(array,indices):
    words=[0]*(max(indices)//32+1)
    for i in indices: words[i//32]|=1<<(i%32)
    return array.getSequenceFromMask(mask=('['+' '.join('#%x'%word for word in words)+' ]',))


def detect(part,minimum_edge,minimum_face):
    return {'edges':[(e.index,e.getSize(printResults=False)) for e in part.edges if e.getSize(printResults=False)<minimum_edge],
            'faces':[(f.index,f.getSize(printResults=False)) for f in part.faces if f.getSize(printResults=False)<minimum_face]}


def _snapshot(part,names,dimension):
    groups=[]; measures=[]; owners={}
    for i,name in enumerate(names):
        region=part.sets[name].cells if dimension==3 else part.sets[name].faces
        indices=[entity.index for entity in region]
        if not indices: raise ValueError('Cleanup removed a grain')
        for index in indices:
            if index in owners: raise ValueError('Cleanup made grain assignments overlap')
            owners[index]=i
        groups.append(indices)
        measure=part.getVolume(cells=region,relativeAccuracy=1e-9) if dimension==3 else part.getArea(faces=region,relativeAccuracy=1e-9)
        if measure<=0: raise ValueError('Cleanup produced a degenerate grain')
        measures.append(measure)
    expected=len(part.cells) if dimension==3 else len(part.faces)
    if len(owners)!=expected: raise ValueError('Cleanup left unmapped geometric regions')
    array=part.cells if dimension==3 else part.faces
    # In addition to volume and bounding box, guard exterior area/perimeter.
    boundary = part.faces if dimension==3 else part.edges
    exterior = sum(e.getSize(printResults=False) for e in boundary
                   if len(e.getCells() if dimension==3 else e.getFaces())==1)
    return {'exterior':exterior,'groups':groups,'measures':measures,'total':sum(measures),'owners':owners,'bounds':array.getBoundingBox(),
            'region_count':expected}


def _guard(before,after,scale,volume_limit=.005):
    if after['region_count']!=before['region_count']: raise ValueError('Operation would change the geometric grain/fragment count')
    if any(len(a)!=len(b) for a,b in zip(before['groups'],after['groups'])): raise ValueError('Operation would change a grain fragment count')
    if abs(after['total']-before['total'])>before['total']*1e-6: raise ValueError('Operation would change total measure beyond 1e-6 relative')
    if 'exterior' in before and abs(after['exterior']-before['exterior'])>before['exterior']*1.e-6:
        raise ValueError('Operation would change the exterior area or perimeter')
    if any(abs(a-b)>a*(volume_limit+1.e-10) for a,b in zip(before['measures'],after['measures'])): raise ValueError('Operation would change grain measure beyond %.5g%%' % (volume_limit*100))
    if any(abs(after['bounds'][side][k]-before['bounds'][side][k])>scale*1e-6 for side in ('low','high') for k in range(3)):
        raise ValueError('Operation would change exterior bounds')


def _internal_flatness(part):
    worst=0.0
    for face in part.faces:
        if len(face.getCells())!=2: continue  # Original curved exterior is intentional.
        normals=[face.getNormal(point=face.pointOn[0])]
        for i in face.getVertices(): normals.append(face.getNormal(point=part.vertices[i].pointOn[0]))
        worst=max(worst,normal_spread_degrees(normals))
    return worst


def _refresh(part,result,state):
    dimension=result['dimension']; grains=result['cells']; owners=state['owners']
    surfaces=[0.0]*len(grains); neighbors=[set() for _ in grains]
    entities=part.faces if dimension==3 else part.edges
    for entity in entities:
        native=entity.getCells() if dimension==3 else entity.getFaces()
        ids=set(owners[i] for i in native if i in owners)
        if not ids or (len(native)==2 and len(ids)==1): continue
        measure=part.getArea(faces=part.faces[entity.index:entity.index+1],relativeAccuracy=1e-8) if dimension==3 else entity.getSize(printResults=False)
        for i in ids: surfaces[i]+=measure; neighbors[i].update(ids-{i})
    for i,grain in enumerate(grains):
        grain['pre_cleanup_measure']=grain['measure']
        if dimension==3: grain['pre_cleanup_sphericity']=grain['sphericity']
        else: grain['pre_cleanup_circularity']=grain['circularity']
        if grain.get('geometry'): grain['pre_cleanup_geometry']=grain['geometry']
        grain['geometry']=[]; grain['edges']=[]
        grain['measure']=state['measures'][i]
        grain['neighbors']=sorted(grains[j]['id'] for j in neighbors[i])
        if dimension==3:
            volume=grain['measure']; area=surfaces[i]
            grain.update({'abaqus_volume':volume,'surface':area,'diameter':(6*volume/math.pi)**(1/3),
                          'sphericity':math.pi**(1/3)*(6*volume)**(2/3)/area,'native_cell_indices':state['groups'][i]})
        else:
            area=grain['measure']; perimeter=surfaces[i]
            grain.update({'perimeter':perimeter,'diameter':2*math.sqrt(area/math.pi),
                          'circularity':4*math.pi*area/perimeter**2,'native_face_indices':state['groups'][i]})
    report=result['report']
    report['generated_measure']=state['total']
    report['conservation_relative_error']=abs(state['total']-report['domain_measure'])/report['domain_measure']
    report['size_relative_rms']=math.sqrt(sum(((g['measure']-t)/t)**2 for g,t in zip(grains,result['targets']['measures']))/len(grains))
    if dimension==3 and result.get('sphericities') is not None:
        from core.sphericity import rms
        report['sphericity_rms']=rms(grains,result['sphericities'])
        report['sphericity_fit_converged']=report['sphericity_rms']<=report.get('requested_shape_tolerance',0.02)
    if dimension==2 and result.get('circularities') is not None:
        report['circularity_rms']=math.sqrt(sum((g['circularity']-t)**2 for g,t in zip(grains,result['circularities']))/len(grains))
    report['geometry_export_note']='Exact cleaned geometry is STEP; pre_cleanup_geometry/covering_geometry describe earlier polygons.'
    report['power_validation_scope']='before_cleanup; native repair can slightly change power interfaces'
    report['abaqus_face_count']=len(part.faces)
    if dimension==3: report['abaqus_total_volume']=state['total']


def clean(part,result,scale,minimum_edge=0.0,minimum_face=0.0,max_attempts=64,relative_edge=0.25,max_passes=2,max_flatness=20.0,quality_only=False,reg_limits=None,volume_limit=.005):
    import part as part_module
    dimension=result['dimension']
    if any(not 0<=x<float('inf') for x in (minimum_edge,minimum_face)): raise ValueError('Cleanup thresholds must be finite and nonnegative')
    if not 0<relative_edge<float('inf') or int(max_passes)!=max_passes or not 1<=max_passes<=10 or not 0<=max_flatness<=90:
        raise ValueError('Invalid regularization controls')
    edge_threshold=minimum_edge or small_edge_threshold(dimension,result['report']['generated_measure'],len(result['cells']),relative_edge)
    face_threshold=minimum_face or edge_threshold**2*0.1
    if reg_limits is not None:
        from vp_abaqus.regularization import inspect_geometry,check_repair
        edge_threshold=reg_limits['edge']
        face_threshold=reg_limits['area']
        quality_state=result['report']['regularization']['cad_before_repair']
    if quality_only:
        if dimension == 3:
            edge_threshold = 0.0
        else:
            face_threshold = 0.0
    initial=detect(part,edge_threshold,face_threshold)
    report={'method':'grain_relative_criteria_with_native_Abaqus_repair','relative_edge':relative_edge,
            'maximum_passes':max_passes,'maximum_internal_flatness_degrees':max_flatness,
            'minimum_edge_length':edge_threshold,'minimum_face_area':face_threshold,
            'before':{'short_edges':len(initial['edges']),'small_faces':len(initial['faces'])},
            'attempts':0,'accepted_operations':0,'rolled_back_operations':0,'diagnostics':[]}
    if reg_limits is not None:
        report.pop('relative_edge')
        report['method']='regularization_with_guarded_native_repair'
        report['maximum_grain_measure_change_allowed']=volume_limit
    result['report']['cleanup']=report
    if not initial['edges'] and not initial['faces']:
        report['after']=dict(report['before']); report['status']='nothing_to_clean'; return report
    prefix='VPclean_'+uuid.uuid4().hex[:8]; names=[]
    try:
        for i,grain in enumerate(result['cells']):
            name=prefix+'_%d'%i; names.append(name)
            key='native_cell_indices' if dimension==3 else 'native_face_indices'
            region=sequence(part.cells if dimension==3 else part.faces,grain[key])
            if dimension==3: part.Set(name=name,cells=region)
            else: part.Set(name=name,faces=region)
        baseline=_snapshot(part,names,dimension); attempted=set(); pass_index=1; accepted_at_start=0
        report['passes_completed']=0
        while report['attempts']<max_attempts and pass_index<=max_passes:
            pending=detect(part,edge_threshold,face_threshold)
            candidates=[('edge',i,v) for i,v in sorted(pending['edges'],key=lambda item:item[1])]
            if dimension==3: candidates += [('face',i,v) for i,v in sorted(pending['faces'],key=lambda item:item[1])]
            selected=None
            for kind,index,value in candidates:
                entity=(part.edges if kind=='edge' else part.faces)[index]
                signature=(kind,tuple(round(x/scale,10) for x in entity.pointOn[0]),round(value/(scale if kind=='edge' else scale**2),12))
                if signature not in attempted: selected=(kind,index,signature); break
            if selected is None:
                report['passes_completed']=pass_index
                if report['accepted_operations']==accepted_at_start: break
                pass_index+=1; accepted_at_start=report['accepted_operations']; attempted.clear()
                continue
            kind,index,signature=selected; attempted.add(signature); report['attempts']+=1
            point=tuple((part.edges if kind=='edge' else part.faces)[index].pointOn[0])
            methods=('redundant','repair') if kind=='edge' else ('repair',)
            for method in methods:
                features=set(part.features.keys())
                before_counts=(len(part.edges),len(part.faces))
                try:
                    if kind=='edge':
                        entity=part.edges.findAt(coordinates=point,printWarning=False)
                        if entity is None or entity.getSize(printResults=False)>=edge_threshold: raise ValueError('Candidate edge changed during rollback')
                        if method=='redundant': part.RemoveRedundantEntities(edgeList=(entity,),removeEdgeVertices=True)
                        else: part.RepairSmallEdges(edgeList=(entity,),toleranceChecks=True)
                    else:
                        entity=part.faces.findAt(coordinates=point,printWarning=False)
                        if entity is None or entity.getSize(printResults=False)>=face_threshold: raise ValueError('Candidate face changed during rollback')
                        part.RepairSmallFaces(faceList=(entity,),toleranceChecks=True)
                    state=_snapshot(part,names,dimension); _guard(baseline,state,scale,volume_limit)
                    flatness=_internal_flatness(part) if dimension==3 else 0
                    if flatness>max_flatness+1e-6: raise ValueError('Internal face flatness fault exceeds the permitted angle')
                    after=detect(part,edge_threshold,face_threshold)
                    if quality_only and len(after['faces'])+len(after['edges']) >= len(candidates):
                        raise ValueError('Repair did not reduce the count below the Face Quality limit')
                    if before_counts==(len(part.edges),len(part.faces)) and len(after['edges'])+len(after['faces'])>=len(pending['edges'])+len(pending['faces']):
                        raise ValueError('Operation did not reduce small geometry')
                    if reg_limits is not None:
                        updated=inspect_geometry(part,dimension,reg_limits,scale)
                        check_repair(quality_state,updated,reg_limits)
                        quality_state=updated
                    report['accepted_operations']+=1
                    report['diagnostics'].append({'pass':pass_index,'entity':kind,'index_before':index,'point':point,'method':method,'status':'accepted','internal_flatness_degrees':flatness})
                    break
                except Exception as error:
                    added=tuple(name for name in part.features.keys() if name not in features)
                    if added:
                        part.deleteFeatures(featureNames=added)
                        report['rolled_back_operations']+=1
                    # A failed repair must not leave a modified/unmapped Part.
                    _guard(baseline,_snapshot(part,names,dimension),scale,volume_limit)
                    report['diagnostics'].append({'pass':pass_index,'entity':kind,'index_before':index,'point':point,'method':method,'status':'skipped','reason':str(error)})
        final=_snapshot(part,names,dimension); _guard(baseline,final,scale,volume_limit)
        report['attempt_limit_reached']=report['attempts']>=max_attempts
        if report['accepted_operations']: _refresh(part,result,final)
        remaining=detect(part,edge_threshold,face_threshold)
        report['after']={'short_edges':len(remaining['edges']),'small_faces':len(remaining['faces'])}
        report['remaining']={'edges':[{'index':i,'length':v} for i,v in remaining['edges']],
                             'faces':[{'index':i,'area':v} for i,v in remaining['faces']]}
        report['status']=('partially_cleaned' if remaining['edges'] or remaining['faces'] else 'cleaned') if report['accepted_operations'] else 'no_safe_change'
        if dimension==2: report['protected_2d_grain_faces']=[i for i,v in remaining['faces']]
        report['volume_or_area_change_relative']=(final['total']-baseline['total'])/baseline['total']
        report['maximum_grain_measure_change_relative']=max(abs(a-b)/a for a,b in zip(baseline['measures'],final['measures']))
        result['report']['minimum_edge_length']=min([e.getSize(printResults=False) for e in part.edges] or [0])
        return report
    finally:
        for name in names:
            if name in part.sets: del part.sets[name]
