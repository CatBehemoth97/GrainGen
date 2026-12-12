# -*- coding: utf-8 -*-
from abaqusGui import AFXStringKeyword
from gui.distribution_config import SIZE_CHOICES,MORPH_CHOICES,field_schema,build_spec


class DistributionFields(object):
    def __init__(self,prefix,morphology=False):
        self.morphology=morphology
        self.choices=MORPH_CHOICES if morphology else SIZE_CHOICES
        self.kind=AFXStringKeyword(None,prefix+'_kind',False,self.choices[0][1])
        self.parameters={}
        for kind,label in self.choices:
            self.parameters[kind]={key:AFXStringKeyword(None,prefix+'_'+kind+'_'+key,False,str(default)) for key,title,default in field_schema(kind,morphology)}

    def selected_kind(self):
        choices={label:kind for kind,label in self.choices}
        if self.kind.getValue() not in choices: raise ValueError('Select a distribution from the list')
        return choices[self.kind.getValue()]

    def collect(self):
        kind=self.selected_kind()
        return build_spec(kind,{k:kw.getValue() for k,kw in self.parameters[kind].items()},self.morphology)
