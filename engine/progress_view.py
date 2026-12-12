"""Independent Tk window stays responsive while CAE performs native CAD work."""
import argparse
import json
import os
import time
import tkinter as tk
from tkinter import ttk

LABELS={'starting':'Preparing the model','reading_domain':'Reading source geometry',
 'regularization':'Improving grain geometry','edge_collapse':'Collapsing short edges',
 'geometry_check':'Checking CAD geometry','face_quality':'Improving small interfaces','sampling':'Preparing grain distributions','size_fitting':'Fitting grain sizes',
 'sphericity_fitting':'Fitting sphericity','circularity_fitting':'Fitting circularity',
 'validation':'Checking the generated structure','transport_validation':'Checking received geometry',
 'copy':'Copying source Part','topology':'Preparing shared faces and edges',
 'native_edges':'Creating geometric edges','native_faces':'Creating geometric faces',
 'native_solids':'Building solid grains','native_verification':'Checking native geometry',
 'outside':'Preparing exact crop','crop':'Cropping to the source shape',
 'crop_statistics':'Measuring cropped grains','crop_surfaces':'Measuring grain boundaries','cleanup':'Cleaning small entities',
 'stable_increment':'Abaqus/Explicit Data Check',
 'mesh':'Generating mesh','export':'Writing result files','complete':'Completed',
 'failed':'Calculation failed','external_geometry':'Building geometry outside Abaqus',
 'import_geometry':'Importing the partitioned solid','mesh_topology':'Finding mesh interfaces',
 'mesh_split':'Separating interface nodes','mesh_import':'Creating the cohesive mesh Part'}


class Window:
    def __init__(self,path):
        self.path=path;self.done=False
        self.root=tk.Tk();self.root.title('GrainGen - Progress');self.root.geometry('560x220')
        self.stage=tk.StringVar(value='Preparing the calculation...');self.detail=tk.StringVar();self.elapsed=tk.StringVar()
        frame=ttk.Frame(self.root,padding=20);frame.pack(fill='both',expand=True)
        ttk.Label(frame,textvariable=self.stage,font=('Segoe UI',12,'bold')).pack(anchor='w')
        self.bar=ttk.Progressbar(frame,mode='indeterminate');self.bar.pack(fill='x',pady=14)
        ttk.Label(frame,textvariable=self.detail,wraplength=510).pack(anchor='w')
        ttk.Label(frame,textvariable=self.elapsed).pack(anchor='w',pady=7)
        ttk.Label(frame,text='Closing this window hides progress. The calculation continues.').pack(anchor='w')
        self.bar.start(20);self.root.after(100,self.refresh)

    def refresh(self):
        try:
            # Release the Windows file handle before parsing or updating Tk.
            with open(self.path,encoding='utf-8') as stream:payload=stream.read()
            event=json.loads(payload)
            self.stage.set(LABELS.get(event['stage'],event['stage']))
            current,total=event.get('current'),event.get('total')
            if total and current is not None:
                self.bar.stop();self.bar.configure(mode='determinate',maximum=total,value=current)
                suffix=' (%s / %s)'%(current,total)
            else:
                if self.bar['mode']!='indeterminate':self.bar.configure(mode='indeterminate');self.bar.start(20)
                suffix=''
            self.detail.set(event.get('detail','')+suffix)
            elapsed=max(0,int(time.time()-event['started']));self.elapsed.set('Elapsed: %02d:%02d'%(elapsed//60,elapsed%60))
            if event['status'] in ('complete','failed'):
                self.bar.stop()
                if not self.done and event['status']=='complete':self.root.after(8000,self.root.destroy)
                self.done=True
        except (OSError,ValueError,KeyError):pass
        self.root.after(300,self.refresh)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--file',required=True);parser.add_argument('--self-test',action='store_true')
    args=parser.parse_args();window=Window(args.file)
    if args.self_test:
        window.root.withdraw();window.refresh();window.root.update()
        assert window.stage.get()!='Preparing the calculation...'
        window.root.destroy()
    else:window.root.mainloop()
