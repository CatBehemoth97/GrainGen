import json
import os
import tempfile
import shutil
import time
from abaqusGui import *
import subprocess
from engine.controller import python_executable, ROOT


def cancel_preview(dialog):
    if dialog.diagram_timer is not None:
        getAFXApp().removeTimeout(dialog.diagram_timer)
        dialog.diagram_timer = None
    if dialog.preview_job:
        process, folder = dialog.preview_job
        dialog.preview_job = None
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=2)
        shutil.rmtree(folder, ignore_errors=True)
    dialog.pending_snapshot = None


def forget_source(dialog):
    cancel_preview(dialog)
    if dialog.preview_source is not None:
        shutil.rmtree(dialog.preview_source[1], ignore_errors=True)
        dialog.preview_source = None
    dialog.part_request = None
    dialog.last_snapshot = dialog.failed_snapshot = None
    dialog.preview_title.setText('100-grain sample')
    dialog.preview_button.setText('Preview selected Part')


def source_shape(dialog, key):
    if dialog.preview_source is None:
        folder = tempfile.mkdtemp(prefix='GrainGen-domain-')
        dialog.preview_source = key, folder, time.monotonic()
        model, part, mode = key[:3]
        # Kernel access in the GUI only exposes repositories. Read the actual
        # geometry through the same CAE adapters that generate the partitions.
        sendCommand("import sys; sys.path.insert(0, %r) if %r not in sys.path else None; "
                    "import vp_abaqus.preview; vp_abaqus.preview.snapshot(%r,%r,%r,%r)"
                    % (ROOT,ROOT,model,part,mode,folder))
    _, folder, started = dialog.preview_source
    path = os.path.join(folder,'domain.json')
    if not os.path.isfile(path):
        if time.monotonic()-started > 60:
            raise ValueError('Part read timed out. Return to the sample and try again.')
        return None
    with open(path,encoding='utf-8') as stream:
        shape = json.load(stream)
    if 'error' in shape:
        raise ValueError(shape['error'])
    return shape


def start_preview(payload, executable, source_folder):
    folder = tempfile.mkdtemp(prefix='render-', dir=source_folder)
    try:
        with open(os.path.join(folder,'request.json'),'w',encoding='utf-8') as stream:
            json.dump(payload,stream)
        env = {k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONHOME','PYTHONPATH')}
        process = subprocess.Popen(
            [python_executable(executable), '-I', '-B', os.path.join(ROOT,'gui','preview_worker.py')],
            cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return process, folder
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


class DrawingBehavior:
    def update_drawing(self,is2d,request_part=False):
        if not self.drawing_active:return
        try:
            key = (self.form.model.getValue(),self.form.part.getValue(),
                   self.form.mode.getValue(),self.mesh_info.getText())
            size=self.form.diameter_fields.collect()
            fields=self.form.circularity_fields if is2d else self.form.sphericity_fields
            enabled=self.form.morph_enabled.getValue() if is2d else self.form.sphericity_enabled.getValue()
            morph=fields.collect() if enabled else None
            regularization=self.form.regularization()
            weights = [float(kw.getValue()) for kw in self.form.objective_weights]
            if any(not 0 <= x < float('inf') for x in weights):
                raise ValueError('Check optimization weights')
            payload = dict(size=size, morphology=morph, seed=self.form.seed.getValue(),
                           iterations=self.form.iterations.getValue(),
                           tolerance=self.form.tolerance.getValue(),
                           shape_tolerance=self.form.shape_tolerance.getValue(),
                           engine_mode=self.form.engine_mode.getValue(),
                           coefficients=weights, width=366, height=300,
                           dimension=2 if is2d else 3, regularization=regularization)
            executable = self.form.engine_python.getValue().strip()
            files = []
            for spec in (size,morph):
                if spec and spec['type']=='empirical':
                    spec['path'] = os.path.abspath(spec['path'])
                    files.append(os.path.getmtime(spec['path']))
            timeout = self.form.engine_timeout.getValue()
            # A click authorizes exactly one fit for this source and these inputs.
            # The live sample never needs a valid Part or a valid manual count.
            if request_part or self.part_request is not None:
                count_key = None if self.form.auto_count.getValue() else self.form.manual_count.getValue()
                signature = json.dumps((key,count_key,payload,files,executable,timeout),sort_keys=True)
                if request_part:
                    self.part_request = signature
                    self.preview_title.setText('Selected Part')
                    self.preview_button.setText('Back to sample')
                elif self.part_request != signature:
                    forget_source(self)
            if self.part_request is not None:
                snapshot = self.part_request
                payload['count'] = self.form.grain_count()
            else:
                options=payload.pop('regularization')
                if options and options['mode']=='Relative':
                    payload['face_quality']=min(100.,options['edge' if is2d else 'area'])
                payload.update(sample=True, count=100, engine_mode='External',
                               iterations=min(payload['iterations'],3 if is2d else 1),
                               tolerance=.03, shape_tolerance=.02)
                snapshot = json.dumps((payload,files,executable),sort_keys=True)
            if self.pending_snapshot != snapshot:
                if self.pending_snapshot is not None:
                    cancel_preview(self)
                if snapshot == self.failed_snapshot:
                    return
                self.failed_snapshot = None
                if snapshot == self.last_snapshot:
                    if self.diagram_label.getText():
                        self.diagram_label.setText('')
                        self.diagram_label.setIcon(self.diagram_icon)
                    if self.diagram_status.getText() != self.last_status:
                        self.diagram_status.setText(self.last_status)
                    return
                self.pending_snapshot = snapshot
                self.diagram_timer = getAFXApp().addTimeout(1 if request_part else 350,self,self.ID_DRAWING)
                self.diagram_label.setIcon(None)
                self.diagram_label.setText('Updating...')
                self.diagram_status.setText('Computing the selected Part preview...' if self.part_request
                                            else 'Updating the 100-grain sample...')
                return
            if self.diagram_timer is not None:
                return
            if self.preview_job is None:
                folder = None
                if self.part_request is not None:
                    shape = source_shape(self,key)
                    if shape is None:
                        self.diagram_timer = getAFXApp().addTimeout(100,self,self.ID_DRAWING)
                        return
                    payload['shape'] = shape
                    folder = self.preview_source[1]
                self.preview_job = start_preview(payload, executable, folder)
                self.pending_since = time.monotonic()
            process, folder = self.preview_job
            if process.poll() is None:
                if time.monotonic() - self.pending_since > (timeout if self.part_request else 45):
                    raise ValueError('Preview timed out. Check distributions.')
                self.diagram_timer = getAFXApp().addTimeout(100,self,self.ID_DRAWING)
                return
            if process.returncode:
                raise ValueError('Preview worker failed. Check external Python.')
            with open(os.path.join(folder,'result.json'),encoding='utf-8') as stream:
                info = json.load(stream)
            if 'error' in info:
                raise ValueError(info['error'])
            icon = afxCreateIcon(os.path.join(folder,'preview.png'))
            if icon is None:
                raise ValueError('Could not load preview')
            icon.create()
            previous = self.diagram_icon
            self.diagram_label.setText('')
            self.diagram_label.setIcon(icon)
            self.diagram_icon = icon
            if previous is not None:
                previous.destroy()
            label = 'circularity' if is2d else 'sphericity'
            self.last_status = '%d grains | Mean %s %.3f\nSize RMS error %.1f%%' % (
                info['count'],label,info['mean_'+label],100*info['size_error'])
            if info['cropped']:
                self.last_status = 'Part surface | %d grains before cropping\nNative cleanup may change boundaries.' % info['count']
            self.diagram_status.setText(self.last_status)
            self.last_snapshot = snapshot
            self.failed_snapshot = None
            cancel_preview(self)
        except Exception as error:
            cancel_preview(self)
            self.failed_snapshot = locals().get('snapshot')
            if self.failed_snapshot is None and self.part_request is not None:
                forget_source(self)
            self.diagram_label.setIcon(None)
            self.diagram_label.setText('Preview unavailable')
            self.diagram_status.setText(str(error)[:60]+'\n'+str(error)[60:120])

    def on_drawing_timeout(self,sender,selector,data):
        self.diagram_timer=None
        if not self.drawing_active or self.form.workflow.getValue()!='Generate grains':return 1
        self.update_drawing(self.form.mode.getValue()=='2D')
        return 1

    def show(self):
        self.drawing_active=True
        AFXDataDialog.show(self)

    def hide(self):
        self.drawing_active=False
        forget_source(self)
        # Keep the icon with the retained dialog; it can be painted again when
        # reopened. Do not destroy a resource during native form deactivation.
        self.pending_snapshot=None
        AFXDataDialog.hide(self)
