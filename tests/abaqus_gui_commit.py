"""Exercise actual AFX OK/command completion, not just dialog construction.

Run from the plugin root with cae guiTester=tests/abaqus_gui_commit.py.
Only the fresh test session and its own diagnostic model/files are changed.
"""
import os
import sys
import json
import time
import traceback
sys.path.insert(0,os.getcwd())
from abaqusGui import getAFXApp,sendCommand,MKUINT,SEL_COMMAND,SEL_TIMEOUT,FXObject,FXMAPFUNC
from gui.main_form import VoronoiForm

root=os.getcwd()
output=os.path.join(root,'examples','output')
report_path=os.path.join(output,'gui_commit_report.json')
stamp=str(int(time.time()*1000))
report={'status':'started','run_id':stamp,'phases':[],'results':[]}

class Heartbeat(FXObject):
    def __init__(self):
        FXObject.__init__(self)
        FXMAPFUNC(self,SEL_TIMEOUT,1,Heartbeat.tick)
        self.timer=getAFXApp().addTimeout(30,self,1)
    def tick(self,sender,selector,data):
        self.timer=getAFXApp().addTimeout(30,self,1)
        return 1

heartbeat=Heartbeat()

def record(phase):
    report['phases'].append(phase)
    with open(report_path,'w') as stream:json.dump(report,stream,indent=2)

def pump(seconds):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        getAFXApp().runOneEvent()

try:
    ready=os.path.join(output,'gui_commit_ready_'+stamp+'.json')
    sendCommand("""import os,sys,json
sys.path.insert(0,%r)
from abaqus import mdb,session
from abaqusConstants import THREE_D,DEFORMABLE_BODY
import part
import voronoi_kernel
model=mdb.Model(name='GuiCommitRegression')
profile=model.ConstrainedSketch(name='profile',sheetSize=30)
profile.CircleByCenterPerimeter(center=(0,0),point1=(5,0))
source=model.Part(name='Cylinder',dimensionality=THREE_D,type=DEFORMABLE_BODY)
source.BaseSolidExtrude(sketch=profile,depth=10)
session.viewports[session.currentViewportName].setValues(displayedObject=source)
with open(%r,'w') as stream:json.dump({'ready':True},stream)
"""%(root,ready))
    started=time.monotonic()
    while not os.path.isfile(ready) and time.monotonic()-started<60:pump(.1)
    assert os.path.isfile(ready),'Kernel setup timed out'
    record('kernel_ready')
    form=VoronoiForm(getAFXApp().getAFXMainWindow().getPluginToolset())
    for cycle in range(int(os.environ.get('VORONOI_COMMIT_CYCLES','3'))):
        form.model.setValue('GuiCommitRegression');form.part.setValue('Cylinder')
        form.mode.setValue('3D');form.manual_count.setValue('20')
        form.iterations.setValue(8);form.sphericity_enabled.setValue(True)
        form.show_summary.setValue(False)
        form.engine_mode.setValue('Built-in' if cycle==1 else 'External')
        prefix=os.path.join(output,'gui_commit_'+stamp+'_'+str(cycle))
        form.output.setValue(prefix)
        form.activate();pump(1.5)
        dialog=form.getCurrentDialog()
        until=time.monotonic()+20
        while dialog.last_snapshot is None and time.monotonic()<until:
            pump(.1)
        assert dialog.last_snapshot is not None,dialog.diagram_status.getText()
        assert '100 grains' in dialog.diagram_status.getText() and dialog.preview_source is None
        if cycle==0:
            dialog.handle(dialog.preview_button,MKUINT(dialog.ID_PART_PREVIEW,SEL_COMMAND),None)
            until=time.monotonic()+20
            while dialog.pending_snapshot is not None and time.monotonic()<until:pump(.1)
            assert '20 grains before cropping' in dialog.diagram_status.getText()
        record('drawing_ready_'+str(cycle))
        dialog.handle(dialog.getActionButton(dialog.ID_CLICKED_OK),
            MKUINT(dialog.ID_CLICKED_OK,SEL_COMMAND),None)
        record('ok_sent_'+str(cycle))
        del dialog
        started=time.monotonic()
        while not os.path.isfile(prefix+'.log') and time.monotonic()-started<120:pump(.1)
        assert os.path.isfile(prefix+'.log'),'Kernel command timed out'
        with open(prefix+'.log') as stream:result=json.load(stream)
        assert result['abaqus_status']=='partitioned_verified'
        assert result['valid']
        assert result['engine']['mode']==('built-in' if cycle==1 else 'external')
        assert result['timings_seconds']['mesh']==0 and 'cohesive_mesh' not in result
        report['results'].append({'log':prefix+'.log','cells':result['abaqus_cell_count'],
            'valid':result['valid'],'progress_file':result['progress_file']})
        record('geometry_verified_'+str(cycle))
        # Process completion, form deactivation and delayed UI repaint callbacks.
        pump(10)
        assert not form.dialog.drawing_active,'Drawing callbacks remain active after OK'
        assert form.dialog.diagram_timer is None,'Drawing timer remains armed after OK'
        record('completion_survived_'+str(cycle))
    saved=os.path.join(output,'gui_commit_saved_'+stamp+'.json')
    sendCommand("mdb.saveAs(pathName=%r)\nwith open(%r,'w') as stream:json.dump({'saved':True},stream)"%
        (os.path.join(output,'gui_commit.cae'),saved))
    started=time.monotonic()
    while not os.path.isfile(saved) and time.monotonic()-started<30:pump(.1)
    assert os.path.isfile(saved),'Saving the diagnostic model timed out'
    report['status']='passed';record('saved')
except Exception:
    report['status']='failed';report['error']=traceback.format_exc();record('exception')
finally:
    getAFXApp().removeTimeout(heartbeat.timer)
