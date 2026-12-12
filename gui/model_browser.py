"""Small read-only browser of the CAE repositories exposed to the GUI."""


def snapshot(model_name,part_name):
    try:
        from kernelAccess import mdb
        models=sorted(mdb.models.keys())
        data={'models':models,'parts':[],'node_sets':[],'sections':[],'mesh_info':'Select a source Part.'}
        if model_name not in models:return data
        model=mdb.models[model_name];data['parts']=sorted(model.parts.keys())
        for name in sorted(model.sections.keys()):
            try:
                section=model.sections[name]
                if hasattr(section,'response') and str(section.response)=='TRACTION_SEPARATION':data['sections'].append(name)
            except Exception:pass
        if part_name in model.parts.keys():
            part=model.parts[part_name]
            data['space']=str(part.space)
            for name in sorted(part.sets.keys()):
                try:
                    if part.sets[name].nodes is not None and len(part.sets[name].nodes):data['node_sets'].append(name)
                except Exception:pass
            data['mesh_info']='%d cells | %d faces | %d nodes | %d elements'%(len(part.cells),len(part.faces),len(part.nodes),len(part.elements))
            data['element_count']=len(part.elements)
        return data
    except Exception:return {'models':[],'parts':[],'node_sets':[],'sections':[],'mesh_info':'Enter model and Part names, or refresh after opening a model.'}


def fill(combo,keyword,values,preserve_unknown=True):
    old=keyword.getValue();values=list(values)
    if preserve_unknown and old and old not in values:values.append(old)
    combo.clearItems()
    for value in values:combo.appendItem(value)
    if old in values:keyword.setValue(old)
    elif values:keyword.setValue(values[0])
    combo.setText(keyword.getValue())
