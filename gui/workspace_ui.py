"""Task-oriented AFX workspace with a compact primary flow and optional details."""
import time
from abaqusGui import *
from gui.dialog_drawing import DrawingBehavior, forget_source
from gui.distribution_card import DistributionCard,set_enabled
from gui.model_browser import snapshot,fill
from gui.controls import text_field as AFXTextField,check_button as FXCheckButton


class VoronoiDialog(AFXDataDialog):
    ID_DRAWING=AFXDataDialog.ID_LAST+100
    ID_REFRESH=AFXDataDialog.ID_LAST+101
    ID_PART_PREVIEW=AFXDataDialog.ID_LAST+102
    update_drawing=DrawingBehavior.update_drawing
    on_drawing_timeout=DrawingBehavior.on_drawing_timeout
    show=DrawingBehavior.show
    hide=DrawingBehavior.hide

    def __init__(self,form):
        self.form=form;self.displayed_mode=None;self.displayed_workflow=None;self.drawing_active=True
        self.diagram_icon=None;self.last_snapshot=None;self.failed_snapshot=None;self.pending_snapshot=None;self.pending_since=0
        self.part_request=None
        self.preview_job=None;self.diagram_timer=None;self.browser_signature=None;self.browser_time=0;self.browser_data_key=None;self.preview_source=None
        AFXDataDialog.__init__(self,form,'GrainGen',self.OK|self.CANCEL,DIALOG_ACTIONS_SEPARATOR)
        # The form owns and reuses this Python dialog. Deleting its C++ widgets
        # on OK leaves GUI update/timeout callbacks pointing at freed objects.
        self.setUnpostHints(DIALOG_UNPOST_NOTHING)
        FXMAPFUNC(self,SEL_TIMEOUT,self.ID_DRAWING,VoronoiDialog.on_drawing_timeout)
        FXMAPFUNC(self,SEL_COMMAND,self.ID_REFRESH,VoronoiDialog.on_refresh)
        FXMAPFUNC(self,SEL_COMMAND,self.ID_PART_PREVIEW,VoronoiDialog.on_part_preview)
        self.getActionButton(self.ID_CLICKED_CANCEL).setText('Close')
        main=FXVerticalFrame(self,LAYOUT_FILL_X|LAYOUT_FILL_Y,0,0,0,0,10,10,8,8)
        row=FXHorizontalFrame(main,LAYOUT_FILL_X)
        task=AFXComboBox(row,24,2,'Task:',form.workflow,0);self.workflow_combo=task
        task.appendItem('Generate grains');task.appendItem('Cohesive mesh')
        self.task_hint=FXLabel(row,'',opts=JUSTIFY_LEFT|LAYOUT_FILL_X)
        source=FXGroupBox(main,'Source',FRAME_GROOVE|LAYOUT_FILL_X)
        row=FXHorizontalFrame(source,LAYOUT_FILL_X)
        self.model_combo=AFXComboBox(row,25,12,'Model:',form.model,0)
        self.part_combo=AFXComboBox(row,29,16,'Part:',form.part,0)
        FXButton(row,'Refresh',None,self,self.ID_REFRESH,BUTTON_NORMAL)
        row=FXHorizontalFrame(source,LAYOUT_FILL_X)
        self.mode_combo=AFXComboBox(row,8,2,'Dimension:',form.mode,0)
        self.mode_combo.appendItem('2D');self.mode_combo.appendItem('3D')
        self.mesh_info=FXLabel(row,'',opts=JUSTIFY_LEFT|LAYOUT_FILL_X)
        self.grain_area=FXHorizontalFrame(main,LAYOUT_FILL_X|LAYOUT_FILL_Y)
        self.tabs=FXTabBook(self.grain_area,None,0,LAYOUT_FILL_X|LAYOUT_FILL_Y)
        FXTabItem(self.tabs,'Grains')
        grains=FXVerticalFrame(self.tabs,FRAME_RAISED|LAYOUT_FILL_X|LAYOUT_FILL_Y,0,0,0,0,12,12,12,12)
        count=FXGroupBox(grains,'How many grains?',FRAME_GROOVE|LAYOUT_FILL_X)
        FXCheckButton(count,'Estimate the count from the diameter distribution',form.auto_count,0)
        self.manual_count=AFXTextField(count,10,'Number of grains:',form.manual_count,0)
        FXLabel(count,'Manual count normalizes grain sizes to fill the volume.\nAutomatic count uses the entered diameter distribution.',opts=JUSTIFY_LEFT)
        options=FXGroupBox(grains,'Result geometry',FRAME_GROOVE|LAYOUT_FILL_X)
        FXCheckButton(options,'Create a copy of the source Part',form.copy,0)
        FXCheckButton(options,'Create geometric partitions',form.partitions,0)
        FXCheckButton(options,'Create one Grain set per grain',form.sets,0)
        AFXTextField(options,10,'Random seed:',form.seed,0)
        FXLabel(grains,'Next: set diameter and shape in Morphology.\nMesh the finished Part in Abaqus before using Cohesive mesh.',opts=JUSTIFY_LEFT)
        FXTabItem(self.tabs,'Morphology')
        stats=FXHorizontalFrame(self.tabs,FRAME_RAISED|LAYOUT_FILL_X|LAYOUT_FILL_Y,0,0,0,0,8,8,8,8)
        controls=FXVerticalFrame(stats,LAYOUT_FILL_X|LAYOUT_FILL_Y)
        self.diameter_card=DistributionCard(controls,'Equivalent diameter - model units',form.diameter_fields)
        self.circularity_card=DistributionCard(controls,'Circularity - 2D',form.circularity_fields)
        self.sphericity_card=DistributionCard(controls,'Sphericity - 3D',form.sphericity_fields)
        self.morph_toggle=FXCheckButton(controls,'Fit circularity',form.morph_enabled,0)
        self.sphericity_toggle=FXCheckButton(controls,'Fit sphericity',form.sphericity_enabled,0)
        self.morph_status=FXLabel(controls,'',opts=JUSTIFY_LEFT|LAYOUT_FILL_X|LAYOUT_FIX_HEIGHT,h=38)
        drawing=FXGroupBox(self.grain_area,'Structure preview',FRAME_GROOVE|LAYOUT_FILL_Y)
        preview_row=FXHorizontalFrame(drawing,LAYOUT_FILL_X)
        self.preview_title=FXLabel(preview_row,'100-grain sample',opts=JUSTIFY_LEFT|LAYOUT_FILL_X)
        self.preview_button=FXButton(preview_row,'Preview selected Part',None,self,self.ID_PART_PREVIEW,BUTTON_NORMAL)
        self.diagram_label=FXLabel(drawing,'Updating...',opts=FRAME_SUNKEN|LAYOUT_FIX_WIDTH|LAYOUT_FIX_HEIGHT,w=372,h=306)
        self.diagram_status=FXLabel(drawing,'',opts=JUSTIFY_LEFT|LAYOUT_FIX_WIDTH|LAYOUT_FIX_HEIGHT,w=372,h=42)
        self.quality_hint=FXLabel(drawing,'',opts=JUSTIFY_LEFT|LAYOUT_FIX_WIDTH|LAYOUT_FIX_HEIGHT,w=372,h=46)
        FXTabItem(self.tabs,'Regularization')
        reg=FXVerticalFrame(self.tabs,FRAME_RAISED|LAYOUT_FILL_X|LAYOUT_FILL_Y,0,0,0,0,10,10,8,8)
        FXCheckButton(reg,'Enable regularization',form.reg_enabled,0)
        self.reg_panel=FXVerticalFrame(reg,LAYOUT_FILL_X)
        units=AFXComboBox(self.reg_panel,15,2,'Thresholds:',form.reg_mode,0)
        units.appendItem('Relative');units.appendItem('Absolute')
        self.reg_lengths=[]
        self.reg_faces=[]
        for values,length,area in ((form.reg_values,'% of L','% of L^2'),
                                    (form.reg_absolute,'model units','model units^2')):
            frame=FXVerticalFrame(self.reg_panel,LAYOUT_FILL_X)
            self.reg_lengths.append(frame)
            AFXTextField(frame,8,'Minimum edge length ('+length+'):',values['edge'],0)
            faces=FXVerticalFrame(frame,LAYOUT_FILL_X)
            self.reg_faces.append(faces)
            AFXTextField(faces,8,'Minimum face area ('+area+'):',values['area'],0)
            AFXTextField(faces,8,'Minimum face width ('+length+'):',values['width'],0)
        self.reg_aspect=AFXTextField(self.reg_panel,8,'Maximum aspect ratio:',form.reg_values['aspect'],0)
        self.reg_note=FXLabel(self.reg_panel,'',opts=JUSTIFY_LEFT|LAYOUT_FILL_X|LAYOUT_FIX_HEIGHT,h=38)
        FXCheckButton(self.reg_panel,'Advanced settings',form.advanced_cleanup,0)
        self.cleanup_panel=FXVerticalFrame(self.reg_panel,LAYOUT_FILL_X)
        AFXTextField(self.cleanup_panel,8,'Maximum grain area / volume change (%):',form.reg_values['volume'],0)
        AFXTextField(self.cleanup_panel,8,'Regularization passes (1-10):',form.reg_values['passes'],0)
        self.reg_flatness=AFXTextField(self.cleanup_panel,8,'Maximum CAD normal spread (degrees):',form.reg_values['flatness'],0)
        FXCheckButton(self.cleanup_panel,'Repair residual CAD edges and faces on copies',form.reg_repair,0)
        FXLabel(reg,'Grain count and outer geometry are protected.\nCropping can still trim or remove covering grains.',opts=JUSTIFY_LEFT)
        self.reg_display=None
        FXTabItem(self.tabs,'Advanced')
        scroll=FXScrollWindow(self.tabs,LAYOUT_FILL_X|LAYOUT_FILL_Y)
        advanced=FXVerticalFrame(scroll,LAYOUT_FILL_X|LAYOUT_FILL_Y,0,0,0,0,12,12,12,12)
        fit=FXGroupBox(advanced,'Fitting accuracy',FRAME_GROOVE|LAYOUT_FILL_X)
        AFXTextField(fit,10,'Size RMS tolerance (0.02 = 2%):',form.tolerance,0)
        AFXTextField(fit,10,'Maximum shape iterations:',form.iterations,0)
        AFXTextField(fit,10,'Shape RMS tolerance:',form.shape_tolerance,0)
        for text,kw in zip(('Size priority:','Shape priority:','Geometry quality priority:'),form.objective_weights):AFXTextField(fit,10,text,kw,0)
        FXCheckButton(advanced,'Show computation settings',form.advanced_engine,0)
        self.engine_panel=FXGroupBox(advanced,'Computation',FRAME_GROOVE|LAYOUT_FILL_X)
        combo=AFXComboBox(self.engine_panel,18,2,'Engine:',form.engine_mode,0)
        for label in ('External','Built-in'):combo.appendItem(label)
        combo=AFXComboBox(self.engine_panel,18,3,'3D construction:',form.geometry_backend,0)
        for label in ('Auto','Native','STEP'):combo.appendItem(label)
        self.engine_python=AFXTextField(self.engine_panel,36,'External Python (blank = automatic):',form.engine_python,0)
        self.engine_timeout=AFXTextField(self.engine_panel,10,'External time limit - seconds:',form.engine_timeout,0)
        FXLabel(self.engine_panel,'Auto uses STEP bulk construction for 100+ grains.\nExternal CAD requires CPython 3.12 x64.',opts=JUSTIFY_LEFT)
        FXTabItem(self.tabs,'Output')
        output=FXVerticalFrame(self.tabs,FRAME_RAISED|LAYOUT_FILL_X|LAYOUT_FILL_Y,0,0,0,0,12,12,12,12)
        AFXTextField(output,52,'Export path and base name:',form.output,0)
        FXLabel(output,'Leave blank to skip optional statistics/geometry exports.\nCSV / JSON / LOG plus SVG, OBJ or STEP as appropriate.',opts=JUSTIFY_LEFT)
        self.mesh_area=FXVerticalFrame(main,LAYOUT_FILL_X|LAYOUT_FILL_Y,0,0,0,0,8,8,8,8)
        self._cohesive_card(self.mesh_area)
        FXCheckButton(self.mesh_area,'Check stable time increment with Abaqus/Explicit Data Check (requires solver license)',form.check_increment,0)
        FXLabel(self.mesh_area,'Assign solid and cohesive sections with material densities for the estimate.')
        export=FXGroupBox(self.mesh_area,'New mesh Part and files',FRAME_GROOVE|LAYOUT_FILL_X)
        AFXTextField(export,22,'New Part suffix:',form.cohesive_suffix,0)
        AFXTextField(export,52,'Export path and base name:',form.output,0)
        FXLabel(export,'Blank path: files are kept in a temporary run folder.\nThe source Part is preserved; the result is an editable orphan mesh.\nINP contains mesh only. Define the analysis on the new CAE Part.',opts=JUSTIFY_LEFT)
        bottom=FXHorizontalFrame(main,LAYOUT_FILL_X)
        FXCheckButton(bottom,'Show progress window',form.show_progress,0)
        self.summary=FXLabel(bottom,'',opts=JUSTIFY_LEFT|LAYOUT_FILL_X)
        self.tabs.setCurrent(1)
        self.processUpdates()

    def _cohesive_card(self,parent):
        group=FXGroupBox(parent,'Zero-thickness cohesive interfaces',FRAME_GROOVE|LAYOUT_FILL_X)
        scope=AFXComboBox(group,28,3,'Insert at:',self.form.cohesive_scope,0)
        for label in ('Grain boundaries','All internal faces','Selected node sets'):scope.appendItem(label)
        node_frame=FXVerticalFrame(group,LAYOUT_FILL_X)
        nodes=AFXComboBox(node_frame,38,12,'Interface node sets:',self.form.cohesive_node_sets,0)
        FXLabel(node_frame,'Comma-separated names; each node set is handled separately.',opts=JUSTIFY_LEFT)
        section=AFXComboBox(group,30,12,'Cohesive section (optional):',self.form.cohesive_section,0)
        FXLabel(group,'Pairs of interface nodes keep identical coordinates.\nBlank section: assign a traction-separation section later in Property.',opts=JUSTIFY_LEFT)
        FXLabel(group,'2D linear triangles / quads; 3D linear tetrahedra, wedges / bricks.\nLoads, surfaces and material orientations must be applied to the new Part.',opts=JUSTIFY_LEFT)
        self.section_combo=section;self.node_combo=nodes;self.node_frame=node_frame

    def on_part_preview(self,sender,selector,data):
        if self.drawing_active and self.form.workflow.getValue()=='Generate grains':
            request = self.part_request is None
            forget_source(self)
            self.update_drawing(self.form.mode.getValue()=='2D', request_part=request)
        return 1

    def on_refresh(self,sender,selector,data):
        forget_source(self)
        self.browser_time=0;self.refresh_source();self.processUpdates();return 1

    def refresh_source(self):
        selected=(self.form.model.getValue(),self.form.part.getValue())
        if selected==self.browser_signature and time.monotonic()-self.browser_time<2:return
        data=snapshot(*selected)
        data_key=(selected,tuple(data['models']),tuple(data['parts']),tuple(data['node_sets']),tuple(data['sections']),data.get('mesh_info'))
        if data_key==self.browser_data_key:self.browser_time=time.monotonic();return
        fill(self.model_combo,self.form.model,data['models'])
        model_changed=self.browser_signature is None or selected[0]!=self.browser_signature[0]
        fill(self.part_combo,self.form.part,data['parts'],preserve_unknown=not(model_changed and data['parts']))
        fill(self.section_combo,self.form.cohesive_section,['']+data['sections'])
        fill(self.node_combo,self.form.cohesive_node_sets,['']+data['node_sets'])
        self.mesh_info.setText(data['mesh_info'])
        if selected!=self.browser_signature and data.get('space') in ('THREE_D','TWO_D_PLANAR'):
            self.form.mode.setValue('3D' if data['space']=='THREE_D' else '2D')
        self.browser_signature=selected;self.browser_time=time.monotonic();self.browser_data_key=data_key

    def processUpdates(self):
        if not self.drawing_active:return
        AFXDataDialog.processUpdates(self)
        self.refresh_source();form=self.form;mesh_only=form.workflow.getValue()=='Cohesive mesh'
        if mesh_only!=self.displayed_workflow:
            if mesh_only:
                forget_source(self)
            self.workflow_combo.setText(form.workflow.getValue())
            self.grain_area.hide() if mesh_only else self.grain_area.show()
            self.mesh_area.show() if mesh_only else self.mesh_area.hide()
            self.getActionButton(self.ID_CLICKED_OK).setText('Insert cohesive elements' if mesh_only else 'Create grains')
            self.task_hint.setText('Use an existing conforming mesh.' if mesh_only else 'Create grain geometry and sets.')
            self.displayed_workflow=mesh_only;self.recalc();self.layout()
        set_enabled(self.mode_combo,not mesh_only)
        self.node_frame.show() if form.cohesive_scope.getValue()=='Selected node sets' else self.node_frame.hide()
        self.engine_panel.show() if form.advanced_engine.getValue() else self.engine_panel.hide()
        self.cleanup_panel.show() if form.advanced_cleanup.getValue() else self.cleanup_panel.hide()
        if not mesh_only:
            is2d=form.mode.getValue()=='2D'
            self.diameter_card.sync(True)
            if self.displayed_mode!=is2d:
                self.circularity_card.group.show() if is2d else self.circularity_card.group.hide()
                self.sphericity_card.group.hide() if is2d else self.sphericity_card.group.show()
                self.morph_toggle.show() if is2d else self.morph_toggle.hide()
                self.sphericity_toggle.hide() if is2d else self.sphericity_toggle.show()
                self.mode_combo.setText(form.mode.getValue())
                self.displayed_mode=is2d;self.recalc();self.layout()
            self.circularity_card.sync(is2d and form.morph_enabled.getValue())
            self.sphericity_card.sync(not is2d and form.sphericity_enabled.getValue())
            self.morph_status.setText('Shape coefficients: 0 < value <= 1.' if is2d else 'Sphericity is fitted before cropping.\nBoundary grains may change shape.')
            set_enabled(self.manual_count,not form.auto_count.getValue())
            set_enabled(self.engine_python,form.engine_mode.getValue()=='External');set_enabled(self.engine_timeout,form.engine_mode.getValue()=='External')
            state=(is2d,form.reg_enabled.getValue(),form.reg_mode.getValue(),form.advanced_cleanup.getValue())
            if state!=self.reg_display:
                self.reg_display=state
                self.reg_panel.show() if state[1] else self.reg_panel.hide()
                for frame,mode in zip(self.reg_lengths,('Relative','Absolute')):
                    frame.show() if state[2]==mode else frame.hide()
                for widget in self.reg_faces+[self.reg_aspect,self.reg_flatness]:
                    widget.hide() if is2d else widget.show()
                self.reg_note.setText(('L = sqrt(mean grain area).' if is2d else 'L = cube root of mean grain volume.')
                                      +'\nZero disables an individual threshold.')
                self.quality_hint.setText(('Regularization enabled. ' if state[1] else 'Regularization off. ')
                    +'The sample uses a quick fit.\nPart preview includes the full fit before CAD repair.')
                self.recalc();self.layout()
            self.update_drawing(is2d)
            self.summary.setText('%s | %s | geometry only'%(form.mode.getValue(),'automatic count' if form.auto_count.getValue() else form.manual_count.getValue()+' grains'))
        else:self.summary.setText(form.cohesive_scope.getValue()+' | new mesh Part | zero geometric thickness')
