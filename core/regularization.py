"""Relative cleanup criteria; independent of the native CAD repair backend."""
import math


def small_edge_threshold(dimension,total_measure,grain_count,relative_length=0.25):
    """Grain-scaled criterion documented by Neper's sel/rsel options.

    This defines a threshold only, not Neper's edge-collapse algorithm.
    """
    if dimension not in (2,3) or total_measure<=0 or grain_count<1 or relative_length<=0:
        raise ValueError('Invalid relative regularization threshold')
    coefficient=0.25 if dimension==3 else 0.125
    return coefficient*relative_length*(total_measure/grain_count)**(1/dimension)


def normal_spread_degrees(normals):
    normalized=[]
    for n in normals:
        length=math.sqrt(sum(v*v for v in n))
        if length<=0: raise ValueError('Zero face normal')
        normalized.append(tuple(v/length for v in n))
    worst=0.0
    for i,a in enumerate(normalized):
        for b in normalized[i+1:]:
            cosine=max(-1,min(1,sum(x*y for x,y in zip(a,b))))
            worst=max(worst,math.degrees(math.acos(cosine)))
    return worst
