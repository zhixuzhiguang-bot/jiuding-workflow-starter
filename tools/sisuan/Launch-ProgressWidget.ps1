param([string]$RegistryPath)
$ErrorActionPreference='Stop'
if(-not $RegistryPath){$RegistryPath=Join-Path $PSScriptRoot 'jobs.json'}
if(-not(Test-Path -LiteralPath $RegistryPath)){throw 'Create jobs.json from examples/jobs.example.json, or specify -RegistryPath'}
$binary=Join-Path $PSScriptRoot 'ProgressWidget.exe'
if(-not(Test-Path -LiteralPath $binary)){& (Join-Path $PSScriptRoot 'build.ps1')}
Start-Process -FilePath $binary -ArgumentList @('--registry',('"'+[IO.Path]::GetFullPath($RegistryPath)+'"')) -WindowStyle Normal
