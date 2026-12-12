"""Abaqus discovers this registration file inside abaqus_plugins."""
import os
import sys
from abaqusGui import getAFXApp,AFXMode
from abaqusConstants import ALL

plugin_dir=os.path.dirname(os.path.abspath(__file__))
if plugin_dir not in sys.path: sys.path.insert(0,plugin_dir)
from gui.main_form import VoronoiForm

getAFXApp().getAFXMainWindow().getPluginToolset().registerGuiMenuButton(
    buttonText='GrainGen',object=VoronoiForm(getAFXApp().getAFXMainWindow().getPluginToolset()),
    messageId=AFXMode.ID_ACTIVATE,icon=None,
    kernelInitString='import sys; sys.path.insert(0, %r); import voronoi_kernel'%plugin_dir,
    applicableModules=ALL,version='0.11.0',author='GrainGen contributors',
    description='Grain geometry, regularization and zero-thickness cohesive interfaces',helpUrl='')
