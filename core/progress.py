"""Observable run stages, with an optional independent progress window."""
import functools
import json
import os
import subprocess
import tempfile
import time
import uuid


class Progress:
    def __init__(self,path=None,show_window=False,python_path=''):
        self.path=path or os.path.join(tempfile.gettempdir(),'voronoi_run_'+uuid.uuid4().hex,'progress.json')
        self.started=time.time();self.last_write=0;self.last_stage=None;self.history=[]
        self._warned_io=False
        try:os.makedirs(os.path.dirname(os.path.abspath(self.path)),exist_ok=True)
        except OSError as error:self._io_warning(error)
        self.viewer=None
        if os.path.isfile(self.path):
            try:
                with open(self.path,encoding='utf-8') as stream:self.started=json.load(stream)['started']
            except (OSError,ValueError,KeyError):pass
        if show_window and os.environ.get('VORONOI_PROGRESS_UI','1')!='0':
            try:
                from engine.controller import python_executable,ROOT
                executable=python_executable(python_path)
                self('starting',detail='Preparing the model')
                environment={k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONHOME','PYTHONPATH','TCL_LIBRARY','TK_LIBRARY')}
                with open(self.path+'.viewer.log','w',encoding='utf-8') as log:
                    self.viewer=subprocess.Popen([executable,'-I',os.path.join(ROOT,'engine','progress_view.py'),'--file',self.path],
                        stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                        env=environment,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            except (OSError,ValueError) as error:print('GrainGen progress window: '+str(error),flush=True)

    def __call__(self,stage,current=None,total=None,detail='',status='running',force=False):
        now=time.time()
        if not force and stage==self.last_stage and now-self.last_write<0.25:return
        event={'stage':stage,'current':current,'total':total,'detail':detail,'status':status,
            'started':self.started,'updated':now,'elapsed_seconds':now-self.started,'pid':os.getpid()}
        self._publish(event)
        try:
            with open(self.path+'.jsonl','a',encoding='utf-8') as stream:stream.write(json.dumps(event)+'\n')
        except OSError as error:self._io_warning(error)
        if stage!=self.last_stage or status!='running':
            print('GrainGen: %s%s%s'%(stage,' - '+detail if detail else '',
                ' (%s/%s)'%(current,total) if total else ''),flush=True)
            self.history.append({'stage':stage,'elapsed_seconds':event['elapsed_seconds']})
        self.last_stage=stage;self.last_write=now

    def _io_warning(self,error):
        # Progress is optional: an inaccessible status/log file must never abort
        # geometry generation or replace the original calculation exception.
        if not self._warned_io:
            print('GrainGen progress file unavailable; calculation continues: '+str(error),flush=True)
            self._warned_io=True

    def _publish(self,event):
        temporary=self.path+'.'+str(os.getpid())+'.tmp'
        try:
            with open(temporary,'w',encoding='utf-8') as stream:json.dump(event,stream)
            for attempt in range(4):
                try:
                    os.replace(temporary,self.path)
                    return
                except PermissionError:
                    if attempt==3:raise
                    time.sleep(0.01*(2**attempt))
        except OSError as error:self._io_warning(error)
        finally:
            try:os.remove(temporary)
            except OSError:pass


def tracked_run(function):
    @functools.wraps(function)
    def wrapped(*args,**kwargs):
        progress=Progress(show_window=kwargs.pop('show_progress',True),python_path=kwargs.get('engine_python',''))
        try:
            result=function(*args,progress=progress,**kwargs)
            result['report']['progress_file']=progress.path
            progress('complete',1,1,'Geometry and exports are ready',status='complete',force=True)
            return result
        except BaseException as error:
            progress('failed',detail=str(error),status='failed',force=True)
            raise
    return wrapped
