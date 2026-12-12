# -*- coding: utf-8 -*-
import os
import math
from gui.distribution_fields import DistributionFields
from abaqusGui import AFXForm,AFXGuiCommand,AFXStringKeyword,AFXIntKeyword,AFXFloatKeyword,AFXBoolKeyword


class VoronoiForm(AFXForm):
    def __init__(self,owner):
        AFXForm.__init__(self,owner)
        self.dialog=None
        self.command=AFXGuiCommand(mode=self,method='run',objectName='voronoi_kernel',registerQuery=False)
        self.workflow=AFXStringKeyword(self.command,'workflow',True,'Generate grains')
        self.model=AFXStringKeyword(self.command,'model_name',True,'Model-1')
        self.part=AFXStringKeyword(self.command,'part_name',True,'Part-1')
        self.mode=AFXStringKeyword(self.command,'mode',True,'2D')
        self.copy=AFXBoolKeyword(self.command,'create_copy',AFXBoolKeyword.TRUE_FALSE,True,True)
        self.count=AFXIntKeyword(self.command,'count',True,20)
        self.auto_count=AFXBoolKeyword(None,'auto_count',AFXBoolKeyword.TRUE_FALSE,False,False)
        self.manual_count=AFXStringKeyword(None,'manual_count',False,'20')
        self.seed=AFXIntKeyword(self.command,'seed',True,42)
        self.characteristic=AFXFloatKeyword(self.command,'characteristic',True,1.0)
        self.size=AFXStringKeyword(self.command,'size_json',True,'{"type":"constant","value":1}')
        self.morph=AFXStringKeyword(self.command,'morphology_json',True,'{"type":"constant","value":0.8}')
        self.sphericity=AFXStringKeyword(self.command,'sphericity_json',True,'')
        self.diameter_fields=DistributionFields('diameter')
        self.circularity_fields=DistributionFields('circularity',True)
        self.sphericity_fields=DistributionFields('sphericity',True)
        self.morph_enabled=AFXBoolKeyword(None,'morph_enabled',AFXBoolKeyword.TRUE_FALSE,False,True)
        self.sphericity_enabled=AFXBoolKeyword(None,'sphericity_enabled',AFXBoolKeyword.TRUE_FALSE,False,True)
        self.shape_tolerance=AFXFloatKeyword(self.command,'shape_tolerance',True,0.02)
        from core.grain_quality import DEFAULTS
        self.reg_json=AFXStringKeyword(self.command,'regularization_json',True,'')
        self.reg_enabled=AFXBoolKeyword(None,'reg_enabled',AFXBoolKeyword.TRUE_FALSE,False,True)
        self.reg_mode=AFXStringKeyword(None,'reg_mode',False,'Relative')
        self.reg_repair=AFXBoolKeyword(None,'reg_repair',AFXBoolKeyword.TRUE_FALSE,False,True)
        self.reg_values={key:AFXStringKeyword(None,'reg_'+key,False,str(DEFAULTS[key]))
                         for key in ('edge','area','width','aspect','volume','passes','flatness')}
        self.reg_absolute={key:AFXStringKeyword(None,'abs_'+key,False,str(DEFAULTS[key]/100.))
                           for key in ('edge','area','width')}
        self.tolerance=AFXFloatKeyword(self.command,'tolerance',True,0.02)
        self.iterations=AFXIntKeyword(self.command,'max_iterations',True,8)
        self.engine_mode=AFXStringKeyword(None,'engine_mode',True,'External')
        self.engine_python=AFXStringKeyword(None,'engine_python',True,'')
        self.engine_timeout=AFXFloatKeyword(None,'engine_timeout',True,3600.0)
        # AFX omits keywords attached to hidden controls. Always submit the
        # engine used by the preview, including after collapsing Advanced.
        self.run_engine_mode=AFXStringKeyword(self.command,'engine_mode',True,'External')
        self.run_engine_python=AFXStringKeyword(self.command,'engine_python',True,'')
        self.run_engine_timeout=AFXFloatKeyword(self.command,'engine_timeout',True,3600.0)
        self.show_summary=AFXBoolKeyword(self.command,'show_summary',AFXBoolKeyword.TRUE_FALSE,True,True)
        self.show_progress=AFXBoolKeyword(self.command,'show_progress',AFXBoolKeyword.TRUE_FALSE,True,True)
        self.geometry_backend=AFXStringKeyword(self.command,'geometry_backend',True,'Auto')
        self.coefficients=AFXStringKeyword(self.command,'coefficients_json',True,'[1,1,0.01]')
        self.objective_weights=[AFXStringKeyword(None,'objective_'+key,False,value) for key,value in [('size','1'),('circularity','1'),('quality','0.01')]]
        self.partitions=AFXBoolKeyword(self.command,'partitions',AFXBoolKeyword.TRUE_FALSE,True,True)
        self.sets=AFXBoolKeyword(self.command,'create_sets',AFXBoolKeyword.TRUE_FALSE,True,True)
        self.output=AFXStringKeyword(self.command,'output_prefix',True,os.path.join(os.path.expanduser('~'),'graingen_result'))
        self.check_increment=AFXBoolKeyword(self.command,'check_increment',AFXBoolKeyword.TRUE_FALSE,True,True)
        self.cohesive_scope=AFXStringKeyword(self.command,'cohesive_scope',True,'Grain boundaries')
        self.cohesive_node_sets=AFXStringKeyword(self.command,'cohesive_node_sets',True,'')
        self.cohesive_section=AFXStringKeyword(self.command,'cohesive_section',True,'')
        self.cohesive_suffix=AFXStringKeyword(self.command,'cohesive_suffix',True,'_Cohesive')
        self.advanced_engine=AFXBoolKeyword(None,'advanced_engine',AFXBoolKeyword.TRUE_FALSE,False,False)
        self.advanced_cleanup=AFXBoolKeyword(None,'advanced_cleanup',AFXBoolKeyword.TRUE_FALSE,False,False)

    def getFirstDialog(self):
        from abaqusGui import getCurrentContext
        context=getCurrentContext()
        if context.get('modelName'): self.model.setValue(context['modelName'])
        if context.get('partName'): self.part.setValue(context['partName'])
        from gui.main_dialog import VoronoiDialog
        if self.dialog is None:self.dialog=VoronoiDialog(self)
        return self.dialog

    def grain_count(self):
        if self.auto_count.getValue(): return 0
        value=float(self.manual_count.getValue())
        if not 1<=value<=1000 or int(value)!=value:
            raise ValueError('Grain count must be an integer from 1 to 1000')
        return int(value)

    def regularization(self):
        if not self.reg_enabled.getValue():
            return None
        from core.grain_quality import settings
        dimension=2 if self.mode.getValue()=='2D' else 3
        mode=self.reg_mode.getValue()
        fields=dict(self.reg_values)
        if mode=='Absolute':
            fields.update(self.reg_absolute)
        options={'mode':mode,'repair':bool(self.reg_repair.getValue())}
        for name,field in fields.items():
            if dimension==2 and name in ('area','width','aspect','flatness'):
                continue
            try:
                options[name]=float(field.getValue())
            except ValueError:
                raise ValueError('Check regularization field '+name)
        return settings(options,dimension)

    def doCustomChecks(self):
        import json
        from abaqusGui import showAFXErrorDialog,getAFXApp
        try:
            if not self.model.getValue().strip() or not self.part.getValue().strip(): raise ValueError('Enter model and Part names')
            workflow=self.workflow.getValue()
            if workflow not in ('Generate grains','Cohesive mesh'):raise ValueError('Choose a workflow')
            prefix=self.output.getValue().strip()
            if prefix and not os.path.isdir(os.path.dirname(os.path.abspath(os.path.expanduser(prefix)))):raise ValueError('Export directory does not exist')
            if workflow=='Cohesive mesh':
                from core.cohesive import SCOPES
                if self.cohesive_scope.getValue() not in SCOPES:raise ValueError('Select cohesive interface placement')
                if self.cohesive_scope.getValue()=='Selected node sets' and not self.cohesive_node_sets.getValue().strip():raise ValueError('Enter the interface node-set names')
                if not self.cohesive_suffix.getValue().strip():raise ValueError('Enter the new mesh Part suffix')
                return True
            count=self.grain_count()
            self.count.setValue(count)
            if not self.tolerance.getValue()>0 or self.iterations.getValue()<0: raise ValueError('Check tolerance and iteration limit')
            if self.engine_mode.getValue() not in ('External','Built-in'): raise ValueError('Select a computation engine')
            if self.geometry_backend.getValue() not in ('Auto','Native','STEP'):raise ValueError('Select a geometry construction method')
            if self.geometry_backend.getValue()=='STEP' and (self.mode.getValue()!='3D' or not self.copy.getValue() or not self.partitions.getValue()):raise ValueError('STEP construction requires 3D partitions and Create a copy')
            if not 0<self.engine_timeout.getValue()<float('inf'): raise ValueError('Engine time limit must be finite and positive')
            executable=self.engine_python.getValue().strip()
            self.engine_python.setValue(executable)
            self.run_engine_mode.setValue(self.engine_mode.getValue())
            self.run_engine_python.setValue(executable)
            self.run_engine_timeout.setValue(self.engine_timeout.getValue())
            if self.engine_mode.getValue()=='External' and executable and not os.path.isfile(executable): raise ValueError('External Python executable does not exist')
            self.size.setValue(json.dumps(self.diameter_fields.collect()))
            active=self.morph_enabled.getValue() and self.mode.getValue()=='2D'
            self.morph.setValue(json.dumps(self.circularity_fields.collect()) if active else '')
            active3d=self.sphericity_enabled.getValue() and self.mode.getValue()=='3D'
            self.sphericity.setValue(json.dumps(self.sphericity_fields.collect()) if active3d else '')
            options=self.regularization()
            self.reg_json.setValue(json.dumps(options) if options else '')
            if not 0<self.shape_tolerance.getValue()<=1: raise ValueError('Shape RMS tolerance must lie in (0, 1]')
            self.characteristic.setValue(1.0)
            coefficients=[float(kw.getValue()) for kw in self.objective_weights]
            if any(x<0 or math.isnan(x) or math.isinf(x) for x in coefficients): raise ValueError('Weights must be finite and nonnegative')
            self.coefficients.setValue(json.dumps(coefficients))
        except (ValueError,TypeError,OverflowError) as error:
            showAFXErrorDialog(getAFXApp().getAFXMainWindow(),str(error)); return False
        return True

    def okToCancel(self): return False
