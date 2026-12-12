from __future__ import division
import csv
import math
import random
import io


def sample(spec,n,rng,morphology=False):
    kind=spec.get('type','constant'); result=[]
    values=None
    if kind=='empirical':
        with io.open(spec['path'],'r',encoding='utf-8-sig') as f:
            rows=list(csv.reader(f))
        column=spec.get('column',0)
        if rows:
            try: float(rows[0][column])
            except ValueError: rows=rows[1:]
        values=[float(row[column]) for row in rows if row]
        if not values: raise ValueError('Empirical CSV has no numeric observations')
        if any(not x>0 or math.isinf(x) or (morphology and x>1) for x in values):
            raise ValueError('Empirical observations must be positive and shape coefficients must not exceed 1')
    for _ in range(n):
        if kind=='constant': x=float(spec.get('value',0.8 if morphology else 1.0))
        elif kind=='uniform':
            low,high=float(spec['low']),float(spec['high'])
            if not low<=high: raise ValueError('low must not exceed high')
            x=rng.uniform(low,high)
        elif kind=='lognormal':
            if spec.get('sigma',0.25)<0: raise ValueError('sigma must be nonnegative')
            low,high=spec.get('low',0),spec.get('high',1)
            if morphology and not 0<=low<high<=1: raise ValueError('Shape lognormal requires 0 <= low < high <= 1')
            for attempt in range(10000 if morphology else 1):
                x=rng.lognormvariate(spec.get('mu',0),spec.get('sigma',0.25))
                if not morphology or low<x<=high: break
            else: raise ValueError('Truncated lognormal has negligible acceptance probability')
        elif kind=='weibull':
            scale=float(spec.get('scale',1)); shape=float(spec.get('shape',2))
            if not (scale>0 and shape>0) or any(math.isnan(v) or math.isinf(v) for v in (scale,shape)):
                raise ValueError('Weibull scale and shape must be finite and positive')
            if morphology:
                # Conditional Weibull on [low,high], never clamp samples to 1.
                low,high=float(spec.get('low',0)),float(spec.get('high',1))
                if not 0<=low<high<=1: raise ValueError('Shape Weibull requires 0 <= low < high <= 1')
                left=(low/scale)**shape; right=(high/scale)**shape
                interval_mass=-math.expm1(-(right-left))
                if not interval_mass>0: raise ValueError('Weibull interval is numerically unresolved')
                power=left-math.log1p(-rng.random()*interval_mass)
                x=scale*power**(1/shape)
            else:
                x=rng.weibullvariate(scale,shape)
        elif kind=='truncated_normal':
            low,high=spec['low'],spec['high']; sigma=spec['std']
            if low>high or sigma<0: raise ValueError('Invalid truncated normal bounds/std')
            for attempt in range(10000):
                x=rng.gauss(spec['mean'],sigma)
                if low<=x<=high: break
            else: raise ValueError('Truncated normal has negligible acceptance probability')
        elif kind=='beta' and morphology:
            if spec['a']<=0 or spec['b']<=0: raise ValueError('Beta shapes must be positive')
            low,high=spec.get('low',0),spec.get('high',1)
            if low>=high: raise ValueError('Invalid beta bounds')
            x=low+(high-low)*rng.betavariate(spec['a'],spec['b'])
        elif kind=='empirical': x=rng.choice(values)
        else: raise ValueError('Unsupported distribution: '+kind)
        if math.isnan(x) or math.isinf(x):
            raise ValueError('Distribution produced nonfinite value')
        if x<=0 or (morphology and x>1): raise ValueError('Diameter must be positive; circularity/sphericity must be in (0,1]')
        result.append(x)
    return result


def targets(spec,count,measure,dimension,rng,characteristic=1.0):
    if characteristic<=0: raise ValueError('Characteristic diameter must be positive')
    factor=math.pi/(4 if dimension==2 else 6)
    if count is None or count==0:
        pilot=sample(spec,4096,random.Random(9173))
        count=max(1,int(round(measure/(factor*sum((x*characteristic)**dimension for x in pilot)/len(pilot)))))
    if int(count)!=count or count<1 or count>1000: raise ValueError('Prototype supports 1..1000 grains')
    raw=[d*characteristic for d in sample(spec,int(count),rng)]
    measures=[factor*d**dimension for d in raw]
    scale=measure/sum(measures)
    return {'raw_diameters':raw,'measures':[x*scale for x in measures],
            'diameters':[d*scale**(1/dimension) for d in raw],'normalization_factor':scale}
