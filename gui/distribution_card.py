# -*- coding: utf-8 -*-
from abaqusGui import *
from gui.distribution_config import field_schema,description
from gui.controls import text_field as AFXTextField


def set_enabled(widget,enabled):
    if bool(widget.isEnabled())!=bool(enabled):
        widget.enable() if enabled else widget.disable()


class DistributionCard(object):
    def __init__(self,parent,title,fields):
        self.fields=fields
        self.group=FXGroupBox(parent,title,FRAME_GROOVE|LAYOUT_FILL_X)
        self.combo=AFXComboBox(self.group,23,len(fields.choices),'Distribution:',fields.kind,0)
        for kind,label in fields.choices: self.combo.appendItem(label)
        self.panels={}; self.widgets=[]
        for kind,label in fields.choices:
            panel=FXVerticalFrame(self.group,LAYOUT_FILL_X)
            for key,text,default in field_schema(kind,fields.morphology):
                field=AFXTextField(panel,22 if key=='path' else 10,text+':',fields.parameters[kind][key],0)
                self.widgets.append(field)
            self.panels[kind]=panel
        self.hint=FXLabel(self.group,'',opts=JUSTIFY_LEFT|LAYOUT_FILL_X|LAYOUT_FIX_HEIGHT,h=40)
        self.last_kind=None
        self.sync(True)

    def sync(self,enabled):
        kind=self.fields.selected_kind()
        if kind!=self.last_kind:
            for key,panel in self.panels.items(): panel.show() if key==kind else panel.hide()
            self.hint.setText(description(kind,self.fields.morphology))
            self.group.recalc(); self.group.getParent().recalc(); self.last_kind=kind
        for widget in [self.combo,self.hint]+self.widgets: set_enabled(widget,enabled)
