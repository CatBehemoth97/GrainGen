[CmdletBinding()]
param([string]$Compiler = 'zig')
$ErrorActionPreference = 'Stop'
$zig = (Get-Command $Compiler -CommandType Application -ErrorAction Stop).Source
$version = & $zig version
if ($LASTEXITCODE -ne 0 -or $version -ne '0.13.0') {
    throw 'Build GrainGen with Zig 0.13.0 for Windows x86_64. Use -Compiler to specify zig.exe.'
}
$bin = Join-Path $PSScriptRoot 'bin'
New-Item -ItemType Directory -Force -Path $bin | Out-Null
$out = Join-Path $bin 'grain_native.dll'
$voro = Join-Path $PSScriptRoot 'vendor/voro++-0.4.6/src'
$units = @('cell','common','container','unitcell','v_compute','c_loops','v_base','wall','pre_container','container_prd')
$sources = @('src/native.cpp','src/validation.cpp','src/sparse.cpp') | ForEach-Object {Join-Path $PSScriptRoot $_}
$sources += @($units | ForEach-Object { Join-Path $voro ($_ + '.cc') })
& $zig c++ -std=c++11 -O3 -DNDEBUG -shared -s -target x86_64-windows-gnu -I $voro @sources -o $out
if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $out)) { throw 'Native engine build failed.' }
Get-FileHash -Algorithm SHA256 -LiteralPath $out
