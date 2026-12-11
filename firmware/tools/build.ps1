<#
.SYNOPSIS
  Build the servo_driver firmware on Windows with the tools the VS Code Raspberry Pi Pico extension installed
  (the same as rc_usb's tools\build.ps1).
.EXAMPLE
  tools\build.ps1            # build\servo_driver.uf2
  tools\build.ps1 -Clean
  tools\build.ps1 -Load      # build, then load it with picotool (the board may be running this firmware or in BOOTSEL)
#>
param(
    [switch]$Clean,
    [switch]$Load
)
$ErrorActionPreference = 'Continue'   # cmake writes warnings to stderr; exit codes are checked below
$fw = Split-Path -Parent $PSScriptRoot
$pico = Join-Path $env:USERPROFILE '.pico-sdk'
$env:PATH = @(
    (Join-Path $pico 'cmake\v4.3.4\bin'),
    (Join-Path $pico 'ninja\v1.13.2'),
    (Join-Path $pico 'toolchain\15_2_Rel1\bin'),
    $env:PATH
) -join ';'

$out = Join-Path $fw 'build'
if ($Clean -and (Test-Path $out)) { Remove-Item -Recurse -Force $out }
cmake -S $fw -B $out -G Ninja "-DCMAKE_BUILD_TYPE=Release"
if ($LASTEXITCODE -ne 0) { throw "cmake configure failed" }
cmake --build $out
if ($LASTEXITCODE -ne 0) { throw "build failed" }
$uf2 = Join-Path $out 'servo_driver.uf2'
Get-Item $uf2 | ForEach-Object { "{0}  {1:N0} bytes" -f $_.FullName, $_.Length }
if ($Load) {
    $picotool = Join-Path $pico 'picotool\2.3.1\picotool\picotool.exe'
    & $picotool load -f -x $uf2
    if ($LASTEXITCODE -ne 0) { throw "picotool load failed" }
}
