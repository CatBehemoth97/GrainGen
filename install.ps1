[CmdletBinding()]
param(
    [string]$Destination = (Join-Path $env:USERPROFILE 'abaqus_plugins\GrainGen'),
    [string]$EnginePython = '',
    [string]$Wheelhouse = '',
    [string]$Compiler = 'zig'
)
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')
$dest = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Destination).TrimEnd('\')
if (($dest + '\').StartsWith($root + '\',[StringComparison]::OrdinalIgnoreCase) -or
    ($root + '\').StartsWith($dest + '\',[StringComparison]::OrdinalIgnoreCase)) {
    throw 'Choose an installation folder outside the source tree.'
}
if ((Test-Path -LiteralPath $dest) -and !(Test-Path -LiteralPath (Join-Path $dest 'grainGen_plugin.py'))) {
    if (!(Test-Path -LiteralPath $dest -PathType Container) -or (Get-ChildItem -LiteralPath $dest -Force | Select-Object -First 1)) {
        throw 'Destination is not empty and does not contain a GrainGen installation.'
    }
}
$python = & (Join-Path $root 'engine/setup.ps1') -EnginePython $EnginePython -Wheelhouse $Wheelhouse -Compiler $Compiler
New-Item -ItemType Directory -Force -Path $dest | Out-Null
foreach ($dir in 'core','gui','vp_abaqus','engine','examples') {
    $folder = Join-Path $dest $dir
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    Get-ChildItem -LiteralPath (Join-Path $root $dir) -File -Filter '*.py' | Copy-Item -Destination $folder -Force
}
foreach ($item in 'grainGen_plugin.py','voronoi_kernel.py','LICENSE','README.md','CHANGELOG.md',
                  'engine/THIRD_PARTY.md','engine/vendor/voro++-0.4.6/LICENSE','engine/bin/grain_native.dll',
                  'examples/output/regularization_verification.json') {
    $path = Join-Path $dest $item
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $path) | Out-Null
    Copy-Item -LiteralPath (Join-Path $root $item) -Destination $path -Force
}
foreach ($dir in 'docs','engine/notices','engine/runtime_packages') {
    $path = Join-Path $dest $dir
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $path) | Out-Null
    Copy-Item -LiteralPath (Join-Path $root $dir) -Destination (Split-Path -Parent $path) -Recurse -Force
}
@{python=$python} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $dest 'engine/runtime.json') -Encoding utf8
Write-Output "Installed GrainGen in $dest. Restart Abaqus/CAE."
