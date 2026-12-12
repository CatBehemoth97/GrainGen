"""Package the Git index and the tested Windows DLL into separate ZIPs."""
from hashlib import sha256
from pathlib import Path, PurePosixPath
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist'
DLL = 'engine/bin/grain_native.dll'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def main():
    if git('diff', '--name-only'):
        raise SystemExit('Stage intended edits or restore the tested checkout before packaging.')
    names = git('ls-files', '-z').decode('utf-8').strip('\0').split('\0')
    files = {}
    for name in sorted(names):
        path = ROOT / name
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 2_000_000:
            raise SystemExit('Unexpected source file: ' + name)
        if (name.startswith(('engine/bin/', 'engine/runtime_packages/', 'tools/build-cache/'))
                or name == 'engine/runtime.json'
                or (name.startswith('examples/output/') and name != 'examples/output/regularization_verification.json')
                or PurePosixPath(name).suffix.lower() not in
                {'', '.py', '.hh', '.cc', '.cpp', '.ps1', '.md', '.json', '.png', '.txt', '.yml'}):
            raise SystemExit('Review file before releasing: ' + name)
        files[name] = path.read_bytes()
    for name in ['LICENSE', 'engine/vendor/voro++-0.4.6/LICENSE', 'engine/THIRD_PARTY.md',
                 'engine/cad-requirements.txt', 'install.ps1', 'grainGen_plugin.py']:
        if name not in files:
            raise SystemExit('Missing file: ' + name)
    version = re.search(rb"version='([0-9.]+)'", files['grainGen_plugin.py']).group(1).decode()
    base = 'GrainGen-' + version
    binary = (ROOT / DLL).read_bytes()
    if not binary.startswith(b'MZ') or b'.pdb' in binary.lower():
        raise SystemExit('Rebuild the release DLL with engine/build.ps1.')
    for name, data in [*files.items(), (DLL, binary)]:
        if re.search(rb'(?i)[a-z]:[\\/]+(?:users|documents and settings)[\\/]|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----', data):
            raise SystemExit('Private data in ' + name)
    OUT.mkdir(exist_ok=True)
    lines = []
    for kind in ['source', 'windows-x64']:
        if kind == 'windows-x64':
            files[DLL] = binary
        bundle = OUT / (base + '-' + kind + '.zip')
        with zipfile.ZipFile(bundle, 'w') as archive:
            for name, data in sorted(files.items()):
                entry = zipfile.ZipInfo(base + '/' + name)
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        with zipfile.ZipFile(bundle) as archive:
            if archive.testzip() is not None:
                raise SystemExit('Corrupt archive: ' + bundle.name)
        lines.append(sha256(bundle.read_bytes()).hexdigest() + '  ' + bundle.name)
    (OUT / 'SHA256SUMS.txt').write_text('\n'.join(lines) + '\n', encoding='ascii', newline='\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
