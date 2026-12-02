param(
 [Parameter(Mandatory=$true)][string]$Id,
 [Parameter(Mandatory=$true)][string]$Name,
 [Parameter(Mandatory=$true)][string]$ProgressPath,
 [string]$RegistryPath,
 [switch]$NoLaunch
)
$ErrorActionPreference='Stop'
$widgetRoot = [IO.Path]::GetDirectoryName($PSCommandPath)
if (-not $RegistryPath) { $RegistryPath=Join-Path $widgetRoot 'jobs.json' }
$RegistryPath=[IO.Path]::GetFullPath($RegistryPath)
$ProgressPath=[IO.Path]::GetFullPath($ProgressPath)
$mutex=New-Object Threading.Mutex($false, 'Local\SisuanProgressRegistry')
$locked=$false
try {
 $locked=$mutex.WaitOne(10000)
 if (-not $locked) {throw 'Registry is busy. Retry registration.'}
 $entries=@();$archived=@()
 if(Test-Path -LiteralPath $RegistryPath) {$existing=Get-Content -LiteralPath $RegistryPath -Raw | ConvertFrom-Json;$entries=@($existing.jobs | Where-Object {$_.id -ne $Id});$archived=@($existing.archived_jobs | Where-Object {$_ -and $_.id -ne $Id})}
 $entries+=@{id=$Id;name=$Name;progress_path=$ProgressPath}
 $json=@{jobs=$entries;archived_jobs=$archived}|ConvertTo-Json -Depth 10
 $directory=Split-Path $RegistryPath -Parent
 New-Item -ItemType Directory -Force $directory | Out-Null
 $tempFile=Join-Path $directory ('jobs.'+[Guid]::NewGuid().ToString('N')+'.tmp')
 [IO.File]::WriteAllText($tempFile,$json,[Text.UTF8Encoding]::new($false))
 if(Test-Path -LiteralPath $RegistryPath){[IO.File]::Replace($tempFile,$RegistryPath,($RegistryPath+'.previous'))}else{[IO.File]::Move($tempFile,$RegistryPath)}
} finally {if($locked){$mutex.ReleaseMutex()};$mutex.Dispose()}
if(-not $NoLaunch){Start-Process -FilePath (Join-Path $widgetRoot 'ProgressWidget.exe') -ArgumentList @('--registry',('"'+$RegistryPath+'"')) -WindowStyle Normal}
