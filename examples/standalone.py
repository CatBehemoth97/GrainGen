"""Run from repository root: python examples/standalone.py"""
from __future__ import print_function
import os
import sys
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.tessellation import Domain
from core.generator import generate
from core.export import export_result,export_obj,export_svg


def main():
    output=os.path.join(os.path.dirname(__file__),'output')
    if not os.path.isdir(output): os.makedirs(output)
    for mode,d,n in [('2d',Domain(polygon=[(0,0),(10,0),(10,6),(0,6)]),20),('3d',Domain(bounds=((0,0,0),(3,3,3))),27)]:
        result=generate(d,n,{'type':'lognormal','mu':0,'sigma':0.25},morphology={'type':'constant','value':0.82},max_iterations=4)
        prefix=os.path.join(output,'example_'+mode)
        export_result(prefix,result)
        if mode=='2d': export_svg(prefix+'.svg',d,result['cells'])
        else: export_obj(prefix+'.obj',result['cells'])
        print(mode,result['report'])


if __name__=='__main__': main()
