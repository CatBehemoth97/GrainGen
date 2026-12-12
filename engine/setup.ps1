[CmdletBinding()]
param([string]$EnginePython = '', [string]$Wheelhouse = '', [string]$Compiler = 'zig')
$ErrorActionPreference = 'Stop'
if (!$EnginePython) {
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($launcher) { $EnginePython = & $launcher.Source -3.12 -I -c 'import sys; print(sys.executable)' }
    if (!$EnginePython) { $EnginePython = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe' }
}
if (!(Test-Path -LiteralPath $EnginePython -PathType Leaf)) {
    throw 'Pass -EnginePython with the path to python.exe (CPython 3.12 x64).'
}
$EnginePython = (Resolve-Path -LiteralPath $EnginePython).Path
& $EnginePython -I -c "import sys,struct; sys.exit(0 if sys.implementation.name=='cpython' and sys.version_info[:2]==(3,12) and struct.calcsize('P')==8 and sys.platform=='win32' else 1)"
if ($LASTEXITCODE -ne 0) { throw 'The STEP runtime requires Windows and CPython 3.12 x64.' }

if (!(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'bin/grain_native.dll'))) {
    Write-Host 'Building the native engine from source. Use the Windows release ZIP to skip compilation.'
    & (Join-Path $PSScriptRoot 'build.ps1') -Compiler $Compiler | Out-Host
}
$target = Join-Path $PSScriptRoot 'runtime_packages'
$requirements = Join-Path $PSScriptRoot 'cad-requirements.txt'
$stamp = Join-Path $target 'requirements.sha256'
$digest = (Get-FileHash -LiteralPath $requirements -Algorithm SHA256).Hash
if (!(Test-Path -LiteralPath $stamp) -or (Get-Content -LiteralPath $stamp -Raw).Trim() -ne $digest) {
    $extra = @()
    if ($Wheelhouse) { $extra = @('--no-index','--find-links',(Resolve-Path -LiteralPath $Wheelhouse).Path) }
    & $EnginePython -I -m pip --disable-pip-version-check install --only-binary=:all: --no-deps --require-hashes --no-compile --upgrade --target $target -r $requirements @extra | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'CAD dependency installation failed. Check pip and network access.' }
}
$root = Split-Path -Parent $PSScriptRoot
& $EnginePython -I -B -c 'import sys; sys.path[:0]=sys.argv[1:]; from engine.native import NativeEngine; NativeEngine(); from OCP.STEPControl import STEPControl_Writer; from OCP.BRepMesh import BRepMesh_IncrementalMesh' $root $target
if ($LASTEXITCODE -ne 0) { throw 'Could not load the native engine or CAD libraries.' }
Set-Content -LiteralPath $stamp -Value $digest -Encoding ascii
Write-Output $EnginePython
