"""Abaqus File > Run Script; creates test Parts, without partitions."""
from abaqus import mdb,session
from abaqusConstants import TWO_D_PLANAR,THREE_D,DEFORMABLE_BODY

name='VoronoiDemo'
if name in mdb.models: raise ValueError('VoronoiDemo already exists; rename it before rerunning')
model=mdb.Model(name=name)
sketch=model.ConstrainedSketch(name='rectangle',sheetSize=30)
sketch.rectangle(point1=(0,0),point2=(10,6))
part=model.Part(name='Rectangle',dimensionality=TWO_D_PLANAR,type=DEFORMABLE_BODY)
part.BaseShell(sketch=sketch)
block=model.Part(name='Block',dimensionality=THREE_D,type=DEFORMABLE_BODY)
block.BaseSolidExtrude(sketch=sketch,depth=4)
del model.sketches['rectangle']
session.viewports[session.currentViewportName].setValues(displayedObject=part)
