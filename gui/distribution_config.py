# -*- coding: utf-8 -*-
"""Pure-Python GUI schema and validation, independent of AFX."""
import math
import os

SIZE_CHOICES=(('constant','Constant'),('uniform','Uniform'),('truncated_normal','Truncated normal'),('lognormal','Lognormal'),('weibull','Weibull'),('empirical','Empirical CSV'))
MORPH_CHOICES=(('constant','Constant'),('uniform','Uniform'),('truncated_normal','Truncated normal'),('lognormal','Lognormal (bounded)'),('beta','Beta'),('weibull','Weibull'),('empirical','Empirical CSV'))


def field_schema(kind,morphology=False):
    if kind=='constant': return [('value','Value',0.8 if morphology else 1)]
    if kind=='uniform': return [('low','Minimum',0.5),('high','Maximum',0.95 if morphology else 1.5)]
    if kind=='truncated_normal': return [('mean','Mean',0.8 if morphology else 1),('std','Standard deviation',0.1 if morphology else 0.2),('low','Lower bound',0.1),('high','Upper bound',1 if morphology else 2)]
    if kind=='lognormal':
        if morphology: return [('mu','Mean ln(shape)',-0.3),('sigma','Std. dev. ln(shape)',0.2),('low','Lower bound',0.05),('high','Upper bound',1)]
        return [('mu','Mean ln(D)',0),('sigma','Std. dev. ln(D)',0.25)]
    if kind=='weibull':
        fields=[('shape','Shape k',3 if morphology else 2),('scale','Scale lambda',0.85 if morphology else 1)]
        if morphology: fields += [('low','Lower bound',0.05),('high','Upper bound',1)]
        return fields
    if kind=='beta': return [('a','Shape alpha',8),('b','Shape beta',2),('low','Lower bound',0.4),('high','Upper bound',0.95)]
    if kind=='empirical': return [('path','CSV file',''),('column','Column number (from 1)',1)]
    raise ValueError('Unknown distribution: '+kind)


def build_spec(kind,values,morphology=False,check_path=True):
    out={'type':kind}
    if kind not in dict(MORPH_CHOICES if morphology else SIZE_CHOICES): raise ValueError('Invalid distribution')
    for key,label,default in field_schema(kind,morphology):
        value=values.get(key,default)
        if key=='path':
            value=os.path.expanduser(str(value).strip())
            if not value or (check_path and not os.path.isfile(value)): raise ValueError('Choose an existing CSV file')
            if check_path: value=os.path.abspath(value)
        else:
            try: value=float(value)
            except (ValueError,TypeError): raise ValueError(label+': enter a number using a decimal point')
            if math.isnan(value) or math.isinf(value): raise ValueError(label+': enter a finite number')
            if key=='column':
                if value<1 or int(value)!=value: raise ValueError('Column number must be an integer starting at 1')
                value=int(value)-1
        out[key]=value
    lower=out.get('low'); upper=out.get('high')
    if lower is not None:
        allow_zero=kind in ('beta','weibull','lognormal') and morphology
        if lower<0 or (lower==0 and not allow_zero): raise ValueError('Lower bound must be positive')
        if not upper>lower: raise ValueError('Upper bound must exceed lower bound')
        if morphology and upper>1: raise ValueError('Shape coefficient must be in (0, 1]')
    if kind=='constant' and (out['value']<=0 or (morphology and out['value']>1)): raise ValueError('Value must be positive; shape coefficient must not exceed 1')
    for key in ('std','sigma'):
        if key in out and out[key]<0: raise ValueError('Standard deviation must be nonnegative')
    if kind=='truncated_normal' and out['std']==0 and not lower<=out['mean']<=upper: raise ValueError('Mean must lie within the bounds when deviation is zero')
    for key in ('a','b','scale','shape'):
        if key in out and out[key]<=0: raise ValueError('Shape and scale must be positive')
    return out


def description(kind,morphology=False):
    return {
        'constant':'One target value for all grains.',
        'uniform':'Values within the bounds are equally likely.',
        'truncated_normal':'Normal distribution within the specified bounds.',
        'lognormal':('Lognormal conditioned on the specified shape bounds.' if morphology else 'Parameters of the natural logarithm of diameter.'),
        'weibull':('F(x) = 1 - exp[-(x/lambda)^k].\nShape values are conditioned on the specified bounds.' if morphology else 'F(D) = 1 - exp[-(D/lambda)^k].\nk: shape; lambda: scale in model units.'),
        'beta':'Shape alpha, beta; values within the bounds.',
        'empirical':'One observation per row; optional header.\nComma-separated, decimal point.'
    }[kind]
