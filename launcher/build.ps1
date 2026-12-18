param([switch]$TestMode)
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 $fx=Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319'
 $csc=Join-Path $fx 'csc.exe'
 $ch=if(Test-Path -LiteralPath '..\channel\update.duo'){'..\channel'}else{'.'}
 $src='engine\DuoEngine.exe'
 $f=[IO.File]::OpenRead((Resolve-Path $src).Path)
 $o=[IO.File]::Create((Join-Path $PSScriptRoot 'engine.gz'))
 $z=[IO.Compression.GzipStream]::new($o,[IO.Compression.CompressionLevel]::Optimal)
 try{$f.CopyTo($z)}finally{$z.Dispose();$f.Dispose();$o.Dispose()}
 [IO.File]::WriteAllText((Join-Path $PSScriptRoot 'engine.sha'),(Get-FileHash $src).Hash.ToLowerInvariant(),[Text.Encoding]::ASCII)
 $null=New-Item -ItemType Directory -Force -Path 'dist'
 $opt=@('/nologo','/platform:x64','/optimize+','/codepage:65001','/win32icon:Duo.ico','/r:System.dll','/r:System.Core.dll','/r:System.Xaml.dll','/r:System.IO.Compression.dll',"/r:$fx\WPF\PresentationFramework.dll","/r:$fx\WPF\PresentationCore.dll","/r:$fx\WPF\WindowsBase.dll","/res:$ch\update.duo,update.duo","/res:$ch\public.xml,public.xml",'/res:engine.gz,engine.gz','/res:engine.sha,engine.sha','/res:window.xaml,window.xaml','App.cs','Game.cs','Channel.cs')
 if($TestMode) {
     & $csc /target:exe /main:Duo.Test /out:dist\Test.exe @opt Test.cs
 }else{
     & $csc /target:winexe /main:Duo.App /out:dist\CampaignDuoLauncher.exe @opt
 }
 if ($LASTEXITCODE -ne 0){throw 'Compilation failed'}
 if(!$TestMode){
   $sha=(Get-FileHash -LiteralPath 'dist\CampaignDuoLauncher.exe').Hash.ToLowerInvariant()
   [IO.File]::WriteAllText((Join-Path $PSScriptRoot 'dist\SHA256.txt'),"$sha  CampaignDuoLauncher.exe",[Text.Encoding]::ASCII)
   Write-Output $sha
 }
}finally{Pop-Location}
