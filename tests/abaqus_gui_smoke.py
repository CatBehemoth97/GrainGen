# -*- coding: utf-8 -*-
"""Run from root: abaqus cae guiTester=tests/abaqus_gui_smoke.py noStartupDialog"""
import os
import sys
import json
import traceback
import time
sys.path.insert(0,os.getcwd())
report={'status':'started'}
try:
    from abaqusGui import getAFXApp,sendCommand,MKUINT,SEL_COMMAND
    sendCommand("""from abaqus import mdb
from abaqusConstants import TWO_D_PLANAR,THREE_D,DEFORMABLE_BODY
import part
model=mdb.Model(name='PreviewTest')
sketch=model.ConstrainedSketch(name='profile',sheetSize=20)
sketch.rectangle(point1=(-2,1),point2=(7,5))
source=model.Part(name='Rectangle',dimensionality=TWO_D_PLANAR,type=DEFORMABLE_BODY)
source.BaseShell(sketch=sketch)
source=model.Part(name='Block',dimensionality=THREE_D,type=DEFORMABLE_BODY)
source.BaseSolidExtrude(sketch=sketch,depth=7)
ring=model.ConstrainedSketch(name='ring',sheetSize=20)
ring.CircleByCenterPerimeter(center=(3,2),point1=(6,2))
ring.CircleByCenterPerimeter(center=(3,2),point1=(4,2))
source=model.Part(name='Tube',dimensionality=THREE_D,type=DEFORMABLE_BODY)
source.BaseSolidExtrude(sketch=ring,depth=7)
""")
    until=time.monotonic()+3
    while time.monotonic()<until:
        getAFXApp().runWhileEvents()
        time.sleep(.02)
    from abaqusGui import FXObject, FXMAPFUNC, SEL_TIMEOUT
    class Heartbeat(FXObject):
        def __init__(self):
            FXObject.__init__(self)
            FXMAPFUNC(self,SEL_TIMEOUT,1,Heartbeat.tick)
            self.timer=getAFXApp().addTimeout(50,self,1)
        def tick(self,sender,selector,data):
            self.timer=getAFXApp().addTimeout(50,self,1)
            return 1
    heartbeat=Heartbeat()
    from gui.main_form import VoronoiForm
    from gui.main_dialog import VoronoiDialog
    form=VoronoiForm(getAFXApp().getAFXMainWindow().getPluginToolset())
    assert form.engine_mode.getValue()=='External'
    assert form.geometry_backend.getValue()=='Auto'
    assert form.show_progress.getValue()
    form.model.setValue('PreviewTest');form.part.setValue('Rectangle')
    dialog=VoronoiDialog(form)
    dialog.create()
    dialog.show()
    dialog.processUpdates()
    def wait_preview(expected):
        until=time.monotonic()+25
        while dialog.pending_snapshot is not None and time.monotonic()<until:
            getAFXApp().runOneEvent()
        status=dialog.diagram_status.getText()
        assert dialog.diagram_icon is not None and expected in status,status
        return status

    def click_preview():
        dialog.handle(dialog.preview_button,MKUINT(dialog.ID_PART_PREVIEW,SEL_COMMAND),None)

    report['drawing_status']=wait_preview('100 grains')
    assert dialog.preview_source is None and dialog.part_request is None
    click_preview()
    report['planar_part']=wait_preview('20 grains')
    assert dialog.part_request and dialog.preview_source
    form.manual_count.setValue('17')
    dialog.processUpdates()
    report['count_reset']=wait_preview('100 grains')
    assert dialog.part_request is None and dialog.preview_source is None
    assert form.grain_count()==17
    report['initial_drawing']=True
    report['automatic_timer_update']=True
    checked=[]
    for fields in (form.diameter_fields,form.circularity_fields):
        for kind,label in fields.choices:
            if kind=='empirical': continue
            fields.kind.setValue(label)
            dialog.processUpdates()
            assert fields.collect()['type']==kind
            checked.append(('circularity' if fields.morphology else 'diameter',kind))
    form.diameter_fields.kind.setValue('Weibull')
    form.circularity_fields.kind.setValue('Weibull')
    dialog.processUpdates(); dialog.processUpdates()
    assert dialog.last_snapshot is not None
    assert form.doCustomChecks()
    assert json.loads(form.size.getValue())['type']=='weibull'
    assert json.loads(form.morph.getValue())['type']=='weibull'
    report['selectors']=checked
    report['weibull_payload']=True
    form.part.setValue('Block'); form.mode.setValue('3D'); form.manual_count.setValue('8')
    for kind,label in form.sphericity_fields.choices:
        if kind=='empirical': continue
        form.sphericity_fields.kind.setValue(label)
        dialog.processUpdates()
        assert form.sphericity_fields.collect()['type']==kind
    form.sphericity_fields.kind.setValue('Weibull')
    dialog.processUpdates(); dialog.processUpdates()
    report['solid_sample']=wait_preview('100 grains')
    assert 'sphericity' in report['solid_sample'] and dialog.preview_source is None
    click_preview()
    report['solid_preview']=wait_preview('8 grains')
    form.part.setValue('Tube');dialog.processUpdates()
    wait_preview('100 grains')
    assert dialog.preview_source is None
    click_preview()
    report['tube_preview']=wait_preview('8 grains before cropping')
    click_preview()
    wait_preview('100 grains')
    assert dialog.part_request is None and dialog.preview_source is None
    click_preview()
    form.seed.setValue(88)
    dialog.processUpdates()
    wait_preview('100 grains')
    assert dialog.part_request is None and dialog.preview_source is None
    assert form.regularization()['area']==1.0
    form.reg_mode.setValue('Absolute')
    form.reg_absolute['edge'].setValue('0.035')
    form.advanced_cleanup.setValue(True)
    dialog.processUpdates()
    assert form.doCustomChecks()
    assert json.loads(form.reg_json.getValue())['edge']==.035
    form.reg_enabled.setValue(False)
    dialog.processUpdates()
    assert form.doCustomChecks() and form.reg_json.getValue()==''
    form.reg_enabled.setValue(True)
    form.reg_mode.setValue('Relative')
    dialog.processUpdates()
    assert form.regularization()['edge']==10.
    assert form.doCustomChecks()
    assert form.morph.getValue()==''
    assert json.loads(form.sphericity.getValue())['type']=='weibull'
    form.reg_repair.setValue(True)
    assert form.doCustomChecks()
    assert form.reg_repair.getValue()
    assert form.partitions.getValue()
    report['3d_drawing_and_payload']=True
    report['sphericity_distributions_and_cleanup_controls']=True
    form.engine_mode.setValue('Built-in'); dialog.processUpdates()
    assert form.doCustomChecks()
    form.engine_mode.setValue('External'); dialog.processUpdates()
    assert form.doCustomChecks()
    report['external_engine_controls']=True
    form.geometry_backend.setValue('STEP')
    assert form.doCustomChecks()
    form.geometry_backend.setValue('Auto')
    report['step_geometry_and_progress_controls']=True
    form.workflow.setValue('Cohesive mesh');dialog.processUpdates()
    assert form.doCustomChecks()
    assert dialog.getActionButton(dialog.ID_CLICKED_OK).getText()=='Insert cohesive elements'
    form.cohesive_scope.setValue('All internal faces');dialog.processUpdates();assert form.doCustomChecks()
    form.cohesive_scope.setValue('Selected node sets');form.cohesive_node_sets.setValue('InterfaceA, InterfaceB')
    dialog.processUpdates();assert form.doCustomChecks()
    form.workflow.setValue('Generate grains');form.cohesive_scope.setValue('Grain boundaries')
    dialog.processUpdates();assert form.doCustomChecks()
    assert not hasattr(form,'mesh') and not hasattr(form,'cohesive')
    assert form.check_increment.getValue()
    report['cohesive_workflow_controls']=True
    report['status']='passed'
    hold=float(os.environ.get('VORONOI_GUI_HOLD','0'))
    if hold:
        dialog.setTitle('GrainGen - UI check')
        import time
        getAFXApp().repaint()
        until=time.monotonic()+min(hold,120)
        while time.monotonic()<until:
            getAFXApp().runWhileEvents()
            dialog.processUpdates()
            time.sleep(0.02)
    dialog.hide()
    getAFXApp().removeTimeout(heartbeat.timer)
except Exception:
    report['status']='failed'; report['error']=traceback.format_exc()
with open('examples/output/gui_smoke_report.json','w',encoding='utf-8') as stream:
    json.dump(report,stream,ensure_ascii=False,indent=2)
