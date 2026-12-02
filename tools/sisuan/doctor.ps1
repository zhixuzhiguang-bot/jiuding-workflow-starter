$ErrorActionPreference='Stop'
$temporary=Join-Path ([IO.Path]::GetTempPath()) ('sisuan-doctor-'+[Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $temporary | Out-Null
try {
 $binary=Join-Path $temporary 'ProgressWidget.exe'
 & (Join-Path $PSScriptRoot 'build.ps1') -OutputPath $binary
 $result=Join-Path $temporary 'test.json'
 $process=Start-Process -FilePath $binary -ArgumentList @('--self-test',('"'+$result+'"')) -WindowStyle Hidden -Wait -PassThru
 if($process.ExitCode -ne 0){throw 'Self-test failed'}
 $test=Get-Content -LiteralPath $result -Raw | ConvertFrom-Json
 if($test.status -ne 'PASS'){throw 'Self-test status failed'}
 $snapshot=Join-Path $temporary 'snapshot.json'
 $registry=Join-Path $PSScriptRoot 'examples/jobs.example.json'
 $process=Start-Process -FilePath $binary -ArgumentList @('--registry',('"'+$registry+'"'),'--snapshot',('"'+$snapshot+'"')) -WindowStyle Hidden -Wait -PassThru
 if($process.ExitCode -ne 0){throw 'Snapshot failed'}
 $data=Get-Content -LiteralPath $snapshot -Raw | ConvertFrom-Json
 if($data.jobs.Count -ne 1 -or $data.jobs[0].error -or $data.jobs[0].checkpoint.completed -ne 20){throw 'Synthetic checkpoint failed'}
 @{status='PASS';self_test_count=$test.count;synthetic_snapshot='PASS';compiler='NET Framework'} | ConvertTo-Json
} finally {
 if([IO.Path]::GetFullPath($temporary).StartsWith([IO.Path]::GetFullPath([IO.Path]::GetTempPath()))){Remove-Item -LiteralPath $temporary -Recurse -Force}
}
