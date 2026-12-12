"""CAE geometry controller; numerical generation can run in an external worker."""
from __future__ import print_function
import json
import os
import time
from core.generator import generate
from core.export import export_result,export_obj,export_svg
from core.progress import tracked_run


@tracked_run
def run(model_name,part_name,mode='2D',create_copy=True,count=20,seed=42,
        characteristic=1.0,size_json='{"type":"constant","value":1}',
        morphology_json='{"type":"constant","value":0.8}',tolerance=0.02,
        max_iterations=8,partitions=True,create_sets=True,output_prefix='',mesh=False,mesh_size=1.0,
        coefficients_json='[1,1,0.01]',sphericity_json='',shape_tolerance=0.02,
        cleanup=False,minimum_edge=0.0,minimum_face=0.0,
        cleanup_relative_edge=0.25,cleanup_passes=2,cleanup_flatness=20.0,
        engine_mode='External',engine_python='',engine_timeout=3600.0,show_progress=True,progress=None,geometry_backend='Auto',
        workflow='Generate grains',cohesive=False,cohesive_scope='Grain boundaries',cohesive_node_sets='',
        cohesive_section='',cohesive_suffix='_Cohesive',face_quality=0.0,show_summary=False,check_increment=True,regularization_json=''):
    started=time.perf_counter()
    from abaqus import mdb,session
    if workflow not in ('Generate grains','Cohesive mesh'):raise ValueError('Select Generate grains or Cohesive mesh')
    if workflow=='Cohesive mesh':
        from vp_abaqus.cohesive import apply as insert_cohesive
        model=mdb.models[model_name];source=model.parts[part_name]
        part,report=insert_cohesive(model,source,cohesive_scope,cohesive_node_sets,cohesive_section,
            cohesive_suffix,output_prefix,progress)
        if session.currentViewportName:session.viewports[session.currentViewportName].setValues(displayedObject=part)
        from vp_abaqus.stable_increment import check
        from core.stable_increment import format_increment
        if check_increment:
            stage=time.perf_counter()
            report['stable_time_increment']=check(model,part,report,progress)
            report['timings_seconds']['data_check']=time.perf_counter()-stage
        else:
            report['stable_time_increment']={'status':'disabled'}
        report['timings_seconds']['total']=time.perf_counter()-started
        report['workflow']='Cohesive mesh';report['abaqus_status']='cohesive_mesh_verified'
        if progress:report['progress_file']=progress.path
        with open(report['input_file']+'.report.json','w') as stream:json.dump(report,stream,indent=2)
        print('GrainGen: '+json.dumps(report,sort_keys=True))
        message=format_increment(report)
        print(message)
        if show_summary and session.attachedToGui:
            from core.summary import show_window
            show_window(message,engine_python,'Cohesive mesh')
        return {'report':report,'mesh_output_part':part.name}
    if cohesive and (not mesh or not partitions):raise ValueError('Cohesive insertion after generation requires geometric partitions and mesh generation')
    if cohesive and cohesive_scope=='Grain boundaries' and not create_sets:raise ValueError('Create grain sets is required for intergranular cohesive insertion')
    from vp_abaqus import adapter2d,adapter3d
    adapter=adapter2d if mode=='2D' else adapter3d if mode=='3D' else None
    if adapter is None: raise ValueError('Mode must be 2D or 3D')
    if mesh and (not partitions or mesh_size<=0): raise ValueError('Meshing requires partitions and positive mesh size')
    if cleanup and (not partitions or not create_copy): raise ValueError('Cleanup requires geometric partitions and Create a copy enabled')
    if geometry_backend not in ('Auto','Native','STEP'):raise ValueError('Select Auto, Native or STEP geometry construction')
    if geometry_backend=='STEP' and (mode!='3D' or not create_copy or not partitions):raise ValueError('STEP construction requires 3D geometric partitions and Create a copy')
    if not minimum_edge>=0 or not minimum_face>=0: raise ValueError('Cleanup thresholds must be nonnegative')
    model=mdb.models[model_name]; original=model.parts[part_name]
    if progress:progress('reading_domain',detail='Reading '+part_name)
    domain=adapter.read_domain(original)
    if hasattr(domain,'crop_info') and partitions and not create_copy:
        raise ValueError('Cropping non-block solids creates a new Part. Enable Create a copy of the original Part.')
    stage=time.perf_counter()
    parameters={'count':count,'size':json.loads(size_json),
        'morphology':json.loads(morphology_json) if morphology_json.strip() else None,
        'face_quality':face_quality,'seed':seed,'characteristic':characteristic,'tolerance':tolerance,'max_iterations':max_iterations,
        'coefficients':json.loads(coefficients_json),
        'sphericity':json.loads(sphericity_json) if sphericity_json.strip() else None,'shape_tolerance':shape_tolerance}
    if regularization_json:
        from core.grain_quality import settings
        parameters['regularization']=settings(json.loads(regularization_json),domain.dimension)
        if face_quality or cleanup:
            raise ValueError('Use regularization or legacy Face Quality / cleanup parameters separately')
    if engine_mode=='External':
        from engine.controller import generate_external
        result=generate_external(domain,parameters,engine_python,engine_timeout,progress=progress)
    elif engine_mode=='Built-in':
        result=generate(domain,progress=progress,**parameters)
        result['report']['engine']={'mode':'built-in','backend':'Python reference','pid':os.getpid()}
    else: raise ValueError('Engine must be External or Built-in')
    timings={'generation':time.perf_counter()-stage,'copy':0.0,'abaqus_partition_and_sets':0.0,'mesh':0.0}
    result['report']['timings_seconds']=timings
    if progress:result['report']['progress_file']=progress.path
    if progress and progress.viewer is not None:
        result['report']['progress_viewer_pid']=progress.viewer.pid
        result['report']['progress_viewer_running']=progress.viewer.poll() is None
    if hasattr(domain,'crop_info'):
        result['report']['covering_domain']=domain.crop_info
        result['report']['requested_size_tolerance']=tolerance
        result['report']['generation_scope']='covering_box; crop is applied only when partitions are enabled'
    use_step=partitions and mode=='3D' and create_copy and (geometry_backend=='STEP' or (geometry_backend=='Auto' and len(result['cells'])>=100))
    result['report']['geometry_backend']='STEP' if use_step else 'Native'
    if use_step:
        if progress:progress('external_geometry',detail='Building the full shared geometry outside Abaqus')
        from engine.geometry_controller import build_geometry
        stage=time.perf_counter();build_geometry(domain,result,engine_python,engine_timeout,progress)
        timings['external_geometry']=time.perf_counter()-stage
    part=original
    try:
        if partitions:
            if create_copy:
                if progress:progress('copy',detail='Creating a copy of the source Part')
                stage=time.perf_counter()
                name=part_name+'_Voronoi'; suffix=1
                while name in model.parts:
                    name=part_name+'_Voronoi_%d'%suffix; suffix+=1
                part=model.Part(name=name,objectToCopy=original)
                timings['copy']=time.perf_counter()-stage
            stage=time.perf_counter()
            part=adapter.apply(model,part,domain,result,create_sets,progress=progress)
            timings['abaqus_partition_and_sets']=time.perf_counter()-stage
            if 'regularization' in result['report']:
                from vp_abaqus.regularization import finish
                stage=time.perf_counter()
                finish(part,result,domain,create_copy,progress)
                result['report']['size_converged']=result['report']['size_relative_rms']<=tolerance
                timings['geometry_check']=time.perf_counter()-stage
            if face_quality:
                from core.face_quality import quality_limit
                quality = result['report']['face_quality']
                limit = quality_limit(result['dimension'],result['report']['generated_measure'],
                                      len(result['cells']),face_quality)
                quality['final_limit'] = limit
                if mode == '3D':
                    minimum_face = max(minimum_face,limit) if cleanup else limit
                else:
                    minimum_edge = max(minimum_edge,limit) if cleanup else limit
            if cleanup or (face_quality and create_copy):
                if progress:progress('cleanup',detail='Checking small faces and edges; unsafe repairs are rolled back')
                from vp_abaqus.cleanup import clean
                stage=time.perf_counter()
                clean(part,result,domain.scale,minimum_edge,minimum_face,
                      relative_edge=cleanup_relative_edge,max_passes=cleanup_passes,max_flatness=cleanup_flatness,
                      quality_only=not cleanup,max_attempts=64 if cleanup else 8)
                result['report']['size_converged']=result['report']['size_relative_rms']<=tolerance
                timings['cleanup']=time.perf_counter()-stage
            if face_quality:
                entities = part.faces if mode == '3D' else part.edges
                quality['remaining'] = sum(entity.getSize(printResults=False) < limit for entity in entities)
            if mesh:
                if progress:progress('mesh',detail='Generating the native finite-element mesh')
                stage=time.perf_counter()
                if mode=='3D':
                    from abaqusConstants import TET,FREE
                    part.setMeshControls(regions=part.cells[:],elemShape=TET,technique=FREE)
                part.seedPart(size=mesh_size); part.generateMesh()
                timings['mesh']=time.perf_counter()-stage
            display_part=part
            if cohesive:
                from vp_abaqus.cohesive import apply as insert_cohesive
                stage=time.perf_counter()
                display_part,cohesive_report=insert_cohesive(model,part,cohesive_scope,cohesive_node_sets,
                    cohesive_section,cohesive_suffix,output_prefix,progress)
                result['report']['cohesive_mesh']=cohesive_report
                timings['cohesive']=time.perf_counter()-stage
            if session.currentViewportName:
                viewport=session.viewports[session.currentViewportName]
                viewport.setValues(displayedObject=display_part)
                if mode=='3D' and 'Iso' in session.views:
                    viewport.view.setValues(session.views['Iso'])
                    viewport.view.fitView()
    except Exception as error:
        result['report']['failure_message']=str(error)
        if output_prefix: export_result(os.path.abspath(os.path.expanduser(output_prefix)),result)
        raise
    from core.summary import summarize, format_summary
    summary = summarize(result, part.name if partitions else 'Uncropped sample')
    result['report']['grain_summary'] = summary
    if output_prefix:
        if progress:progress('export',detail='Writing geometry and grain statistics')
        stage=time.perf_counter()
        prefix=os.path.abspath(os.path.expanduser(output_prefix))
        export_result(prefix,result)
        cleaned=bool(result['report'].get('cleanup',{}).get('accepted_operations'))
        if cleaned or (mode=='3D' and hasattr(domain,'crop_info') and partitions):
            part.writeStepFile(fileName=prefix+'.step')
        elif mode=='3D': export_obj(prefix+'.obj',result['cells'])
        else: export_svg(prefix+'.svg',domain,result['cells'])
        timings['export']=time.perf_counter()-stage
    timings['total']=time.perf_counter()-started
    if output_prefix:
        # Refresh the report after export so it includes every phase duration.
        with open(prefix+'.log','w') as stream: json.dump(result['report'],stream,indent=2)
    print('GrainGen: '+json.dumps(result['report'],sort_keys=True))
    message = format_summary(summary)
    print(message)
    if show_summary and session.attachedToGui:
        from core.summary import show_window
        show_window(message, engine_python)
    return result
