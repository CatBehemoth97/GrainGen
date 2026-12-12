import json
import os
import tempfile
import unittest
from unittest import mock
from core.progress import Progress,tracked_run
from core.generator import generate
from core.tessellation import Domain


class ProgressTests(unittest.TestCase):
    def test_transient_replace_lock_retries(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Progress(os.path.join(folder,'progress.json'))
            replace=os.replace
            attempts=[]
            def locked_once(source,target):
                attempts.append(target)
                if len(attempts)==1:raise PermissionError('sharing violation')
                return replace(source,target)
            with mock.patch('core.progress.os.replace',side_effect=locked_once):
                p('complete',status='complete',force=True)
            self.assertEqual(len(attempts),2)
            with open(p.path) as stream:self.assertEqual(json.load(stream)['status'],'complete')
            self.assertFalse(os.path.exists(p.path+'.'+str(os.getpid())+'.tmp'))

    def test_persistent_replace_lock_does_not_abort_generation(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Progress(os.path.join(folder,'progress.json'))
            with mock.patch('core.progress.os.replace',side_effect=PermissionError('locked')),mock.patch('core.progress.time.sleep'):
                result=generate(Domain(bounds=((0,0,0),(2,2,2))),8,max_iterations=0,progress=p)
            self.assertTrue(result['report']['valid'])
            self.assertTrue(p.history)
            self.assertFalse(os.path.exists(p.path+'.'+str(os.getpid())+'.tmp'))
            p('complete',status='complete',force=True)
            with open(p.path) as stream:self.assertEqual(json.load(stream)['status'],'complete')

    def test_log_failure_does_not_abort(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Progress(os.path.join(folder,'progress.json'))
            os.mkdir(p.path+'.jsonl')
            p('complete',status='complete',force=True)
            with open(p.path) as stream:self.assertEqual(json.load(stream)['status'],'complete')

    def test_unwritable_progress_directory_preserves_calculation_error(self):
        with tempfile.TemporaryDirectory() as folder:
            blocking=os.path.join(folder,'file')
            with open(blocking,'w') as stream:stream.write('not a directory')
            path=os.path.join(blocking,'progress.json')
            p=Progress(path)
            p('sampling')
            @tracked_run
            def calculate(progress):raise ValueError('original calculation error')
            with mock.patch('core.progress.Progress',return_value=p):
                with self.assertRaisesRegex(ValueError,'original calculation error'):calculate(show_progress=False)

    @unittest.skipUnless(os.name=='nt','Windows file sharing regression')
    def test_actual_windows_reader_lock(self):
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,
            wintypes.LPVOID,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
        kernel.CreateFileW.restype=wintypes.HANDLE
        kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        kernel.CloseHandle.restype=wintypes.BOOL
        with tempfile.TemporaryDirectory() as folder:
            p=Progress(os.path.join(folder,'progress.json'))
            p('sampling',force=True)
            # Allow reading/writing but deny deletion/replacement, like a reader
            # without FILE_SHARE_DELETE. The old implementation raises WinError 5.
            handle=kernel.CreateFileW(p.path,0x80000000,3,None,3,0,None)
            self.assertNotEqual(handle,ctypes.c_void_p(-1).value)
            try:
                p('validation',force=True)
                with open(p.path) as stream:self.assertEqual(json.load(stream)['stage'],'sampling')
            finally:kernel.CloseHandle(handle)
            p('complete',status='complete',force=True)
            with open(p.path) as stream:self.assertEqual(json.load(stream)['status'],'complete')

    def test_stages_and_completion_are_observable(self):
        with tempfile.TemporaryDirectory(dir=os.path.abspath('examples/output')) as folder:
            p=Progress(os.path.join(folder,'progress.json'))
            generate(Domain(bounds=((0,0,0),(2,2,2))),8,max_iterations=1,
                sphericity={'type':'constant','value':0.8},progress=p)
            p('complete',1,1,status='complete',force=True)
            with open(p.path,encoding='utf-8') as f:final=json.load(f)
            with open(p.path+'.jsonl',encoding='utf-8') as f:events=[json.loads(line) for line in f]
            self.assertEqual(final['status'],'complete')
            stages={e['stage'] for e in events}
            self.assertTrue({'sampling','size_fitting','sphericity_fitting','validation','complete'}<=stages)
            self.assertTrue(all(b['elapsed_seconds']>=a['elapsed_seconds'] for a,b in zip(events,events[1:])))
