param([string]$OutputPath)
$ErrorActionPreference='Stop'
$compiler=Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
if(-not(Test-Path -LiteralPath $compiler)){$compiler=Join-Path $env:WINDIR 'Microsoft.NET/Framework/v4.0.30319/csc.exe'}
if(-not(Test-Path -LiteralPath $compiler)){throw '.NET Framework C# compiler not found'}
if(-not $OutputPath){$OutputPath=Join-Path $PSScriptRoot 'ProgressWidget.exe'}
& $compiler /nologo /target:winexe /optimize+ /platform:anycpu "/out:$OutputPath" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Web.Extensions.dll (Join-Path $PSScriptRoot 'ProgressWidget.cs') (Join-Path $PSScriptRoot 'adapters/LegacyAdapters.cs')
if($LASTEXITCODE -ne 0){throw 'Compilation failed'}
